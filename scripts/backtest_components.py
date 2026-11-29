"""Exploratory replay; no historical pregame injury feed. Holdout is not used to select weights."""
import argparse,json
from pathlib import Path
import numpy as np
import pandas as pd

METRICS=['pts','reb','ast','fg3m','pra']
HALF=dict(pts=10,reb=10,ast=10,fg3m=15,pra=5)
def ew(x,h):
    return float(x.ewm(halflife=h).mean().iloc[-1])
def main():
    a=argparse.ArgumentParser()
    for k in ['players','teams','out']:a.add_argument('--'+k,required=True)
    a.add_argument('--cutoff',default='2026-11-20')
    z=a.parse_args();o=Path(z.out);o.mkdir(parents=True,exist_ok=False)
    p=pd.read_parquet(z.players);t=pd.read_parquet(z.teams)
    for d in (p,t):
        d.game_date=pd.to_datetime(d.game_date)
        for c in ['team_id','opp_team_id']:d[c]=pd.to_numeric(d[c]).astype('int64')
    p['player_id']=pd.to_numeric(p.player_id).astype('int64')
    p=p[p.minutes_numeric>0].sort_values('game_date').copy()
    p['pra']=p.pts+p.reb+p.ast
    cutoff=pd.Timestamp(z.cutoff)
    days=sorted(t.loc[t.game_date<cutoff,'game_date'].unique())[-60:]
    assert len(days)==60
    # Each historical defense estimate uses only previous games of that season.
    for m in ['pts','reb','ast','fg3m']:
        other=t[['game_id','team_id',m]].rename(columns={'team_id':'opp_team_id',m:'allow_'+m})
        t=t.merge(other,on=['game_id','opp_team_id'],validate='one_to_one')
    t['allow_pra']=t.allow_pts+t.allow_reb+t.allow_ast
    t=t.sort_values('game_date')
    records=[]
    for i,day in enumerate(days):
        day=pd.Timestamp(day)
        games=t[t.game_date==day]
        season=games.season_label.iloc[0]
        hist=p[(p.game_date<day)&(p.season_label==season)]
        th=t[(t.game_date<day)&(t.season_label==season)]
        if hist.empty or th.empty:continue
        league=th[['allow_'+m for m in METRICS]+['pace']].mean()
        defense=th.groupby('team_id')[['allow_'+m for m in METRICS]+['pace']].mean()
        counts=th.groupby('team_id').size()
        actual=p[p.game_date==day].set_index(['game_id','team_id','player_id'])
        profiles={pid:h for pid,h in hist.groupby('player_id') if len(h)>=10}
        by_team={}
        for pid,h in profiles.items():by_team.setdefault(h.team_id.iloc[-1],[]).append((pid,h))
        for f in games.itertuples():
            tid,oid=f.team_id,f.opp_team_id
            if tid not in defense.index or oid not in defense.index:continue
            for pid,h in by_team.get(tid,[]):
                key=(f.game_id,tid,pid)
                played=key in actual.index
                x=actual.loc[key] if played else None
                mins=ew(h.minutes_numeric,3)
                # Rate estimated from weighted totals; avoids unstable single-game rates.
                recent=h.tail(15);w=2**(-np.arange(len(recent)-1,-1,-1)/7)
                den=np.dot(w,recent.minutes_numeric)
                for m in METRICS:
                    base=ew(h[m],HALF[m])
                    rate=mins*np.dot(w,recent[m])/den
                    k='allow_'+m
                    strength=counts.loc[oid]/(counts.loc[oid]+20)
                    raw=defense.loc[oid,k]/league[k]-1
                    pace=(defense.loc[oid,'pace']+defense.loc[tid,'pace'])/(2*league['pace'])-1
                    # Remove approximate pace effect from raw allowance to avoid counting twice.
                    context=float(np.clip((raw-(defense.loc[oid,'pace']/league['pace']-1))*strength,-.10,.10))
                    pace=float(np.clip(pace,-.08,.08))
                    r=dict(date=day.date().isoformat(),split='development' if i<40 else 'holdout',game_id=f.game_id,team_id=tid,player_id=pid,metric=m,actual=float(x[m]) if played else np.nan,actual_minutes=float(x.minutes_numeric) if played else np.nan,projected_minutes=mins,baseline=base,rate=rate,defense=base*(1+context),pace=base*(1+pace),rate_defense=rate*(1+context),rate_pace=rate*(1+pace),combined=rate*(1+context)*(1+pace))
                    for wgt in [.25,.5,.75]:r['blend_'+str(wgt)]=base*(1-wgt)+r['combined']*wgt
                    records.append(r)
    d=pd.DataFrame(records);assert not d.empty
    d.to_csv(o/'rows.csv.gz',index=False)
    models=['baseline','rate','defense','pace','rate_defense','rate_pace','combined','blend_0.25','blend_0.5','blend_0.75']
    played=d.dropna(subset=['actual']).copy()
    scores=[]
    for (split,m),h in played.groupby(['split','metric']):
        for k in models:
            e=h[k]-h.actual
            scores.append(dict(split=split,metric=m,model=k,n=len(h),mae=e.abs().mean(),rmse=np.sqrt((e**2).mean()),bias=e.mean()))
    s=pd.DataFrame(scores);s.to_csv(o/'scores.csv',index=False)
    dev=s[s.split=='development'];hold=s[s.split=='holdout']
    winners=dev.sort_values(['mae','model']).drop_duplicates('metric')[['metric','model']]
    result=winners.merge(hold,on=['metric','model']).merge(hold[hold.model=='baseline'][['metric','mae']].rename(columns={'mae':'baseline_mae'}),on='metric')
    result['improvement_pct']=100*(result.baseline_mae-result.mae)/result.baseline_mae
    result.to_csv(o/'holdout_selected.csv',index=False)
    coverage=d.groupby(['split','metric']).actual.agg(projected='size',played='count').reset_index()
    coverage.to_csv(o/'coverage.csv',index=False)
    meta=dict(requested_dates=[str(pd.Timestamp(x).date()) for x in days],processed_dates=sorted(d.date.unique()),development_dates=sorted(d[d.split=='development'].date.unique()),holdout_dates=sorted(d[d.split=='holdout'].date.unique()),cutoff=z.cutoff,limitations=['historical replay using reconstructed fixtures','no historical pregame availability or injuries','played observations only for error metrics','prior season not used for individual estimates','defense and pace are aggregate experimental proxies','no probabilities or promotion decision','holdout dates before prior five-date experiment'])
    (o/'manifest.json').write_text(json.dumps(meta,indent=2))
    print(result.to_string(index=False));print(json.dumps(meta))
if __name__=='__main__':main()
