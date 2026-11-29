import pandas as pd,numpy as np
from pathlib import Path
from scipy.special import ndtr
r=Path(__file__).parent
p=pd.read_csv(r/'players_regular.csv.gz',low_memory=False);t=pd.read_csv(r/'teams_regular.csv.gz',low_memory=False)
for d in (p,t):d['game_date']=pd.to_datetime(d.game_date)
p=p[p.minutes_numeric>0].sort_values(['game_date','game_id','player_id']).reset_index(drop=True);t=t.sort_values('game_date')
assert not p.duplicated(['player_id','game_date']).any() and not t.duplicated(['team_id','game_date']).any()
k=['season_label','player_id'];tk=['season_label','team_id'];p['hist']=p.groupby(k).cumcount();p['pra']=p.pts+p.reb+p.ast
p['m2a']=p.fga-p.fg3a;p['m2m']=p.fgm-p.fg3m
t['rest']=t.groupby(tk).game_date.diff().dt.days
p=p.merge(t[['game_id','team_id','rest']],on=['game_id','team_id'],validate='many_to_one').sort_values(['game_date','game_id','player_id']).reset_index(drop=True)
def ew(d,k,c,h):
 z=d.groupby(k,sort=False)[c].shift();return z.groupby([d[x] for x in k],sort=False).ewm(halflife=h,adjust=True).mean().reset_index(level=list(range(len(k))),drop=True).reindex(d.index)
def roll(c,n):
 z=p.groupby(k,sort=False)[c].shift();return z.groupby([p[x] for x in k],sort=False).rolling(n).mean().reset_index(level=[0,1],drop=True).reindex(p.index)
S=['2023-24','2024-25','2025-26','2026-27'];ok=p['hist']>=10;dev=ok&p.season_label.isin(S[:2]);rows=[];pr=[];sig=[];chosen={};pred={}
def score(e,m,models):
 for s in S:
  mask=ok & p.season_label.eq(s)
  for x in models.values():mask &= np.isfinite(x)
  for n,x in models.items():
   err=x[mask]-p.loc[mask,m];rows.append([e,s,m,n,len(err),err.abs().mean(),np.sqrt((err**2).mean()),err.mean()])
metrics=['pts','reb','ast','fg3m','pra']
for m in ['minutes_numeric']+metrics:
 c={f'HL{h}':ew(p,k,m,h) for h in [3,5,10,15,20,30,50]};c['Claude_60L5_40L10']=.6*roll(m,5)+.4*roll(m,10)
 chosen[m]=min([x for x in c if x.startswith('HL')],key=lambda x:(c[x][dev]-p.loc[dev,m]).abs().mean());pred[m]=c[chosen[m]];score('E03' if m=='minutes_numeric' else 'E02_E10',m,c)
print(chosen,flush=True)
pd.DataFrame(rows,columns=['experiment','season','metric','model','n','mae','rmse','bias']).to_csv(r/'bdh_v2_metricas.csv',index=False)
pd.Series(chosen).to_csv(r/'bdh_v2_parametros.csv',header=['selected'])
mins=pred['minutes_numeric'];score('E03_baselines','minutes_numeric',{'selected':mins,'L5':roll('minutes_numeric',5),'L10':roll('minutes_numeric',10)})
vol={c:ew(p,k,c,5) for c in ['m2a','fg3a','fta','minutes_numeric']};eff={c:ew(p,k,c,30) for c in ['m2a','m2m','fg3a','fg3m','fta','ftm']};ratio=lambda a,b:a/b.where(b>0)
three=mins*ratio(vol['fg3a'],vol['minutes_numeric'])*ratio(eff['fg3m'],eff['fg3a']).fillna(0)
pts=mins*(2*ratio(vol['m2a'],vol['minutes_numeric'])*ratio(eff['m2m'],eff['m2a']).fillna(0)+3*ratio(vol['fg3a'],vol['minutes_numeric'])*ratio(eff['fg3m'],eff['fg3a']).fillna(0)+ratio(vol['fta'],vol['minutes_numeric'])*ratio(eff['ftm'],eff['fta']).fillna(0))
p['role']=pd.cut(ew(p,k,'minutes_numeric',10),[-np.inf,15,25,np.inf],labels=['low','mid','high']).astype(object);den=ew(p,k,'minutes_numeric',10)
for m in metrics:
 base=pred[m];res=p[m]-base;models={'selected':base,'minutes_rate':mins*ew(p,k,m,10)/den}
 if m in ['pts','fg3m']:models['volume_efficiency']=pts if m=='pts' else three
 score('E04',m,models)
 tmp=p[['season_label','opp_team_id','role','game_date']].copy();tmp['res']=res.where(ok);g=['season_label','opp_team_id','role'];a=tmp.dropna().groupby(g+['game_date'],as_index=False).res.mean().sort_values('game_date');a['signal']=a.groupby(g,sort=False).res.transform(lambda x:x.ewm(halflife=10).mean())
 left=tmp[g+['game_date']].copy();left['idx']=np.arange(len(p));l=left.dropna().sort_values('game_date');merged=pd.merge_asof(l,a[g+['game_date','signal']].sort_values('game_date'),on='game_date',by=g,allow_exact_matches=False);adj=merged.set_index('idx').signal.reindex(p.index).fillna(0)
 score('E05',m,{'selected':base,'role25':(base+.25*adj).clip(lower=0),'role50':(base+.5*adj).clip(lower=0)})
 b=p.rest.eq(1);delta=res[dev&b].mean()-res[dev&p.rest.gt(1)].mean();score('E07',m,{'selected':base,'B2B':(base+delta*b).clip(lower=0)})
 bins=pd.cut(base,[-np.inf,3,8,15,25,np.inf],labels=False)
 for th in {'pts':[10,20,30],'reb':[5,10],'ast':[3,5,10],'fg3m':[1,2,3],'pra':[15,25,35]}[m]:
  ep=np.full(len(p),np.nan);ga=ep.copy()
  for j in range(5):
   train=np.sort(res[dev&bins.eq(j)].dropna());idx=np.flatnonzero(bins.eq(j));
   if len(train)<30:continue
   x=th-base.iloc[idx].to_numpy();ep[idx]=1-np.searchsorted(train,x,'left')/len(train);ga[idx]=1-ndtr((x-.5-train.mean())/max(train.std(),1e-6))
  for s in S[2:]:
   mask=ok&p.season_label.eq(s)&np.isfinite(ep);y=p[m].ge(th).astype(int)
   for n,x in [('empirical',ep),('normal',ga)]:pr.append([s,m,th,n,mask.sum(),np.mean((x[mask]-y[mask])**2),np.mean(x[mask]),y[mask].mean()])
 for s in S[2:]:
  for n,c in [('positive',adj>=.5),('negative',adj<=-.5)]:
   mask=ok&p.season_label.eq(s)&c;sig.append([s,m,n,mask.sum(),res[mask].mean(),adj[mask].mean()])
pd.DataFrame(rows,columns=['experiment','season','metric','model','n','mae','rmse','bias']).to_csv(r/'bdh_v2_metricas.csv',index=False)
pd.DataFrame(pr,columns=['season','metric','threshold','model','n','brier','mean_prob','observed']).to_csv(r/'bdh_v2_probabilidades.csv',index=False)
pd.DataFrame(sig,columns=['season','metric','signal','n','actual_minus_projection','mean_signal']).to_csv(r/'bdh_v2_sinais.csv',index=False)
pd.Series(chosen).to_csv(r/'bdh_v2_parametros.csv',header=['selected'])