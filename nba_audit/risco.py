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

def consolidar(x):
    x=x.copy()
    for col in ['generated_at_utc','recebido','start_utc']:
        x[col]=stamp(x[col])
    if x[KEY+['generated_at_utc','recebido','start_utc']].isna().any().any():
        raise ValueError('Captura sem horário ou identificação')
    x=x[(x.generated_at_utc<=x.recebido)&(x.recebido<x.start_utc)]
    if not x.v3_min.between(0,60).all() or not x.risco.sub(x.v3_min.map(risco)).abs().le(1e-10).all():
        raise ValueError('Risco incompatível com os minutos')
    versao=KEY+['generated_at_utc']
    if x.groupby(versao)[['v3_min','start_utc','team_id']].nunique(dropna=False).gt(1).any().any():
        raise ValueError('Capturas conflitantes da mesma versão')
    return (x.sort_values(['generated_at_utc','recebido'],ascending=[True,False])
            .drop_duplicates(KEY,keep='last').reset_index(drop=True))

def avaliar(x,livro):
    x=consolidar(x)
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

def reserva(x,agora):
    restante=stamp(x.start_utc)-agora
    return x[(restante>pd.Timedelta(0)) & (restante<=pd.Timedelta(minutes=30))]

def coletar(modo):
    agora=pd.Timestamp.now(tz='UTC')
    files=sorted(Path('registros/reports').glob('*/*_T[36]0_SOMBRA_M_*.csv'))
    if not files: raise ValueError('Sem arquivos M3')
    recentes=[f for f in files if f.parent.name >= str((agora-pd.Timedelta(days=1)).date())]
    x=prever(pd.concat(map(pd.read_csv,recentes or files[-1:]),ignore_index=True),agora)
    if modo=='reserva': x=reserva(x,agora)
    print('Modo',modo,'· Previsões abertas',len(x))
    if len(x): x.to_csv('previsoes.csv',index=False)

def cobertura(relatorios, capturas, agora):
    limite=max(pd.Timestamp('2026-12-17T03:00Z'),agora-pd.Timedelta(days=7))
    esperados=set()
    for r in relatorios:
        m=r[r.escopo.eq('universo_m3') & r['mode'].isin(['T30','T60'])]
        t=stamp(m.start_utc)
        g=stamp(m.generated_at_utc)
        if t.isna().any() or g.isna().any() or m[KEY].isna().any().any():
            raise ValueError('Relatório sem chave ou horário')
        m=m[(g>=limite)&(g<t)&(t<=agora-pd.Timedelta(minutes=15))]
        esperados.update(m[KEY].itertuples(index=False,name=None))
    recebidos=set()
    for c in capturas:
        t=stamp(c.recebido)
        validos=c[(stamp(c.generated_at_utc)<=t)&(t<stamp(c.start_utc))]
        recebidos.update(validos[KEY].itertuples(index=False,name=None))
    faltam=esperados-recebidos
    jogos={k[:2] for k in esperados}
    ausentes=jogos-{k[:2] for k in recebidos}
    return (len(jogos),len(esperados),len(faltam),len(ausentes))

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
    agora=pd.Timestamp.now(tz='UTC')
    arquivos=list(Path('registros/reports').glob('*/*_T[36]0_SOMBRA_M_*.csv'))
    if not arquivos:
        raise ValueError('Sem fonte de relatórios M3')
    recentes=[f for f in arquivos if f.parent.name>=str((agora-pd.Timedelta(days=9)).date())]
    jogos,n,faltam,ausentes=cobertura(map(pd.read_csv,recentes),frames,agora)
    msg+=f"\n\nCobertura M3 dos últimos 7 dias desde a ativação · {jogos} jogos · {n-faltam}/{n} atleta-jogo · {ausentes} jogos sem captura."
    if faltam:
        print(f"::warning::{faltam} pares atleta-jogo sem captura válida, incluindo {ausentes} jogos inteiros.")
    from agenda import resumo
    from agenda import previa_resumo
    msg+="\n\n"+previa_resumo(agora)
    msg+="\n\n"+resumo(recentes,agora)
    print(msg)
    Path('resultado/minutos.md').write_text('## Risco de minutos · janela de retenção de 90 dias\n'+msg+'\n')

if __name__=='__main__':
    if sys.argv[1] in ('pre','reserva'): coletar(sys.argv[1])
    elif sys.argv[1]=='pos': conferir()
    else: raise ValueError('Modo desconhecido')
