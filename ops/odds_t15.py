"""Coleta de odds no T-15, depois da escalação e das projeções (Eduardo, 06/12/2026) — só registro, pós-modelo.

Para que serve: a sombra do E1 compara V7.1, E1 e a casa nos jogadores promovidos a titular. A última coleta de odds era a do T-30,
feita antes do quinteto final. Esta coleta roda DEPOIS do registro `BDH_<d>_T15_SOMBRAE1_*.csv` da mesma execução, na ordem:
  1. escalação e disponibilidade lidas (BDH_<d>_T15_ESCALACAO_*.json);
  2. projeções do V7.1 e do E1 gravadas (BDH_<d>_T15_SOMBRAE1_*.csv);
  3. linhas e odds coletadas aqui (BDH_<d>_T15_ODDSE1_<stamp>.json), com os horários no próprio arquivo.

Integridade (auditoria de 06/12): só usa o registro de projeções DESTA execução (o fluxo passa o arquivo criado depois do início da
execução; o coletor ainda exige que ele tenha sido gravado há no máximo MAX_IDADE_PROJ_MIN minutos e antes da requisição). Grava o
início da requisição e o recebimento da resposta; o run_id; e, por partida, a escalação e o horário das projeções usados.

Isolamento: o arquivo NÃO se chama ODDS_RAW de propósito. Nenhuma rotina existente (comparação com casas, CLV, sombras M1–M6, agente de
mercado, múltipla, auditoria) lê ODDSE1; o fechamento usado por elas continua sendo o do T-30. Nada volta para o motor.

Proteção do orçamento da SportsGameOdds (mesmo livro-caixa ops/odds_usage.csv, modo "T15E1"):
  - só busca os jogos desta faixa (começam em até 40 min, ainda não começaram e têm registro da sombra);
  - cede a vez às rotinas existentes: guarda 2 objetos (T-60 e T-30) para cada jogo do dia que começa depois desta faixa; sem a
    agenda do dia, guarda RESERVA_SEM_AGENDA. Também não busca se os 30 dias passariam de MONTH_CAP − RESERVA_MES;
  - teto próprio por dia (T15_DAY_CAP); uma requisição por execução; falha ou corte nunca derruba a execução (o passo é opcional).
"""
import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import odds_compare as OC  # noqa: E402

MODE = "T15E1"
RESERVA_SEM_AGENDA = int(os.environ.get("SGO_T15_RESERVA_SEM_AGENDA", "30"))  # sem a agenda do dia: guarda T-60 + T-30 de 15 jogos
POR_JOGO_FUTURO = 2                                                 # T-60 e T-30 de cada jogo que começa depois desta faixa
JANELA_FAIXA_MIN = int(os.environ.get("SGO_T15_JANELA_FAIXA_MIN", "40"))   # o T-15 roda entre T-24 e T-8: só jogos que começam em até 40 min
MAX_IDADE_PROJ_MIN = int(os.environ.get("SGO_T15_MAX_IDADE_PROJ_MIN", "15"))
RESERVA_MES = int(os.environ.get("SGO_T15_RESERVA_MES", "300"))    # objetos dos 30 dias guardados para as rotinas existentes
T15_DAY_CAP = int(os.environ.get("SGO_T15_DAY_CAP", "16"))         # teto próprio da coleta experimental por dia


def spent_t15(ledger, now):
    if not Path(ledger).exists():
        return 0
    lg = pd.read_csv(ledger)
    if lg.empty:
        return 0
    t = pd.to_datetime(lg.fetched_at_utc, utc=True)
    return int(lg.objects[(t.dt.date == now.date()) & (lg["mode"] == MODE)].sum())


def reserve(rec_dir, last_start):
    """Objetos a guardar para as faixas futuras: 2 por jogo do dia que começa depois do último jogo desta faixa."""
    f = Path(rec_dir) / "shadow_projections.csv" if rec_dir else None
    if not f or not f.exists():
        return RESERVA_SEM_AGENDA, None
    P = pd.read_csv(f, dtype={"game_id": str}, usecols=["game_id", "start_utc"]).drop_duplicates("game_id")
    later = int((pd.to_datetime(P.start_utc, utc=True, errors="coerce") > last_start).sum())
    return POR_JOGO_FUTURO * later, later


def allowed(n, day, month, t15_day, reserva_dia, day_cap=None, month_cap=None):
    """(pode buscar?, motivo). Cede a vez às rotinas existentes."""
    day_cap = OC.DAY_CAP if day_cap is None else day_cap
    month_cap = OC.MONTH_CAP if month_cap is None else month_cap
    if n <= 0:
        return False, "sem jogo antes do início nesta faixa"
    if t15_day + n > T15_DAY_CAP:
        return False, f"teto próprio do T-15 ({t15_day}+{n} > {T15_DAY_CAP} objetos no dia)"
    if day + n + reserva_dia > day_cap:
        return False, f"reserva do dia para as faixas futuras ({day}+{n}+{reserva_dia} > {day_cap})"
    if month + n > month_cap - RESERVA_MES:
        return False, f"reserva dos 30 dias ({month}+{n} > {month_cap}−{RESERVA_MES})"
    return True, ""


def games_of(sombra_csv, now):
    """Jogos DESTA FAIXA no registro da sombra: ainda não começaram e começam em até JANELA_FAIXA_MIN minutos.
    (O registro traz todos os jogos do dia com escalação publicada; os das faixas seguintes ficam para o T-15 delas.)"""
    X = pd.read_csv(sombra_csv, dtype={"game_id": str})
    if X.empty or "start_utc" not in X:
        return {}, X
    st = pd.to_datetime(X.start_utc, utc=True, errors="coerce")
    g = X.assign(st=st)[(st > now) & (st <= now + pd.Timedelta(minutes=JANELA_FAIXA_MIN))].groupby("game_id").st.first()
    return g.to_dict(), X


def collect(day_dir, ledger, sombra_file=None, rec_dir=None, now=None, fetch=OC.fetch_events, key=None, run_id="local", clock=None):
    clock = clock or (lambda: pd.Timestamp.now(tz="UTC"))
    now = now or clock()
    dd = Path(day_dir); tgt = dd.name
    if not sombra_file:
        return dict(ok=False, motivo="sem registro de projeções do E1 desta execução (nada coletado)")
    sf = Path(sombra_file)
    if not sf.exists() or f"BDH_{tgt}_T15_SOMBRAE1_" not in sf.name:
        return dict(ok=False, motivo="registro de projeções inválido para esta rodada")
    games, X = games_of(sf, now)
    proj_utc = pd.to_datetime(X.generated_utc.iloc[0], utc=True) if len(X) and "generated_utc" in X else None
    if proj_utc is None or pd.isna(proj_utc):
        return dict(ok=False, motivo="registro de projeções sem horário de gravação")
    if proj_utc > now:
        return dict(ok=False, motivo="registro das projeções com horário posterior ao da coleta")
    if now - proj_utc > pd.Timedelta(minutes=MAX_IDADE_PROJ_MIN):
        return dict(ok=False, motivo=f"registro de projeções com mais de {MAX_IDADE_PROJ_MIN} min: não é desta execução")
    if not games:
        return dict(ok=False, motivo="sem jogo antes do início nesta faixa")
    st = pd.Series(list(games.values()))
    res, later = reserve(rec_dir, st.max())
    day, month = OC.budget(Path(ledger), now)
    ok, why = allowed(len(games), day, month, spent_t15(ledger, now), res)
    if not ok:
        return dict(ok=False, motivo=why, jogos=len(games), dia=day, mes=month, reserva_dia=res, jogos_futuros=later)
    if key is None:
        key = os.environ.get("SPORTSGAMEODDS_API_KEY", "").strip()
    if not key:
        return dict(ok=False, motivo="segredo SPORTSGAMEODDS_API_KEY ausente")
    t_req = max(clock(), now)
    code, params, body = fetch(key, (st.min() - pd.Timedelta(minutes=5)).isoformat(), (st.max() + pd.Timedelta(minutes=5)).isoformat(), len(games) + 2)
    t_resp = max(clock(), t_req)
    good = code == 200 and body.get("success", True)
    events = (body.get("data") or []) if good else []
    OC.log_usage(Path(ledger), dict(fetched_at_utc=t_resp.isoformat(), run_id=run_id, mode=MODE, http=code, requests=1,
                                    objects=max(1, len(events)), games_requested=len(games)))
    L = X[X.game_id.isin(list(games))]
    por_jogo = {}
    for gid, g in L.groupby("game_id"):
        por_jogo[gid] = dict(inicio_utc=games[gid].isoformat(), escalacao_arquivo=str(g.escalacao.iloc[0]) if "escalacao" in g else None,
                             escalacao_status=sorted(g.lineup_status.dropna().astype(str).unique().tolist()) if "lineup_status" in g else None,
                             escalacao_ts_nba_max=str(g.lineup_ts.dropna().max()) if "lineup_ts" in g and g.lineup_ts.notna().any() else None,
                             jogadores_com_projecao=int(len(g)))
    out = dd / f"BDH_{tgt}_T15_ODDSE1_{t_resp.strftime('%Y%m%dT%H%M%SZ')}.json"
    if out.exists():     # nunca grava por cima de uma coleta
        out = dd / f"BDH_{tgt}_T15_ODDSE1_{t_resp.strftime('%Y%m%dT%H%M%S')}{t_resp.microsecond // 1000:03d}Z.json"
    out.write_text(json.dumps(dict(
        source="SportsGameOdds /v2/events", record_type="E1_T15_ODDS_AFTER_LINEUP", fetched_at_utc=t_resp.isoformat(), http=code, params=params,
        note="coleta experimental pós-escalação; só a pesquisa do E1 lê; nunca usada pelo motor nem pelas rotinas de mercado",
        ordem=dict(run_id=str(run_id), projecoes_arquivo=sf.name, projecoes_gravadas_utc=proj_utc.isoformat(),
                   requisicao_iniciada_utc=t_req.isoformat(), resposta_recebida_utc=t_resp.isoformat(), odds_coletadas_utc=t_resp.isoformat(),
                   jogos={k: v.isoformat() for k, v in games.items()}, por_jogo=por_jogo,
                   orcamento=dict(dia_antes=day, mes_antes=month, reserva_dia=res, jogos_futuros=later)),
        **body), ensure_ascii=False), encoding="utf-8")
    return dict(ok=good, arquivo=out.name, eventos=len(events), jogos=len(games), http=code, reserva_dia=res)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day-dir", required=True); ap.add_argument("--ledger", required=True)
    ap.add_argument("--sombra-file", help="registro BDH_<d>_T15_SOMBRAE1_*.csv criado NESTA execução")
    ap.add_argument("--rec-dir", help="registro da execução (shadow_projections.csv com a agenda do dia)")
    ap.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", "local"))
    z = ap.parse_args()
    print("ODDS T-15 (E1):", json.dumps(collect(z.day_dir, z.ledger, sombra_file=z.sombra_file, rec_dir=z.rec_dir, run_id=z.run_id), ensure_ascii=False))


if __name__ == "__main__":
    main()
