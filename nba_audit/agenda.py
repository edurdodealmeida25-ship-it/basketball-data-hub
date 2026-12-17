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

def comparar_previa(previa, sla, inicio, agora):
    p=previa[['game_id','start_utc']].drop_duplicates().copy()
    p['tip']=stamp(p.start_utc)
    if p[['game_id','tip']].isna().any().any() or p.game_id.duplicated().any():
        raise ValueError('Prévia com identificação ou horário ambíguo')
    s=sla[sla['mode'].isin(['T60','T30'])].copy()
    s['tip']=stamp(s.due_utc)+pd.to_timedelta(s['mode'].map({'T60':60,'T30':30}),unit='min')
    janelas=set(s[['game_id','tip','mode']].itertuples(index=False,name=None))
    faltas=[]
    divergentes=[]
    total=0
    for jogo,tip in zip(p.game_id,p.tip):
        if tip>agora-pd.Timedelta(minutes=15):
            continue
        outros=set(s.loc[s.game_id.eq(jogo),'tip'])-{tip}
        if outros:
            divergentes.append(jogo)
            continue
        for minutos in (60,30):
            if tip-pd.Timedelta(minutes=minutos)>=inicio:
                total+=1
                modo=f'T{minutos}'
                if (jogo,tip,modo) not in janelas:
                    faltas.append((jogo,modo))
    return total,faltas,divergentes

def previa_resumo(agora):
    inicio=max(pd.Timestamp('2026-12-17T03:00Z'),agora-pd.Timedelta(days=7))
    dias={}
    for f in sorted(Path('registros/camadas').glob('*/*_previa/fixtures.csv')):
        dia=f.parents[1].name
        if dia>=str((inicio-pd.Timedelta(days=1)).date()):
            dias[dia]=f
    linhas=['### Prévia do BDH e agendador']
    if not dias:
        print('::warning::Sem prévias recentes para conferir o agendador')
        linhas.append('Sem prévias recentes.')
    for dia,f in sorted(dias.items()):
        p=pd.read_csv(f)
        fonte=Path('registros/ops')/dia/'sla_scheduler.csv'
        s=pd.read_csv(fonte) if fonte.exists() else pd.DataFrame(columns=['game_id','mode','due_utc'])
        n,faltas,mudancas=comparar_previa(p,s,inicio,agora)
        futuros=int((stamp(p.start_utc)>agora).sum())
        if not (n or mudancas or futuros):
            continue
        linhas.append(f'- {dia} · {futuros} jogos futuros · {n-len(faltas)}/{n} janelas vencidas localizadas · {len(mudancas)} horários a conferir')
        if faltas or mudancas:
            print(f'::warning::{dia} · {len(faltas)} janelas ausentes na agenda e {len(mudancas)} jogos com horário divergente')
            linhas.extend(f'  - {j} {m} ausente no agendador' for j,m in faltas)
            linhas.extend(f'  - {j} possível remarcação, fora do cálculo da prévia' for j in mudancas)
    return '\n'.join(linhas)
