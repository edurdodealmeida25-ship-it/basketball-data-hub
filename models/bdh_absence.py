"""Historical teammate absence comparisons, not causal or calibrated.
Optional verified pregame status CSV: player_id,team_id,status,observed_at,source.
No status is inferred from missing injury reports.
"""
import argparse,json
from pathlib import Path
import pandas as pd
import numpy as np
METRICS=['minutes_numeric','fga','fg3a','fta','pts','reb','ast']
def main():
    a=argparse.ArgumentParser()
    for k in ['players','projections','date','out']:a.add_argument('--'+k,required=True)
    a.add_argument('--status')
    z=a.parse_args();date=pd.Timestamp(z.date)
    p=pd.read_parquet(z.players) if z.players.endswith('.parquet') else pd.read_csv(z.players,dtype={'game_id':str},low_memory=False)
    p.game_date=pd.to_datetime(p.game_date)
    for c in ['player_id','team_id']:p[c]=pd.to_numeric(p[c]).astype('int64')
    p=p[(p.game_date<date)&(p.minutes_numeric>0)].copy()
    q=pd.read_csv(z.projections,dtype={'game_id':str})
    for c in ['player_id','team_id']:q[c]=pd.to_numeric(q[c]).astype('int64')
    year=date.year if date.month>=10 else date.year-1
    season=f'{year}-{(year+1)%100:02d}'
    p=p[p.season_label==season]
    status=pd.DataFrame(columns=['player_id','team_id','status','observed_at','source'])
    if z.status:
        status=pd.read_csv(z.status)
        assert not status.duplicated(['player_id','team_id']).any()
        observed=pd.to_datetime(status.observed_at,utc=True,errors='raise')
        assert (observed<=pd.Timestamp.now(tz='UTC')).all()
        assert (observed.dt.tz_convert('America/Sao_Paulo').dt.date==date.date()).all()
        assert status.source.notna().all()
    records=[]
    for tid,targets in q.groupby('team_id'):
        h=p[p.team_id==tid].sort_values('game_date')
        # Compare only games after first and before last observed appearance for each teammate.
        candidates=h.groupby('player_id').agg(games=('game_id','nunique'),minutes=('minutes_numeric','mean'))
        candidates=candidates[(candidates.games>=5)&(candidates.minutes>=20)]
        for absent in candidates.index:
            ah=h[h.player_id==absent]
            played=set(ah.game_id)
            window=h[(h.game_date>=ah.game_date.min())&(h.game_date<=ah.game_date.max())]
            st=status[(status.player_id==absent)&(status.team_id==tid)]
            current=str(st.status.iloc[0]).lower() if len(st) else 'unverified'
            for pid in targets.player_id.unique():
                if pid==absent:continue
                x=window[window.player_id==pid]
                yes=x[x.game_id.isin(played)];no=x[~x.game_id.isin(played)]
                if len(yes)<5 or len(no)<3:continue
                weight=len(no)/(len(no)+10)
                r=dict(team_id=tid,player_id=pid,teammate_id=absent,teammate_status=current,n_with=len(yes),n_without=len(no),weight=weight,eligible_for_review=current=='out',adjustment_applied=False)
                for m in METRICS:
                    r[m+'_with']=yes[m].mean();r[m+'_without']=no[m].mean()
                    r[m+'_delta']=r[m+'_without']-r[m+'_with']
                    r[m+'_shrunk_delta']=r[m+'_delta']*weight
                records.append(r)
    out=Path(z.out);out.mkdir(parents=True,exist_ok=True)
    cols=['team_id','player_id','teammate_id','teammate_status','n_with','n_without','weight','eligible_for_review','adjustment_applied']+[m+'_'+s for m in METRICS for s in ['with','without','delta','shrunk_delta']]
    d=pd.DataFrame(records,columns=cols);d.to_csv(out/'absence_comparisons.csv',index=False)
    meta=dict(target_date=z.date,history_max_date=str(p.game_date.max().date()),comparisons=len(d),verified_status_rows=len(status),out_comparisons=int(d.eligible_for_review.sum()),limitations=['absence inferred only for historical nonappearance within observed tenure proxy','not causal; opponent, concurrent absences and schedule confounding','no automatic redistribution','no live feed when status file absent'])
    (out/'manifest.json').write_text(json.dumps(meta,indent=2));print(json.dumps(meta))
if __name__=='__main__':main()
