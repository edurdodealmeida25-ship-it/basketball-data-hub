"""BDH — sombra M5: arremesso de 3 de recepção (catch-and-shoot) × defesa adversária. Pré-registrada em 03/12/2026.

Origem: gráfico 'Catch & Shoot Matchups' da M.C. Analytics (02/12), enviado pelo Eduardo. A ideia vem de fora; os números são do
BDH, montados a partir do play-by-play público da ESPN. O estudo histórico (docs/SOMBRA_CS.md, research/analysis/a13_catch_shoot.py)
não achou ganho sobre a concessão de 3 que o motor já usa (dfac_fg3m). Por isso fica só em sombra: roda ao lado da seleção oficial
e não muda cartão, limiar, V3 nem V7.1 (c75efdd). Regras congeladas em ops/shadow_cs.json (hash em cada linha).

  Arremesso de recepção = tentativa de 3 do tipo 'Jump Shot' na ESPN (sem pullup, step back ou fade away).
  Quadrante do jogador no jogo: volume (C&S 3PA/jogo ≥ média dos elegíveis) × defesa (C&S 3PA cedidas/jogo, encolhidas, > liga).
  Lado do sinal: UR (volume + defesa fraca) = Over; UL (volume + defesa forte) = Under; LR e LL = controle (Over).

Pré-jogo (T-60/T-30 com odds):   python ops_src/ops/shadow_cs.py record --records records --rec-dir <registro> --out <pasta do dia> --mode T60 --raw <ODDS_RAW>
Manhã (dentro de routine.py como-foi): audit_block(records, dia, act) confere e grava ops/sombra_cs_avaliacao.csv uma vez por rodada.
Base própria: records/ops/pbp_cs/<data>.csv, um arquivo por data de jogos, gravado uma única vez quando todos os jogos da data acabaram.
"""
import argparse
import hashlib
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import book_audit as BA  # noqa: E402
from odds_compare import name_key  # noqa: E402

CFG_PATH = HERE / "shadow_cs.json"
CFG = json.loads(CFG_PATH.read_text())
CACHE = ("ops", "pbp_cs")
LEDGER = ("ops", "sombra_cs_avaliacao.csv")
COLS = ["date", "game_id", "team_id", "opp_id", "athlete", "name", "fg3a", "fg3m", "cs3a", "cs3m"]
# NBA team_id → ESPN team id (confere com os jogos de 29/11 a 02/12)
NBA2ESPN = {1610612737: "1", 1610612738: "2", 1610612739: "5", 1610612740: "3", 1610612741: "4", 1610612742: "6", 1610612743: "7",
            1610612744: "9", 1610612745: "10", 1610612746: "12", 1610612747: "13", 1610612748: "14", 1610612749: "15", 1610612750: "16",
            1610612751: "17", 1610612752: "18", 1610612753: "19", 1610612754: "11", 1610612755: "20", 1610612756: "21", 1610612757: "22",
            1610612758: "23", 1610612759: "24", 1610612760: "25", 1610612761: "28", 1610612762: "26", 1610612763: "29", 1610612764: "27",
            1610612765: "8", 1610612766: "30"}
UA = {"User-Agent": "Mozilla/5.0"}
SIDE = CFG["lado_do_sinal"]


def params_hash():
    return hashlib.sha256(CFG_PATH.read_bytes()).hexdigest()[:12]


# ------------------------------------------------------------------ base própria (ESPN play-by-play)
def _get(url, tries=4):
    err = None
    for i in range(tries):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30))
        except Exception as e:   # noqa: BLE001
            err = e
            time.sleep(1.5 * (i + 1))
    raise err


def day_events(d):
    """Jogos de temporada regular da data; None se algum ainda não terminou (a data fica para a próxima execução)."""
    s = _get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d:%Y%m%d}&limit=50")
    out = []
    for e in s.get("events", []):
        if (e.get("season") or {}).get("type") != 2:
            continue
        if not e.get("status", {}).get("type", {}).get("completed"):
            return None
        comp = e["competitions"][0]
        t = {c["homeAway"]: c["team"]["id"] for c in comp["competitors"]}
        out.append(dict(game_id=e["id"], date=str(d), home=t["home"], away=t["away"]))
    return out


def game_rows(g):
    """Por jogador que entrou em quadra: tentativas e cestas de 3, e as de recepção ('Jump Shot')."""
    s = _get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={g['game_id']}")
    shots = {}
    for p in s.get("plays", []) or []:
        if not p.get("shootingPlay") or "three point" not in (p.get("text") or "").lower():
            continue
        part = [x.get("athlete", {}).get("id") for x in p.get("participants", []) or []]
        if not part:
            continue
        k = shots.setdefault(str(part[0]), [0, 0, 0, 0])
        made = int(bool(p.get("scoringPlay")))
        cs = int(((p.get("type") or {}).get("text") or "") == "Jump Shot")
        k[0] += 1; k[1] += made; k[2] += cs; k[3] += cs * made
    rows = []
    for tm in (s.get("boxscore") or {}).get("players", []) or []:
        tid = str(tm.get("team", {}).get("id"))
        opp = g["away"] if tid == str(g["home"]) else g["home"]
        for st in tm.get("statistics", []) or []:
            for a in st.get("athletes", []) or []:
                if a.get("didNotPlay"):
                    continue
                at = a.get("athlete") or {}
                v = shots.get(str(at.get("id")), [0, 0, 0, 0])
                rows.append(dict(date=g["date"], game_id=g["game_id"], team_id=tid, opp_id=str(opp), athlete=str(at.get("id")),
                                 name=at.get("displayName"), fg3a=v[0], fg3m=v[1], cs3a=v[2], cs3m=v[3]))
    return rows


def collect(records, target, fetch_day=day_events, fetch_game=game_rows, max_days=None):
    """Grava records/ops/pbp_cs/<data>.csv para cada data da temporada antes de `target` que ainda não tem arquivo.
    Data com jogo em andamento fica sem arquivo (volta na próxima execução). Nunca reescreve um arquivo existente."""
    d0 = date.fromisoformat(CFG["inicio_temporada"])
    d1 = date.fromisoformat(str(target)[:10]) - timedelta(days=1)
    base = Path(records).joinpath(*CACHE)
    base.mkdir(parents=True, exist_ok=True)
    todo = [d0 + timedelta(i) for i in range((d1 - d0).days + 1) if not (base / f"{d0 + timedelta(i)}.csv").exists()]
    todo = todo[:max_days] if max_days else todo
    wrote = 0
    for d in todo:
        evs = fetch_day(d)
        if evs is None:
            continue
        with ThreadPoolExecutor(8) as ex:
            res = list(ex.map(fetch_game, evs))
        rows = [r for x in res for r in x]
        if evs and not rows:
            continue                                     # resposta vazia da ESPN: não grava, tenta de novo depois
        pd.DataFrame(rows, columns=COLS).to_csv(base / f"{d}.csv", index=False)
        wrote += 1
    return dict(datas_novas=wrote, pendentes=len(todo) - wrote)


def load_cache(records, before):
    fs = [f for f in sorted(Path(records).joinpath(*CACHE).glob("*.csv")) if f.stem < str(before)[:10]]
    fr = [pd.read_csv(f, dtype={"game_id": str, "team_id": str, "opp_id": str, "athlete": str}) for f in fs]
    fr = [x for x in fr if len(x)]
    return pd.concat(fr, ignore_index=True) if fr else pd.DataFrame(columns=COLS)


# ------------------------------------------------------------------ perfis (só jogos anteriores)
def profiles(pg):
    """Jogador: jogos, C&S 3PA/jogo, 3PA/jogo, 3PM/jogo (por nome-chave). Defesa: fator de C&S 3PA cedidas (encolhido) e de 3PM cedidas."""
    if pg.empty:
        return pd.DataFrame(), pd.DataFrame(), np.nan
    pg = pg.copy()
    pg["key"] = pg.name.map(name_key)
    p = pg.groupby("key").agg(jogos=("fg3a", "size"), cs3a_pj=("cs3a", "mean"), fg3a_pj=("fg3a", "mean"), fg3m_pj=("fg3m", "mean"))
    el = p[(p.jogos >= CFG["elegivel"]["min_jogos"]) & (p.fg3a_pj >= CFG["elegivel"]["min_3pa_por_jogo"])]
    thr = float(el.cs3a_pj.mean()) if len(el) else np.nan
    t = pg.groupby(["game_id", "opp_id"])[["cs3a", "fg3a", "fg3m"]].sum().reset_index()
    lg = t[["cs3a", "fg3a", "fg3m"]].mean()
    K = CFG["K"]
    d = t.groupby("opp_id").agg(n=("cs3a", "size"), cs=("cs3a", "sum"), a=("fg3a", "sum"), m=("fg3m", "sum"))
    d["def_cs3a_pj"] = (d.cs + K * lg.cs3a) / (d.n + K)
    d["fac_cs"] = d.def_cs3a_pj / lg.cs3a
    d["fac_fg3m"] = (d.m + K * lg.fg3m) / (d.n + K) / lg.fg3m
    return p, d, thr


def quadrant(cs_pj, thr, fac_cs):
    if not (np.isfinite(cs_pj) and np.isfinite(thr) and np.isfinite(fac_cs)):
        return None
    vol, soft = cs_pj >= thr, fac_cs > 1
    return "UR" if vol and soft else "UL" if vol else "LR" if soft else "LL"


# ------------------------------------------------------------------ pré-jogo
def market_rows(rec_dir, out, raw_files, names):
    """Mercados de cestas de 3 da casa casados com uma projeção válida (mesma junção da sombra M)."""
    import shadow_m as SM
    proj = SM.projections(rec_dir)
    market = BA.load_market(out, files=raw_files)
    market = market[market.metric == "fg3m"]
    if market.empty:
        return pd.DataFrame()
    X = SM.market_rows(proj, names, market)
    if X.empty:
        return X
    X = X[X.metric == "fg3m"].copy()
    fx = pd.read_csv(Path(rec_dir) / "fixtures.csv", dtype={"game_id": str})
    opp = {}
    for r in fx.itertuples():
        opp[(r.game_id, int(r.home_team_id))] = int(r.away_team_id)
        opp[(r.game_id, int(r.away_team_id))] = int(r.home_team_id)
    X["opp_team_id"] = [opp.get((g, int(t))) for g, t in zip(X.game_id, X.team_id)]
    return X


def build(X, records, target):
    pg = load_cache(records, target)
    p, d, thr = profiles(pg)
    if X is None or X.empty or p.empty:
        return pd.DataFrame()
    X = X.copy()
    X["key"] = X.player.map(name_key)
    X = X[X.key.isin(p.index)]
    X = X[[p.loc[k, "jogos"] >= CFG["elegivel"]["min_jogos"] and p.loc[k, "fg3a_pj"] >= CFG["elegivel"]["min_3pa_por_jogo"] for k in X.key]]
    if X.empty:
        return X
    for c in ("jogos", "cs3a_pj", "fg3a_pj", "fg3m_pj"):
        X[c] = [float(p.loc[k, c]) for k in X.key]
    oe = X.opp_team_id.map(lambda t: NBA2ESPN.get(int(t)) if pd.notna(t) else None)
    for c in ("def_cs3a_pj", "fac_cs", "fac_fg3m"):
        X[c] = [float(d.loc[o, c]) if o in d.index else np.nan for o in oe]
    X["limiar_volume"] = thr
    X["quadrante"] = [quadrant(a, thr, b) for a, b in zip(X.cs3a_pj, X.fac_cs)]
    X = X[X.quadrante.notna()].copy()
    X["side"] = X.quadrante.map(SIDE)
    X["datas_na_base"] = pg.date.nunique()
    return X


def record(records, rec_dir, out, mode, raw_files, names, now=None):
    now = now if now is not None else pd.Timestamp.now(tz="UTC")
    target = json.loads((Path(rec_dir) / "manifest.json").read_text())["target_date"]
    X = build(market_rows(rec_dir, out, raw_files, names), records, target)
    if X is None or X.empty:
        return None, 0
    keep = ["game_id", "start_utc", "team_id", "opp_team_id", "player_id", "player", "metric", "side", "quadrante", "linha_casa", "odd_over", "odd_under",
            "coleta_casa_utc", "prob_casa_over", "v71_mean", "v71_med", "jogos", "cs3a_pj", "fg3a_pj", "fg3m_pj", "def_cs3a_pj", "fac_cs", "fac_fg3m",
            "limiar_volume", "datas_na_base"]
    R = X[[c for c in keep if c in X.columns]].copy()
    R["start_utc"] = pd.to_datetime(R.start_utc, utc=True, format="mixed").map(lambda t: t.isoformat())
    R.insert(0, "record_type", "SHADOW_M5_CS_PREGAME")
    R.insert(1, "target_date", target)
    R.insert(2, "mode", mode)
    R.insert(3, "generated_at_utc", now.isoformat())
    R["param_version"] = CFG["versao"]
    R["param_hash"] = params_hash()
    R["engine_note"] = "pós-modelo; nada entra no motor"
    f = Path(out) / f"BDH_{target}_{mode}_SOMBRACS_{now:%Y%m%dT%H%M%SZ}.csv"
    R.to_csv(f, index=False)
    return f, len(R)


# ------------------------------------------------------------------ conferência (manhã)
def final_rows(day_dir):
    fs = sorted(Path(day_dir).glob("BDH_*_SOMBRACS_*.csv"))
    if not fs:
        return pd.DataFrame()
    R = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in fs], ignore_index=True)
    R["gen"] = pd.to_datetime(R.generated_at_utc, utc=True, format="mixed")
    R["start"] = pd.to_datetime(R.start_utc, utc=True, format="mixed")
    R = R[R.gen < R.start]
    if R.empty:
        return R
    last = R.groupby("game_id").gen.max().rename("last")
    R = R.join(last, on="game_id")
    return R[R.gen == R["last"]].drop(columns=["last", "gen", "start"]).reset_index(drop=True)


def grade(R, act):
    if R is None or R.empty:
        return R
    a = act[act.minutes_numeric.fillna(0) > 0].copy()
    a["player_id"] = pd.to_numeric(a.player_id).astype("int64")
    a = a.drop_duplicates("player_id").set_index("player_id")
    R = R.copy()
    R["real"] = [float(a.loc[int(p), "fg3m"]) if int(p) in a.index else np.nan for p in R.player_id]
    R["resultado"] = np.where(R.real.notna(), "jogou", "não jogou")
    return BA.book_fields(R)


def record_eval(records, day, G):
    f = Path(records).joinpath(*LEDGER)
    if G is None or G.empty:
        return False
    old = pd.read_csv(f, usecols=["target_date"]) if f.exists() else pd.DataFrame()
    if len(old) and day in set(old.target_date.astype(str)):
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    G.to_csv(f, mode="a", header=not f.exists(), index=False)
    return True


NOMES = {"UR": "Volume + defesa fraca (Over)", "UL": "Volume + defesa forte (Under)", "LR": "Pouco volume + defesa fraca (Over, controle)",
         "LL": "Pouco volume + defesa forte (Over, controle)"}


def summary(G, n_boot=2000):
    import shadow_m as SM
    if G is None or G.empty:
        return []
    g = G[(G.resultado == "jogou")]
    rows = [SM._row(NOMES[q], g[g.quadrante == q], n_boot=n_boot) for q in ("UR", "UL", "LR", "LL")]
    ur = g[g.quadrante == "UR"]
    if len(ur):
        both = ur[ur.v71_mean > ur.linha_casa]
        rows.append(SM._row("Volume + defesa fraca e V7.1 também acima da linha", both, n_boot=n_boot))
    return rows


def summary_html(rows, G):
    from book_audit import pc, sg
    import html as _h
    head = "<h2 id='sombra-cs'>Sombra M5: arremesso de 3 de recepção × defesa (pré-registrada em 03/12)</h2>"
    if not rows:
        return head + "<p class='mu'>Ainda sem rodada conferida. Nenhuma decisão muda por causa desta sombra.</p>"
    rounds = G.target_date.nunique()
    trs = []
    for r in rows:
        if not r.get("n"):
            trs.append(f"<tr><td>{_h.escape(r['grupo'])}</td><td class='n'>0</td><td colspan='4' class='mu'>sem casos</td></tr>")
            continue
        dif = f"{sg(100 * r['dif'])} <span class='mu'>({sg(100 * r['dif_ci'][0])} a {sg(100 * r['dif_ci'][1])})</span>"
        ret = f"{sg(100 * r['ret'])}% <span class='mu'>({sg(100 * r['ret_ci'][0])}% a {sg(100 * r['ret_ci'][1])}%)</span>"
        trs.append(f"<tr><td>{_h.escape(r['grupo'])}</td><td class='n'>{r['n']}</td><td class='n'>{pc(r['acerto'], 1)}</td><td class='n'>{pc(r['esperado'], 1)}</td>"
                   f"<td class='n'>{dif}</td><td class='n'>{ret}</td></tr>")
    return (head + f"<p class='mu'>Acumulado de {rounds} rodada(s). Ideia do gráfico da M.C. Analytics, com números próprios (play-by-play da ESPN). "
            "O histórico não mostrou ganho sobre o que o motor já usa; a sombra só confirma ou derruba isso contra a casa.</p>"
            "<div class='tw'><table><thead><tr><th>Grupo</th><th class='n'>n</th><th class='n'>Acerto</th><th class='n'>Esperado</th>"
            f"<th class='n'>Diferença p.p. (IC 90%)</th><th class='n'>Retorno/unid. (IC 90%)</th></tr></thead><tbody>{''.join(trs)}</tbody></table></div>"
            "<p class='mu'>Esperado = probabilidade da casa sem margem, no lado do grupo. Revisão só com padrão em 70% de 10 ou mais rodadas e 150 ou mais casos.</p>")


def audit_block(records, day, act, no_ledger=False):
    G = grade(final_rows(Path(records) / "reports" / day), act)
    if G is not None and len(G) and not no_ledger:
        record_eval(records, day, G)
    f = Path(records).joinpath(*LEDGER)
    hist = pd.read_csv(f, dtype={"game_id": str}) if f.exists() else pd.DataFrame()
    if no_ledger and G is not None and len(G):
        hist = pd.concat([hist[hist.target_date.astype(str) != day] if len(hist) else hist, G], ignore_index=True)
    return summary_html(summary(hist), hist)


# ------------------------------------------------------------------ CLI
def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--records", required=True); c.add_argument("--target", required=True); c.add_argument("--max-days", type=int)
    a = sub.add_parser("record")
    a.add_argument("--records", required=True); a.add_argument("--rec-dir", required=True); a.add_argument("--out", required=True)
    a.add_argument("--mode", required=True); a.add_argument("--raw", nargs="*")
    z = ap.parse_args()
    if z.cmd == "collect":
        print(json.dumps(dict(sombra_cs_base=collect(z.records, z.target, max_days=z.max_days))))
        return
    target = json.loads((Path(z.rec_dir) / "manifest.json").read_text())["target_date"]
    print(json.dumps(dict(sombra_cs_base=collect(z.records, target))))
    out = Path(z.out)
    raw = [Path(x) for x in (z.raw or [])] or sorted(out.glob(f"BDH_*_{z.mode}_ODDS_RAW_*.json"))[-1:]
    if not raw:
        print(json.dumps(dict(sombra_cs="sem ODDS_RAW nesta execução; nada gravado")))
        return
    import report_game as rg
    names = rg.load_registry()[0]
    f, n = record(z.records, z.rec_dir, out, z.mode, raw, names)
    print(json.dumps(dict(sombra_cs=str(f) if f else None, mercados=n), ensure_ascii=False))


if __name__ == "__main__":
    main()
