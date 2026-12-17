"""Piloto fechado em 15/12/2026. Avaliação independente por atleta e partida."""
from pathlib import Path
import json, subprocess, sys
import pandas as pd
from revisar import stamp, KEY

BASE=165/747
AMOSTRA={4:(56,190),5:(61,226),6:(40,258),7:(8,73)}
def risco(m):
    s,n=AMOSTRA.get(int(m//5),(0,0))
    return (s+20*BASE)/(n+20)

def prever(x,agora):
    x=x[x.escopo.eq('universo_m3') & x['mode'].isin(['T30','T60'])].copy()
    x['inicio']=stamp(x.start_utc)
    x['gerado']=stamp(x.generated_at_utc)
    x=x[(x.gerado<=agora)&(agora<x.inicio)&(x.inicio<=agora+pd.Timedelta(hours=2))]
    if x[KEY].isna().any().any() or not x.v3_min.between(0,60).all():
        raise ValueError('Projeção inválida')
    if x.groupby(KEY+['gerado']).v3_min.nunique().gt(1).any():
        raise ValueError('Minutos conflitantes')
    x=x.sort_values('gerado').drop_duplicates(KEY,keep='last').copy()
    x['risco']=x.v3_min.map(risco)
    return x[KEY+['team_id','start_utc','generated_at_utc','v3_min','risco']]

def avaliar(x,livro):
    x=x[(stamp(x.generated_at_utc)<=stamp(x.recebido)) & (stamp(x.recebido)<stamp(x.start_utc))]
    x=x.sort_values(['generated_at_utc','recebido']).drop_duplicates(KEY,keep='last')
    z=x.merge(livro[KEY+['team_id','start_utc','played','real_min']],on=KEY,how='left',validate='one_to_one',indicator=True)
    pend=z._merge.ne('both')
    if ((~pend)&((stamp(z.start_utc_x)!=stamp(z.start_utc_y))|
        (z.team_id_x.notna()&z.team_id_x.ne(z.team_id_y))|
        (~z.played.isin([True,False]))|(z.played.eq(True)&~z.real_min.gt(0)))).any():
        raise ValueError('Partida ou participação inconsistente')
    a=z[z.played.eq(True)]
    y=(a.real_min-a.v3_min).abs().ge(6).astype(int)
    return dict(atletas_jogo=len(z),pendentes=int(pend.sum()),avaliados=len(a),jogos=a.game_id.nunique(),
                erros_6min=int(y.sum()),brier_base=((y-BASE)**2).mean() if len(a) else None,
                brier_risco=((y-a.risco)**2).mean() if len(a) else None)

def coletar():
    agora=pd.Timestamp.now(tz='UTC')
    files=sorted(Path('registros/reports').glob('*/*_T[36]0_SOMBRA_M_*.csv'))
    if not files: raise ValueError('Sem arquivos M3')
    recentes=[f for f in files if f.parent.name >= str((agora-pd.Timedelta(days=1)).date())]
    x=prever(pd.concat(map(pd.read_csv,recentes or files[-1:]),ignore_index=True),agora)
    print('Previsões abertas',len(x))
    if len(x): x.to_csv('previsoes.csv',index=False)

def conferir():
    def gh(*args):
        return subprocess.check_output(['gh',*args],text=True)
    prefix='repos/{owner}/{repo}/actions/'
    runs=gh('api',prefix+'workflows/nba-risco.yml/runs?branch=main&status=success&per_page=100','--paginate','--jq','.workflow_runs[].id').split()
    ids=set(map(int,runs))
    arts=gh('api',prefix+'artifacts?name=nba-minutos-v1&per_page=100','--paginate','--jq','.artifacts[]|select(.name=="nba-minutos-v1" and .expired==false)|[.workflow_run.id,.created_at]|@tsv')
    frames=[]
    for line in arts.splitlines():
        rid,ts=line.split()
        if int(rid) not in ids: continue
        dest=Path('capturas')/rid
        gh('run','download',rid,'-n','nba-minutos-v1','-D',str(dest))
        frames.append(pd.read_csv(dest/'previsoes.csv').assign(recebido=ts))
    msg='Sem previsões registradas no pré-jogo.'
    if frames:
        book=pd.concat(map(pd.read_csv,Path('registros/ledger').glob('*.csv')))
        msg=json.dumps(avaliar(pd.concat(frames,ignore_index=True),book),allow_nan=False)
    print(msg)
    Path('resultado/minutos.md').write_text('## Risco de minutos · janela de retenção de 90 dias\n'+msg+'\n')

if __name__=='__main__':
    (coletar if sys.argv[1]=='pre' else conferir)()
