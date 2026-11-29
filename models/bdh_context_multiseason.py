"""Experimental contextual challenger. Not calibrated; no odds or availability adjustment."""
import argparse, json, hashlib
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
M=['pts','reb','ast','fg3m','pra']
HL=dict(pts=10,reb=10,ast=10,fg3m=15,pra=5)
R=dict(criador=('ast',6),arremessador=('fg3a',7),reboteiro=('reb',10),finalizador=('fga',16))
def estimate(h,s,date):
    h=h.dropna(subset=['res_'+s])
    n=h.game_id.nunique()
    if n<10 or len(h)<30:return 0.,n,len(h),False
    # Aggregate within games first: correlated player observations are not independent.
    x=h.groupby(['game_id','game_date'])['res_'+s].mean().reset_index()
    w=2**(-(date-x.game_date).dt.days/365)
    eff=float(w.sum()**2/(w.pow(2).sum()))
    if eff<10:return 0.,n,len(h),False
    return float(np.average(x['res_'+s],weights=w)*eff/(eff+30)),n,len(h),True
def main():
    a=argparse.ArgumentParser()
    for k in ['players','teams','projections','date','out']:a.add_argument('--'+k,required=True)
    z=a.parse_args();date=pd.Timestamp(z.date)
    p=pd.read_parquet(z.players);t=pd.read_parquet(z.teams)
    for d in (p,t):
        d.game_date=pd.to_datetime(d.game_date)
        d['team_id']=pd.to_numeric(d.team_id).astype('int64')
        d['opp_team_id']=pd.to_numeric(d.opp_team_id).astype('int64')
    p=p[(p.game_date<date)&(p.minutes_numeric>0)].sort_values(['player_id','game_date','game_id']).copy()
    t=t[t.game_date<date].sort_values('game_date').copy()
    assert not p.duplicated(['game_id','player_id']).any()
    p['pra']=p.pts+p.reb+p.ast
    g=p.groupby(['player_id','season_label'])
    mins=g.minutes_numeric.transform(lambda x:x.shift().rolling(10,min_periods=5).sum())
    for role,(c,threshold) in R.items():p[role]=36*g[c].transform(lambda x:x.shift().rolling(10,min_periods=5).sum())/mins>=threshold
    for s in M:p['res_'+s]=p[s]-g[s].transform(lambda x:x.shift().ewm(halflife=HL[s],min_periods=10).mean())
    # Historical defensive strength known BEFORE each historical game.
    for c in ['def_rating','pts','reb','ast','fg3m']:
        if c=='def_rating':t['allowed_'+c]=t[c]
        else:
            opp=t[['game_id','team_id',c]].rename(columns={'team_id':'opp_team_id',c:'allowed_'+c})
            t=t.merge(opp,on=['game_id','opp_team_id'],validate='one_to_one')
    t=t.sort_values(['team_id','game_date'])
    cols=['def_rating','pts','reb','ast','fg3m']
    for c in cols:t['prior_'+c]=t.groupby(['team_id','season_label'])['allowed_'+c].transform(lambda x:x.shift().expanding(min_periods=10).mean())
    hist=t[['game_id','team_id']+['prior_'+c for c in cols]].rename(columns={'team_id':'opp_team_id'})
    p=p.merge(hist,on=['game_id','opp_team_id'],how='left',validate='many_to_one')
    season=t.season_label.iloc[-1] if len(t) else ''
    year=date.year if date.month>=10 else date.year-1
    season=f'{year}-{(year+1)%100:02d}'
    current=t[t.season_label==season].groupby('team_id')[['allowed_'+c for c in cols]].mean()
    scales=current.std().replace(0,np.nan)
    q=pd.read_csv(z.projections,dtype={'game_id':str})
    p['player_id']=pd.to_numeric(p.player_id,errors='raise').astype('int64')
    q['player_id']=pd.to_numeric(q.player_id,errors='raise').astype('int64')
    out=[]
    for row in q.to_dict('records'):
        h=p[(p.player_id==row['player_id'])&(p.season_label==season)].sort_values('game_date')
        if h.empty:continue
        recent=h.tail(10)
        roles=[k for k,(c,v) in R.items() if len(recent)>=5 and 36*recent[c].sum()/recent.minutes_numeric.sum()>=v]
        oid=row['opp_team_id']
        for s in M:
            metric='pts' if s=='pra' else s
            rolepool=p[p.opp_team_id==oid]
            rolepool=rolepool[rolepool[roles].any(axis=1)] if roles else rolepool.iloc[:0]
            effect,n,obs,ok=estimate(rolepool,s,date)
            direct=h[h.opp_team_id==oid]
            similar=h.iloc[:0]
            if oid in current.index:
                d=((h['prior_def_rating']-current.loc[oid,'allowed_def_rating'])/scales['allowed_def_rating'])**2+((h['prior_'+metric]-current.loc[oid,'allowed_'+metric])/scales['allowed_'+metric])**2
                similar=h[(d<=1.0)&(h.opp_team_id!=oid)]
            base=row[s+'_projection']
            # Conservative challenger only; cap effect to 10% of baseline.
            delta=float(np.clip(effect,-.1*base,.1*base)) if ok else 0.
            out.append(dict(game_id=row['game_id'],player_id=row['player_id'],team_id=row['team_id'],opp_team_id=oid,metric=s,baseline=base,challenger=base+delta,delta=delta,roles='|'.join(roles),role_games=n,role_observations=obs,role_supported=ok,direct_n=len(direct),direct_mean=direct[s].mean(),similar_n=len(similar),similar_mean=similar[s].mean(),season_mean=h[s].mean(),L5=h[s].tail(5).mean(),L10=recent[s].mean(),minutes_L5=h.minutes_numeric.tail(5).mean(),minutes_L10=recent.minutes_numeric.mean(),availability='unverified'))
    o=Path(z.out);o.mkdir(parents=True,exist_ok=False)
    df=pd.DataFrame(out);df.to_csv(o/'challenger.csv',index=False)
    manifest=dict(model='experimental multiseason context challenger',generated_at=datetime.now(timezone.utc).isoformat(),target_date=z.date,history_max_date=str(p.game_date.max().date()),rows=len(df),supported_rows=int(df.role_supported.sum()),limitations=['uncalibrated exploratory shrinkage and cap','similarity and direct history descriptive only','availability unverified','PRA independently estimated'],inputs={k:hashlib.sha256(Path(getattr(z,k)).read_bytes()).hexdigest() for k in ['players','teams','projections']})
    (o/'manifest.json').write_text(json.dumps(manifest,indent=2));print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()
