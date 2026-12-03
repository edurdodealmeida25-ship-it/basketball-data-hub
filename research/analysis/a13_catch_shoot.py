"""Estudo da sombra M5 (03/12/2026): arremesso de 3 de recepção × defesa. Parte 1 monta a base por jogador-jogo a partir de
research/data/pbp (branch claude/project-thread-ph9tpd); parte 2 mede contra o baseline que já inclui a concessão de 3 (dfac_fg3m).
DESENV = 2023-24 + 2024-25, VALID = 2025-26, TESTE = 2026-27 até 01/12. Resultado em docs/SOMBRA_CS.md."""
import numpy as np, pandas as pd
P='research/data/pbp'; SEAS=["2023-24","2024-25","2025-26","2026-27"]
SPLIT={"2023-24":"DESENV","2024-25":"DESENV","2025-26":"VALID","2026-27":"TESTE"}
K=10
def load():
    G,S,PL=[],[],[]
    for s in SEAS:
        g=pd.read_csv(f'{P}/{s}_games.csv.gz',dtype=str); g['season']=s; G.append(g)
        x=pd.read_csv(f'{P}/{s}_shots.csv.gz',dtype={'game_id':str,'team_id':str,'athlete':str}); S.append(x)
        p=pd.read_csv(f'{P}/{s}_players.csv.gz',dtype={'game_id':str,'team_id':str,'athlete':str}); PL.append(p)
    return pd.concat(G),pd.concat(S),pd.concat(PL)
G,S,PL=load()
G['date']=pd.to_datetime(G.date)
S=S[S.text.str.contains('three point',case=False,na=False)].copy()
S['cs']=(S.type=='Jump Shot').astype(int)
S['m']=S.made.astype(int)
S['csm']=S.cs*S.m
pg=S.groupby(['game_id','team_id','athlete']).agg(fg3a=('m','size'),fg3m=('m','sum'),cs3a=('cs','sum'),cs3m=('csm','sum')).reset_index()
PL=PL[PL.dnp.astype(str)!='True'][['game_id','team_id','athlete','name']].drop_duplicates(['game_id','athlete'])
x=PL.merge(pg,on=['game_id','team_id','athlete'],how='left').fillna({'fg3a':0,'fg3m':0,'cs3a':0,'cs3m':0})
gm=G[['game_id','date','season','home_id','away_id','home','away']]
x=x.merge(gm,on='game_id')
x['opp_id']=np.where(x.team_id==x.home_id,x.away_id,x.home_id)
# team allowed per game
tg=x.groupby(['game_id','team_id','opp_id','date','season'])[['fg3a','fg3m','cs3a']].sum().reset_index()
al=tg.rename(columns={'team_id':'off','opp_id':'def'})
al=al.sort_values(['date','game_id'])
g=al.groupby(['def','season'])
for c in ['fg3a','fg3m','cs3a']:
    al['cum_'+c]=g[c].cumsum()-al[c]
al['dgp']=g.cumcount()
# league season-to-date mean per team-game (prior dates)
lg=al.groupby(['season','date'])[['fg3a','fg3m','cs3a']].agg(['sum','count'])
lgc=pd.DataFrame({c:lg[(c,'sum')].groupby(level=0).cumsum()-lg[(c,'sum')] for c in ['fg3a','fg3m','cs3a']})
lgc['n']=lg[('fg3a','count')].groupby(level=0).cumsum()-lg[('fg3a','count')]
for c in ['fg3a','fg3m','cs3a']: lgc['lg_'+c]=lgc[c]/lgc.n.replace(0,np.nan)
# early season: use previous season final
fin=al.groupby('season')[['fg3a','fg3m','cs3a']].mean()
lgc=lgc.reset_index()
for c in ['fg3a','fg3m','cs3a']:
    prev=lgc.season.map({s:(SEAS[i-1] if i else s) for i,s in enumerate(SEAS)}).map(fin[c])
    lgc['lg_'+c]=lgc['lg_'+c].where(lgc.n>=60,prev)
al=al.merge(lgc[['season','date','lg_fg3a','lg_fg3m','lg_cs3a']],on=['season','date'])
for c in ['fg3a','fg3m','cs3a']:
    al['opp_'+c]=(al['cum_'+c]+K*al['lg_'+c])/(al.dgp+K)
    al['fac_'+c]=al['opp_'+c]/al['lg_'+c]
D=al[['game_id','def','dgp','lg_cs3a','lg_fg3a','lg_fg3m']+[f'opp_{c}' for c in ['fg3a','fg3m','cs3a']]+[f'fac_{c}' for c in ['fg3a','fg3m','cs3a']]].rename(columns={'def':'opp_id'})
# player prior
x=x.sort_values(['date','game_id'])
gp=x.groupby(['athlete','season'])
x['pgp']=gp.cumcount()
for c in ['fg3a','fg3m','cs3a','cs3m']:
    x['p_'+c]=(gp[c].cumsum()-x[c])/x.pgp.replace(0,np.nan)
# L10 3pm (mean of previous 10 games in season)
x['l10_fg3m']=gp.fg3m.transform(lambda s:s.shift(1).rolling(10,min_periods=3).mean())
x=x.merge(D,on=['game_id','opp_id'],how='left')
x['split']=x.season.map(SPLIT)
x.to_pickle('research/out/a13_pg.pkl')
print(len(x), x.groupby('season').size().to_dict())
print('league C&S 3PA allowed/team-game by season', al.groupby('season').cs3a.mean().round(1).to_dict())
print('cs share of 3pa', (S.groupby(S.game_id.str[:0]).cs.mean()).to_dict())

# ---- parte 2: avaliação
x=pd.read_pickle('research/out/a13_pg.pkl')
# sanity names 2026-27 latest
last=x[x.season=='2026-27'].sort_values('date').groupby('name').tail(1)
print(last[last.name.isin(['Tristan da Silva','Desmond Bane','Michael Porter Jr.',"Ja'Kobe Walter",'Grayson Allen','Nickeil Alexander-Walker'])][['name','pgp','p_cs3a','p_fg3a']].round(2).to_string())
E=x[(x.pgp>=5)&(x.p_fg3a>=3)&x.fac_cs3a.notna()].copy()
# baseline B1 = season fg3m/g × opp overall fg3m factor (what the engine already knows: dfac_fg3m)
E['b0']=E.p_fg3m; E['b1']=E.p_fg3m*E.fac_fg3m
E['line']=np.floor(E.b0)+0.5
E['over']=(E.fg3m>E.line).astype(int)
E['res']=E.fg3m-E.b1
# quadrant (chart rule): volume = player C&S 3PA/g above eligible-pool mean that day? use season pool mean
vol_thr=E.groupby('season').p_cs3a.transform('mean')
E['vol']=E.p_cs3a>=vol_thr
E['soft']=E.fac_cs3a>1
E['q']=np.select([E.vol&E.soft,E.vol&~E.soft,~E.vol&E.soft],['UR','UL','LR'],'LL')
def boot(df,col,n=1000,seed=1):
    gs=df.game_id.unique(); r=np.random.default_rng(seed); gb=df.groupby('game_id')[col].agg(['sum','count'])
    out=[]
    for _ in range(n):
        s=gb.loc[r.choice(gs,len(gs))]; out.append(s['sum'].sum()/s['count'].sum())
    return np.percentile(out,[5,95])
print(E.groupby(['split','q']).agg(n=('res','size'),res=('res','mean'),over=('over','mean'),act=('fg3m','mean'),b1=('b1','mean')).round(3).to_string())
# DiD: UR minus UL (same volume, soft vs tough) on residual vs B1
for sp in ['DESENV','VALID','TESTE']:
    d=E[E.split==sp]
    for q in ['UR','UL','LR','LL']:
        pass
    ur=d[d.q=='UR']; ul=d[d.q=='UL']
    print(sp,'UR res',round(ur.res.mean(),3),boot(ur,'res').round(3),'UL res',round(ul.res.mean(),3),boot(ul,'res').round(3))
# continuous: within soft defenses, does cs factor add beyond fg3m/fg3a factor? regress res on z terms
import numpy.linalg as la
E['cs_term']=E.p_cs3a*(E.fac_cs3a-E.fac_fg3a)   # C&S-specific softness, beyond overall 3PA allowed
E['a_term']=E.p_fg3a*(E.fac_fg3a-1)*0.36
def fit(d,cols):
    X=np.c_[np.ones(len(d)),d[cols].values]; b=la.lstsq(X,d.res.values,rcond=None)[0]; return b
for cols in [['a_term'],['cs_term'],['a_term','cs_term']]:
    b=fit(E[E.split=='DESENV'],cols)
    for sp in ['VALID','TESTE']:
        d=E[E.split==sp]; X=np.c_[np.ones(len(d)),d[cols].values]; p=d.b1+X@b
        mae0=(d.fg3m-d.b1).abs().mean(); mae1=(d.fg3m-p).abs().mean()
        mse0=((d.fg3m-d.b1)**2).mean(); mse1=((d.fg3m-p)**2).mean()
        print(cols,sp,'coef',b.round(3),'MSE gain %',round(100*(mse1/mse0-1),3),'MAE gain %',round(100*(mae1/mae0-1),3))
# decile of continuous signal: over rate by decile of fac_cs3a among high volume
E['dec']=E.groupby('split').fac_cs3a.transform(lambda s:pd.qcut(s,5,labels=False))
print(E[E.vol].groupby(['split','dec']).agg(n=('res','size'),res=('res','mean'),over=('over','mean')).round(3).unstack(0).to_string())
E.to_pickle('research/out/a13_E.pkl')
