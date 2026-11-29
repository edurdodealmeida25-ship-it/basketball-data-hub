"""Historical replay, not archived pregame predictions. Evaluate played observations only."""
import argparse,json,subprocess,sys
from pathlib import Path
import pandas as pd
def main():
    a=argparse.ArgumentParser()
    for k in ['players','teams','out']:a.add_argument('--'+k,required=True)
    a.add_argument('--dates',nargs='+',required=True)
    z=a.parse_args();out=Path(z.out);out.mkdir(parents=True,exist_ok=False)
    p=pd.read_parquet(z.players);p.game_date=pd.to_datetime(p.game_date)
    p['pra']=p.pts+p.reb+p.ast
    for c in ['player_id','team_id']:p[c]=pd.to_numeric(p[c]).astype('int64')
    p['game_id']=p.game_id.astype(str).str.zfill(10)
    t=pd.read_parquet(z.teams)
    for c in ['team_id','opp_team_id']:t[c]=pd.to_numeric(t[c]).astype('int64')
    t.to_parquet(out/'teams_normalized.parquet',index=False)
    p.to_parquet(out/'players_normalized.parquet',index=False)
    results=[]
    for day in sorted(set(z.dates)):
        folder=out/day;folder.mkdir()
        common=['--players',str(out/'players_normalized.parquet'),'--teams',str(out/'teams_normalized.parquet'),'--date',day]
        subprocess.run([sys.executable,'models/bdh_motor_v3.py',*common,'--replay','--out',str(folder/'baseline')],check=True)
        subprocess.run([sys.executable,'models/bdh_context_multiseason.py',*common,'--projections',str(folder/'baseline/projections.csv'),'--out',str(folder/'challenger')],check=True)
        q=pd.read_csv(folder/'challenger/challenger.csv',dtype={'game_id':str})
        q.game_id=q.game_id.str.zfill(10)
        actual=p[(p.game_date==pd.Timestamp(day))&(p.minutes_numeric>0)]
        actual=actual.melt(id_vars=['game_id','player_id','team_id'],value_vars=['pts','reb','ast','fg3m','pra'],var_name='metric',value_name='actual')
        j=q.merge(actual,on=['game_id','player_id','team_id','metric'],how='left',validate='one_to_one')
        j['date']=day;j['played']=j.actual.notna()
        for k in ['baseline','challenger']:j[k+'_error']=j[k]-j.actual
        results.append(j)
    d=pd.concat(results,ignore_index=True);d.to_csv(out/'audit_rows.csv',index=False)
    rows=[]
    for (metric,scope),g in pd.concat([d.assign(scope='all'),d[d.role_supported].assign(scope='supported')]).groupby(['metric','scope']):
        h=g[g.played].dropna(subset=['baseline','challenger'])
        r=dict(metric=metric,scope=scope,projected=len(g),matched=len(h))
        for k in ['baseline','challenger']:
            e=h[k+'_error'];r[k+'_mae']=float(e.abs().mean());r[k+'_rmse']=float((e.pow(2).mean())**.5);r[k+'_bias']=float(e.mean())
        rows.append(r)
    pd.DataFrame(rows).to_csv(out/'comparison.csv',index=False)
    (out/'manifest.json').write_text(json.dumps(dict(dates=z.dates,mode='historical replay',limitations=['no archived injury status','fixtures reconstructed from completed games','matched played sample only','not a betting return or probability test']),indent=2))
    for name in ['players_normalized.parquet','teams_normalized.parquet']:(out/name).unlink()
if __name__=='__main__':main()
