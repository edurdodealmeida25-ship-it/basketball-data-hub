import sys, glob, numpy as np, pandas as pd
sys.path.insert(0,'ops')
import book_audit as BA
from odds_compare import name_key
R='records'
x=pd.read_pickle('research/out/a13_pg.pkl'); x=x[x.season=='2026-27'].copy(); x['key']=x.name.map(name_key)
names={}
for f in glob.glob(f'{R}/reports/*/*.csv'):
    try: d=pd.read_csv(f,usecols=['player_id','player'])
    except Exception: continue
    for a,b in d.dropna().drop_duplicates().itertuples(index=False):
        try: names[int(a)]=b
        except: pass
L=[]
for day in ['2026-11-29','2026-11-30','2026-12-01','2026-12-02']:
    l=pd.read_csv(f'{R}/ledger/{day}.csv').drop_duplicates('player_id'); l['day']=day; L.append(l)
L=pd.concat(L); L['key']=L.player_id.map(names).map(lambda s:name_key(s) if isinstance(s,str) else None)
lastteam=x.sort_values('date').groupby('key').team_id.last()
m=L.dropna(subset=['key']).assign(espn=lambda d:d.key.map(lastteam)).dropna(subset=['espn'])
T=m.groupby('team_id').espn.agg(lambda s:s.mode().iloc[0]).to_dict()
print('team map',len(T))
def feats(day):
    h=x[x.date<pd.Timestamp(day)]
    p=h.groupby('key').agg(gp=('fg3a','size'),cs=('cs3a','mean'),a=('fg3a','mean'),m=('fg3m','mean'))
    t=h.groupby(['game_id','opp_id'])[['cs3a','fg3a','fg3m']].sum().reset_index()
    al=t.groupby('opp_id').agg(n=('cs3a','size'),cs=('cs3a','sum'),a=('fg3a','sum'),m=('fg3m','sum'))
    lg=t[['cs3a','fg3a','fg3m']].mean()
    al['fac_cs']=(al.cs+10*lg.cs3a)/(al.n+10)/lg.cs3a; al['fac_m']=(al.m+10*lg.fg3m)/(al.n+10)/lg.fg3m
    al['fac_a']=(al.a+10*lg.fg3a)/(al.n+10)/lg.fg3a
    return p,al
rows=[]
for day in ['2026-11-29','2026-11-30','2026-12-01','2026-12-02']:
    mk=BA.load_market(f'{R}/reports/{day}') if glob.glob(f'{R}/reports/{day}/*ODDS_RAW*') else pd.DataFrame()
    if mk.empty: print(day,'no market'); continue
    mk=mk[mk.metric=='fg3m']
    p,al=feats(day); l=L[(L.day==day)&(L.played==True)].dropna(subset=['key']).set_index('key')
    for r in mk.itertuples():
        if r.key not in l.index or r.key not in p.index or p.loc[r.key,'gp']<5: continue
        lr=l.loc[r.key]; opp=T.get(lr.opp_team_id)
        if opp not in al.index: continue
        rows.append(dict(day=day,key=r.key,game=lr.game_id,line=r.line,oo=r.odd_over,ou=r.odd_under,real=lr.real_fg3m,cs=p.loc[r.key,'cs'],a=p.loc[r.key,'a'],
            fac_cs=al.loc[opp,'fac_cs'],fac_m=al.loc[opp,'fac_m'],fac_a=al.loc[opp,'fac_a'],v71=lr.dec_mean_fg3m))
B=pd.DataFrame(rows).dropna(subset=['real','line'])
B['po']=[BA.no_vig(a,b) for a,b in zip(B.oo,B.ou)]
B['over']=(B.real>B.line).astype(int)
B['ret']=np.where(B.over==1,B.oo-1,-1)
thr=x.groupby('key').cs3a.mean(); 
B['vol']=B.cs>=3.8*25.0/22.1   # chart 3.8 scaled to our proxy
B['soft']=B.fac_cs>1
B['q']=np.select([B.vol&B.soft,B.vol&~B.soft,~B.vol&B.soft],['UR','UL','LR'],'LL')
B['v71_over']=B.v71>B.line
print(B.groupby('q').agg(n=('over','size'),overs=('over','sum'),rate=('over','mean'),po=('po','mean'),ret=('ret','sum'),v71_over=('v71_over','mean')).round(3))
print(B.groupby(['day','q']).agg(n=('over','size'),rate=('over','mean'),po=('po','mean')).round(2).unstack())
print('UR & V7.1 over', B[(B.q=='UR')&B.v71_over].agg({'over':['size','mean'],'po':'mean','ret':'sum'}))
B.to_csv('research/out/a13b_book_cases.csv',index=False)
