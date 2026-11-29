#!/usr/bin/env python3
"""BDH V3 experimental: point-in-time profiles, projections and separate audit."""
import argparse, hashlib, json
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
import numpy as np
HL={'minutes_numeric':3,'pts':10,'reb':10,'ast':10,'fg3m':15,'pra':5}
STATS=['pts','reb','ast','fg3m','fg3a','fga','fta','oreb','dreb','stl','blk','tov','pf','pace','off_rating','def_rating']

def read(path):
    return pd.read_csv(path,dtype={'game_id':str},low_memory=False) if not str(path).endswith('.parquet') else pd.read_parquet(path)
def ew(s,h): return float(s.ewm(halflife=h,adjust=True).mean().iloc[-1])
def main():
    a=argparse.ArgumentParser(); a.add_argument('--players',default='players_regular.csv.gz');a.add_argument('--teams',default='teams_regular.csv.gz');a.add_argument('--date',required=True);a.add_argument('--fixtures',help='CSV: game_id,home_team_id,away_team_id');a.add_argument('--replay',action='store_true');a.add_argument('--out',default='bdh_v3_output');args=a.parse_args()
    date=pd.Timestamp(args.date).normalize(); season=f'{date.year if date.month>=10 else date.year-1}-{str(date.year+1 if date.month>=10 else date.year)[-2:]}'
    p,t=read(args.players),read(args.teams)
    for d in (p,t): d['game_date']=pd.to_datetime(d.game_date);d['game_id']=d.game_id.astype(str).str.zfill(10)
    p['pra']=p.pts+p.reb+p.ast
    hist=p[(p.game_date<date)&(p.season_label==season)&(p.minutes_numeric>0)].sort_values('game_date');th=t[(t.game_date<date)&(t.season_label==season)].sort_values('game_date')
    assert not hist.duplicated(['game_id','player_id']).any();assert not th.duplicated(['game_id','team_id']).any()
    if hist.empty or th.empty: raise ValueError('Sem histórico anterior na temporada')
    opp=th[['game_id','team_id']+STATS].rename(columns={'team_id':'opp_team_id',**{s:'allowed_'+s for s in STATS}})
    th=th.merge(opp,on=['game_id','opp_team_id'],validate='one_to_one').sort_values('game_date')
    teams=[]
    for tid,g in th.groupby('team_id'):
        r={'team_id':tid,'games':len(g),'last_date':g.game_date.max().date().isoformat()}
        for s in STATS+['allowed_'+s for s in STATS]:
            r[s+'_season']=g[s].mean();r[s+'_L10']=g[s].tail(10).mean()
        teams.append(r)
    players=[]
    for pid,g in hist.groupby('player_id'):
        r={'player_id':pid,'team_id':g.team_id.iloc[-1],'games':len(g),'last_date':g.game_date.max().date().isoformat(),'eligible':len(g)>=10}
        for s,h in HL.items():
            r[s+'_projection']=ew(g[s],h);r[s+'_L5']=g[s].tail(5).mean();r[s+'_L10']=g[s].tail(10).mean();r[s+'_sd']=g[s].std()
        for s in ['fga','fg3a','fta','usg_pct','ts_pct','ast_pct','reb_pct','oreb','dreb','pf','tov','stl','blk']:
            r[s+'_L10']=g[s].tail(10).mean()
        recent=g.tail(10);mins=recent.minutes_numeric.sum()
        for s in ['pts','reb','ast','fg3a','fga']:r[s+'_per36']=36*recent[s].sum()/mins
        players.append(r)
    pp=pd.DataFrame(players);tt=pd.DataFrame(teams)
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True);pp.to_csv(out/'players.csv',index=False);tt.to_csv(out/'teams.csv',index=False)
    if args.replay:
        actual=t[(t.game_date==date)&(t.season_label==season)]; fixtures=actual[['game_id','team_id','opp_team_id']].rename(columns={'team_id':'home_team_id','opp_team_id':'away_team_id'}).drop_duplicates('game_id');mode='historical_replay_not_pregame_record'
    elif args.fixtures: fixtures=pd.read_csv(args.fixtures,dtype={'game_id':str});mode='prospective_fixture_unverified'
    else: fixtures=pd.DataFrame(columns=['game_id','home_team_id','away_team_id']);mode='profiles_only'
    if fixtures.game_id.duplicated().any():raise ValueError('fixture duplicada')
    projections=[];team_proj=[]
    indexed=tt.set_index('team_id')
    for f in fixtures.itertuples():
        for tid,oid in [(f.home_team_id,f.away_team_id),(f.away_team_id,f.home_team_id)]:
            if tid not in indexed.index or oid not in indexed.index:continue
            tr={'game_id':f.game_id,'team_id':tid,'opp_team_id':oid,'method':'team_season_mean_unvalidated'}
            for s in ['pts','reb','ast','fg3m']:tr[s+'_projection']=indexed.loc[tid,s+'_season'];tr[s+'_opponent_allowed_L10']=indexed.loc[oid,'allowed_'+s+'_L10']
            team_proj.append(tr)
            for r in pp[(pp.team_id==tid)&pp.eligible].to_dict('records'):
                z={'game_id':f.game_id,'player_id':r['player_id'],'team_id':tid,'opp_team_id':oid,'history_games':r['games'],'last_date':r['last_date'],'availability':'unverified_last_observed_team'}
                for s in HL:z[s+'_projection']=r[s+'_projection']
                for s in ['pts','reb','ast','fg3m']:z[s+'_opponent_allowed_L10']=indexed.loc[oid,'allowed_'+s+'_L10']
                projections.append(z)
    q=pd.DataFrame(projections);u=pd.DataFrame(team_proj)
    q.to_csv(out/'projections.csv',index=False);u.to_csv(out/'team_projections.csv',index=False)
    manifest={'model':'BDH_V3_experimental','generated_at':datetime.now(timezone.utc).isoformat(),'target_date':args.date,'mode':mode,'history_max_date':str(hist.game_date.max().date()),'players':len(pp),'teams':len(tt),'projections':len(q),'team_projections':len(u),'probabilities':'not_published_pending_calibration','hashes':{x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in [out/'players.csv',out/'teams.csv',out/'projections.csv',out/'team_projections.csv']}}
    if args.replay and len(q):
        actual=p[p.game_date==date][['game_id','player_id','team_id']+list(HL)]
        audit=q.merge(actual,on=['game_id','player_id','team_id'],how='left',indicator=True);audit['played']=audit._merge.eq('both') & audit.minutes_numeric.gt(0)
        for s in HL:audit[s+'_error']= (audit[s+'_projection']-audit[s]).where(audit.played)
        audit.to_csv(out/'audit.csv',index=False);manifest['matched_played']=int(audit.played.sum());manifest['mae']={s:float(audit[s+'_error'].abs().mean()) for s in HL}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False));print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()