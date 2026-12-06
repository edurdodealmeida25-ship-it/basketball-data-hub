"""Coleta de odds no T-15, depois da escalação e das projeções (Eduardo, 06/12/2026) — só registro, pós-modelo.

Para que serve: a sombra do E1 compara V7.1, E1 e a casa nos jogadores promovidos a titular. A última coleta de odds era a do T-30,
feita antes do quinteto final. Esta coleta roda DEPOIS do registro `BDH_<d>_T15_SOMBRAE1_*.csv` da mesma execução, na ordem:
  1. escalação e disponibilidade lidas (BDH_<d>_T15_ESCALACAO_*.json);
  2. projeções do V7.1 e do E1 gravadas (BDH_<d>_T15_SOMBRAE1_*.csv);
  3. linhas e odds coletadas aqui (BDH_<d>_T15_ODDSE1_<stamp>.json), com os três horários no próprio arquivo.

Isolamento: o arquivo NÃO se chama ODDS_RAW de propósito. Nenhuma rotina existente (comparação com casas, CLV, sombras M1–M6, agente de
mercado, múltipla, auditoria) lê ODDSE1; o fechamento usado por elas continua sendo o do T-30. Nada volta para o motor.

Proteção do orçamento da SportsGameOdds (mesmo livro-caixa ops/odds_usage.csv, modo "T15E1"):
  - só busca os jogos desta faixa que ainda não começaram e têm registro da sombra;
  - cede a vez às rotinas existentes: não busca se o dia passaria de DAY_CAP − RESERVA_DIA ou os 30 dias de MONTH_CAP − RESERVA_MES;
  - teto próprio por dia (T15_DAY_CAP); uma requisição por execução; falha ou corte nunca derruba a execução (o passo é opcional).
"""
import argparse
import glob
import json
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import odds_compare as OC  # noqa: E402

MODE = "T15E1"
RESERVA_DIA = int(os.environ.get("SGO_T15_RESERVA_DIA", "10"))     # objetos do dia guardados para T-60/T-30 ainda por rodar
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


def allowed(n, day, month, t15_day, day_cap=None, month_cap=None):
    """(pode buscar?, motivo). Cede a vez às rotinas existentes."""
    day_cap = OC.DAY_CAP if day_cap is None else day_cap
    month_cap = OC.MONTH_CAP if month_cap is None else month_cap
    if n <= 0:
        return False, "sem jogo antes do início nesta faixa"
    if t15_day + n > T15_DAY_CAP:
        return False, f"teto próprio do T-15 ({t15_day}+{n} > {T15_DAY_CAP} objetos no dia)"
    if day + n > day_cap - RESERVA_DIA:
        return False, f"reserva do dia para T-60/T-30 ({day}+{n} > {day_cap}−{RESERVA_DIA})"
    if month + n > month_cap - RESERVA_MES:
        return False, f"reserva dos 30 dias ({month}+{n} > {month_cap}−{RESERVA_MES})"
    return True, ""


def games_of(sombra_csv, now):
    """Jogos do registro da sombra desta execução que ainda não começaram: {game_id: início}."""
    X = pd.read_csv(sombra_csv, dtype={"game_id": str})
    if X.empty or "start_utc" not in X:
        return {}, X
    st = pd.to_datetime(X.start_utc, utc=True, errors="coerce")
    g = X.assign(st=st)[st > now].groupby("game_id").st.first()
    return g.to_dict(), X


def collect(day_dir, ledger, now=None, fetch=OC.fetch_events, key=None, run_id="local"):
    now = now or pd.Timestamp.now(tz="UTC")
    dd = Path(day_dir); tgt = dd.name
    fs = sorted(glob.glob(str(dd / f"BDH_{tgt}_T15_SOMBRAE1_*.csv")))
    if not fs:
        return dict(ok=False, motivo="sem registro da sombra E1 no T-15 nesta rodada")
    sf = Path(fs[-1])
    games, X = games_of(sf, now)
    proj_utc = str(X.generated_utc.iloc[0]) if len(X) and "generated_utc" in X else None
    if proj_utc and pd.Timestamp(proj_utc) > now:
        return dict(ok=False, motivo="registro das projeções com horário posterior ao da coleta")
    day, month = OC.budget(Path(ledger), now)
    ok, why = allowed(len(games), day, month, spent_t15(ledger, now))
    if not ok:
        return dict(ok=False, motivo=why, jogos=len(games), dia=day, mes=month)
    if key is None:
        key = os.environ.get("SPORTSGAMEODDS_API_KEY", "").strip()
    if not key:
        return dict(ok=False, motivo="segredo SPORTSGAMEODDS_API_KEY ausente")
    st = pd.Series(list(games.values()))
    fetched = pd.Timestamp.now(tz="UTC") if now is None else now
    code, params, body = fetch(key, (st.min() - pd.Timedelta(minutes=5)).isoformat(), (st.max() + pd.Timedelta(minutes=5)).isoformat(), len(games) + 2)
    good = code == 200 and body.get("success", True)
    events = (body.get("data") or []) if good else []
    OC.log_usage(Path(ledger), dict(fetched_at_utc=fetched.isoformat(), run_id=run_id, mode=MODE, http=code, requests=1,
                                    objects=max(1, len(events)), games_requested=len(games)))
    lineup = X[X.game_id.isin(list(games))] if len(X) else X
    out = dd / f"BDH_{tgt}_T15_ODDSE1_{fetched.strftime('%Y%m%dT%H%M%SZ')}.json"
    out.write_text(json.dumps(dict(
        source="SportsGameOdds /v2/events", record_type="E1_T15_ODDS_AFTER_LINEUP", fetched_at_utc=fetched.isoformat(), http=code, params=params,
        note="coleta experimental pós-escalação; só a pesquisa do E1 lê; nunca usada pelo motor nem pelas rotinas de mercado",
        ordem=dict(escalacao_arquivo=str(lineup.escalacao.iloc[0]) if len(lineup) and "escalacao" in lineup else None,
                   escalacao_ts_nba_max=str(lineup.lineup_ts.dropna().max()) if len(lineup) and "lineup_ts" in lineup else None,
                   projecoes_arquivo=sf.name, projecoes_gravadas_utc=proj_utc, odds_coletadas_utc=fetched.isoformat(),
                   jogos={k: v.isoformat() for k, v in games.items()}),
        **body), ensure_ascii=False), encoding="utf-8")
    return dict(ok=good, arquivo=out.name, eventos=len(events), jogos=len(games), http=code)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day-dir", required=True); ap.add_argument("--ledger", required=True)
    ap.add_argument("--run-id", default=os.environ.get("GITHUB_RUN_ID", "local"))
    z = ap.parse_args()
    print("ODDS T-15 (E1):", json.dumps(collect(z.day_dir, z.ledger, run_id=z.run_id), ensure_ascii=False))


if __name__ == "__main__":
    main()
