"""Revalidação local do BDH a partir do livro liquidado por jogo."""
from pathlib import Path
import hashlib
import json
import numpy as np
import pandas as pd

KEY = ['target_date','game_id','player_id']
METRICS = ['pts','reb','ast','fg3m']
OUTCOMES = ['real','real_min','retorno','retorno_casa','retorno_controle',
            'acerto_linha_casa','acerto_controle','acerto_nossa_linha']

def stamp(col):
    return pd.to_datetime(col, utc=True, format='mixed',errors='coerce')

def revisar(rows, ledger):
    if ledger[KEY].isna().any().any() or ledger.duplicated(KEY).any():
        raise ValueError('Livro sem chave única')
    if not ledger.played.isin([True,False]).all():
        raise ValueError('Participação indefinida')
    fields=['played','team_id','start_utc','real_min']+['real_'+m for m in METRICS]
    ref=ledger[KEY+fields].rename(columns={k:'ref_'+k for k in fields})
    x=rows.merge(ref,on=KEY,how='left',validate='many_to_one',indicator=True)
    for col in ["ref_real_"+m for m in METRICS]+["ref_real_min","real","real_min"]:
        if col in x:
            x[col]=pd.to_numeric(x[col],errors="raise").astype(float)
    observed=pd.Series(np.nan,index=x.index)
    for m in METRICS:
        observed=observed.mask(x.metric.eq(m),x['ref_real_'+m])
    why=pd.Series('',index=x.index)
    def flag(mask,reason):
        why.loc[mask.fillna(True)&why.eq('')]=reason
    flag(x._merge.ne('both'),'sem referência para a partida')
    flag(stamp(x.start_utc)!=stamp(x.ref_start_utc),'horário incompatível')
    flag(~(stamp(x.generated_at_utc)<stamp(x.start_utc)),'registro fora do pré-jogo')
    flag(x.ref_team_id.isna(),'equipe de referência ausente')
    if 'team_id' in x:
        flag(x.team_id.notna() & x.team_id.ne(x.ref_team_id),'equipe incompatível')
    flag(~x.metric.isin(METRICS),'mercado desconhecido')
    played=x.ref_played.eq(True)
    flag(~played & x.real.notna(),'resultado atribuído sem participação nesta partida')
    flag(played & (~np.isfinite(observed) | (observed<0) | ~x.ref_real_min.gt(0)),'livro incompleto')
    flag(played & x.real.ne(observed),'estatística divergente')
    if 'real_min' in x:
        flag(played & ~np.isclose(x.real_min,x.ref_real_min,atol=0.001,rtol=0),'minutos divergentes')
    result=rows.reset_index(drop=True).copy()
    result['motivo']=why
    result['situacao_auditoria']=np.where(why.ne(''),'quarentena',np.where(played,'válida','sem participação'))
    bad=why.ne('')
    for col in OUTCOMES:
        if col in result:
            result[col]=result[col].mask(bad|~played)
    result.loc[bad,'resultado']='quarentena'
    return result

def run(base,out):
    files=sorted((base/'ledger').glob('*.csv'))
    inputs=[base/'ops'/s for s in ['sombra_m_avaliacao.csv','selecoes_preco.csv','selecoes_resultado.csv']]
    if not files or out.resolve() in [(base/x).resolve() for x in ['ops','ledger']]:
        raise ValueError('Use uma pasta de saída independente')
    hashes=lambda:{str(f.relative_to(base)):hashlib.sha256(f.read_bytes()).hexdigest() for f in files+inputs}
    before=hashes()
    book=pd.concat(map(pd.read_csv,files),ignore_index=True)
    sim,prices,official=map(pd.read_csv,inputs)
    clean=revisar(sim,book)
    checked=revisar(prices,book)
    q=clean.situacao_auditoria.eq('quarentena')
    bad=sim[q].copy()
    bad['motivo']=clean.loc[q,'motivo']
    def m3(df):
        d=df[df.escopo.eq('universo_m3') & df.real.notna()]
        hits=np.where(d.side=='Over',d.real>d.line,d.real<d.line)
        if not np.array_equal(hits,d.acerto_nossa_linha):
            raise ValueError('Acerto M3 não reproduzido')
        return dict(n=len(d),acertos=int(hits.sum()),taxa=hits.mean(),chance=d.chance.mean())
    a=checked[checked.regra.eq('A1') & checked.status_preco.eq('vale')].copy()
    keys=KEY+['side','metric','line']
    frozen=official[official.target_date.ge('2026-12-03')]
    compare=a.merge(frozen,on=keys,suffixes=('','_hist'),how='outer',indicator=True,validate='one_to_one')
    if not (compare._merge.eq('both') & compare.real.eq(compare.real_hist) & compare.resultado.eq(compare.resultado_hist)).all():
        raise ValueError('Seleções oficiais divergentes. Não promover.')
    if not (a.situacao_auditoria.eq('válida') & (stamp(a.coleta_preco_utc)<stamp(a.start_utc)) & (a.odd_casa>=a.odd_min)).all():
        raise ValueError('Preço ou identidade da seleção não confirmado')
    win=np.where(a.side=='Over',a.real>a.linha_preco,a.real<a.linha_preco)
    profit=np.where(win,a.odd_casa-1,-1)
    if not np.allclose(profit,a.retorno_casa):
        raise ValueError('Retorno divergente')
    summary=dict(inicio=book.target_date.min(),fim=book.target_date.max(),linhas=len(sim),
        isoladas=len(bad),jogadores=bad.player.unique().tolist(),antes=m3(sim),depois=m3(clean),
        leituras=len(prices),leituras_em_quarentena=int(checked.situacao_auditoria.eq('quarentena').sum()),
        A1=dict(n=len(a),acertos=int(win.sum()),saldo=round(profit.sum(),4),roi=profit.mean()))
    out.mkdir(parents=True,exist_ok=True)
    for name,df in [('simulacoes',clean),('quarentena',bad),('A1',a)]:
        df.to_csv(out/(name+'.csv'),index=False,encoding='utf-8-sig')
    if before!=hashes():raise ValueError('Entradas alteradas')
    for name,d in [('resumo',summary),('sha256',before)]:
        (out/(name+'.json')).write_text(json.dumps(d,ensure_ascii=False,indent=2))
    print(summary)

if __name__=='__main__':
    import sys
    run(Path(sys.argv[1]),Path(sys.argv[2]))
