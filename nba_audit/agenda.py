"""Conferência independente dos disparos registrados pelo agendador do BDH."""
from pathlib import Path
import pandas as pd
from revisar import stamp

def conferir_janelas(sla, relatorios, inicio, agora):
    s=sla[sla['mode'].isin(['T60','T30'])].copy()
    s['tip']=stamp(s.due_utc)+pd.to_timedelta(s['mode'].map({'T60':60,'T30':30}),unit='min')
    if s[['tip','game_id']].isna().any().any():
        raise ValueError('Agenda sem partida ou horário')
    s=s[(s.tip<=agora-pd.Timedelta(minutes=15))&(stamp(s.due_utc)>=inicio)]
    def chaves(df):
        return set(df[['game_id','tip','mode']].itertuples(index=False,name=None))
    previstas=chaves(s)
    presentes=set()
    for r in relatorios:
        x=r[r.escopo.eq('universo_m3')].copy()
        x['tip']=stamp(x.start_utc)
        presentes.update(chaves(x[stamp(x.generated_at_utc)<x.tip]))
    jogos={k[:2] for k in previstas}
    sem=jogos-{k[:2] for k in previstas&presentes}
    return len(jogos),len(previstas),sorted(previstas-presentes),len(sem)

def resumo(arquivos, agora):
    inicio=max(pd.Timestamp('2026-12-17T03:00Z'),agora-pd.Timedelta(days=7))
    fontes=[f for f in Path('registros/ops').glob('*/sla_scheduler.csv')
            if f.parent.name>=str((inicio-pd.Timedelta(days=2)).date())]
    if not fontes:
        print('::warning::Agenda do BDH indisponível para conferência')
        return 'Agenda do BDH indisponível.'
    sla=pd.concat(map(pd.read_csv,fontes),ignore_index=True)
    jogos,total,faltas,sem=conferir_janelas(sla,map(pd.read_csv,arquivos),inicio,agora)
    if faltas:
        print(f'::warning::{len(faltas)} janelas sem M3 correspondente em {total} agendadas. Jogos sem cobertura em nenhuma janela = {sem}.')
    if not total:
        return 'Nenhuma janela T60 ou T30 vencida registrada no período.'
    linhas=[f'Agenda BDH · {jogos} jogos · {total-len(faltas)}/{total} janelas com M3 · {sem} jogos sem M3.']
    for jogo,tip,modo in faltas:
        linhas.append(f'- {jogo} · {tip.isoformat()} · {modo} sem M3 correspondente')
    return '\n'.join(linhas)
