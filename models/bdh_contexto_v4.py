#!/usr/bin/env python3
"""BDH V4 context prototype; descriptive signals, no automatic projection adjustment."""
import argparse, hashlib, json
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
import numpy as np

def main():
    a=argparse.ArgumentParser();a.add_argument('--players',default='players_regular.csv.gz');a.add_argument('--date',required=True);a.add_argument('--out',required=True);a.add_argument('--projections');args=a.parse_args()
    date=pd.Timestamp(args.date); year=date.year if date.month>=10 else date.year-1;season=f'{year}-{(year+1)%100:02d}'
    p=pd.read_csv(args.players,dtype={'game_id':str});p.game_date=pd.to_datetime(p.game_date)
    p=p[(p.game_date<date)&(p.season_label==season)&(p.minutes_numeric>0)].sort_values(['player_id','game_date','game_id']).copy()
    assert not p.duplicated(['player_id','game_date']).any(), 'More than one game per player/date'
    p['pra']=p.pts+p.reb+p.ast
    metrics=['pts','reb','ast','fg3m','pra']; roles={'criador':'ast','arremessador':'fg3a','reboteiro':'reb','finalizador':'fga'}
    # Rolling rates per 36: strictly prior games for historical classification.
    g=p.groupby('player_id'); count=g.cumcount();p['prior_games']=count
    mins=g.minutes_numeric.transform(lambda x:x.shift().rolling(10,min_periods=5).sum())
    for role,col in roles.items():p[role]=36*g[col].transform(lambda x:x.shift().rolling(10,min_periods=5).sum())/mins
    # Fixed exploratory thresholds, not selected on target results.
    thresholds={'criador':6,'arremessador':7,'reboteiro':10,'finalizador':16}
    for s in metrics:p['res_'+s]=p[s]-g[s].transform(lambda x:x.shift().ewm(halflife=15 if s=='fg3m' else 5 if s=='pra' else 10).mean())
    records=[]; profiles=[]
    for pid,h in p.groupby('player_id'):
        r={'player_id':pid,'team_id':h.team_id.iloc[-1],'games':len(h),'last_date':str(h.game_date.max().date())}
        for role,col in roles.items():r[role]=bool(len(h)>=5 and 36*h[col].tail(10).sum()/h.minutes_numeric.tail(10).sum()>=thresholds[role])
        r['roles']='|'.join(k for k in roles if r[k]) or ('sem_perfil_dominante' if len(h)>=5 else 'historico_insuficiente')
        for col in ['minutes_numeric','fga','fg3a','fta','pts','reb','ast']:
            r[col+'_L5']=h[col].tail(5).mean();r[col+'_previous10']=h[col].iloc[-15:-5].mean() if len(h)>=15 else np.nan
            r[col+'_delta']=r[col+'_L5']-r[col+'_previous10']
        for label,sub in [('L5',h.tail(5)),('previous10',h.iloc[-15:-5] if len(h)>=15 else h.iloc[:0])]:
            for name,made,attempt in [('fg','fgm','fga'),('fg3','fg3m','fg3a')]:
                den=sub[attempt].sum();r[name+'_pct_'+label]=sub[made].sum()/den if den>0 else np.nan
        profiles.append(r)
    for role in roles:
        sub=p[(p.prior_games>=10)&(p[role]>=thresholds[role])]
        for tid,h in sub.groupby('opp_team_id'):
            r={'opp_team_id':tid,'role':role,'observations':len(h),'games':h.game_id.nunique()}
            for s in metrics:r[s+'_mean_residual']=h['res_'+s].mean()
            r['evidence']='descriptive_only' if len(h)>=30 and r['games']>=10 else 'insufficient_sample'
            records.append(r)
    prof=pd.DataFrame(profiles); defense=pd.DataFrame(records)
    out=Path(args.out);out.mkdir(parents=True,exist_ok=False)
    prof.to_csv(out/'functional_profiles.csv',index=False);defense.to_csv(out/'defensive_signals.csv',index=False)
    if args.projections:
        q=pd.read_csv(args.projections,dtype={'game_id':str});q=q.merge(prof[['player_id','roles']],on='player_id',how='left',validate='many_to_one');q['role']=q.roles.str.split('|');q=q.explode('role');q=q.merge(defense,on=['opp_team_id','role'],how='left',validate='many_to_one');q['projection_adjusted']=False;q.to_csv(out/'matchup_context.csv',index=False)
    manifest={'model':'BDH V4 context experimental','generated_at':datetime.now(timezone.utc).isoformat(),'target_date':args.date,'last_history_date':str(p.game_date.max().date()),'profiles':len(prof),'defensive_groups':len(defense),'groups_with_minimum_sample':int((defense.evidence=='descriptive_only').sum()),'thresholds_per36':thresholds,'source_sha256':hashlib.sha256(Path(args.players).read_bytes()).hexdigest(),'limitations':['fixed exploratory roles, not validated','overlapping roles and correlated observations','not causal or calibrated','availability not verified','no automatic adjustment'],'files':{f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in out.glob('*.csv')}}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2));print(json.dumps(manifest,indent=2));print(prof.roles.value_counts().to_string())
if __name__=='__main__':main()