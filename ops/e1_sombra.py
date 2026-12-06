"""BDH — sombra do E1: minutos pela escalação confirmada (pré-registrada em 05/12/2026; Eduardo autorizou em 06/12).

O retrospectivo (research/e1, branch claude/project-thread-ulpfyc) mostrou que saber quem é titular hoje reduz o erro de
minutos do V3 e, pela cadeia minutos -> produção do V7.1, o de pontos, rebotes, assistências e bolas de 3. Esta sombra testa
o mesmo modelo, CONGELADO (ops/e1_sombra.json), com a escalação real da NBA perto do jogo. Nada muda no V3, no V7.1,
nos cartões, nas seleções, na múltipla ou nas outras sombras: só grava e confere.

Comandos:
  cache   (manhã) grava records/ops/e1_tit/<data>.csv com os titulares de cada jogo já encerrado da temporada (ESPN,
          resumo do jogo), uma vez por data, nunca reescreve. Casa o atleta da ESPN ao player_id da NBA pelo vetor
          (fga, fgm, fta, ftm, reb) no time-jogo, como no retrospectivo.
  base    (manhã; o record faz se faltar) taxas por minuto do V7.1 (decomposição) para os jogadores do dia, com o motor
          congelado: BDH_<d>_E1BASE.csv.
  record  (T-30 e T-15) lê a escalação desta execução (BDH_<d>_<MODO>_ESCALACAO_*.json), calcula titular hoje − titular
          recente, os minutos e a produção da sombra e grava BDH_<d>_<MODO>_SOMBRAE1_<stamp>.csv antes do jogo.
  Manhã seguinte (routine.py como-foi): audit_block confere o último registro pré-jogo de cada jogador e grava
  ops/e1_sombra_avaliacao.csv uma vez por rodada.

Régua (pré-registrada): ≥ 10 rodadas e ≥ 1.500 jogador-jogos; minutos ≤ −3% contra o V3 e pontos ≤ −0,5% contra a mesma
produção com os minutos do V3, com IC 95% (bootstrap por data) abaixo de 0. Rejeita se "Expected" (manhã/T-60) e
"Confirmed" divergirem em mais de 25% dos titulares.
"""
import argparse
import glob
import html as _h
import importlib.util
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
CFG = json.loads((HERE / "e1_sombra.json").read_text(encoding="utf-8"))
M = ["pts", "reb", "ast", "fg3m"]
CACHE = ("ops", "e1_tit")
LEDGER = ("ops", "e1_sombra_avaliacao.csv")
VEC = ["fga", "fgm", "fta", "ftm", "reb"]
IDS = dict(ATL=1610612737, BOS=1610612738, BKN=1610612751, CHA=1610612766, CHI=1610612741, CLE=1610612739,
           DAL=1610612742, DEN=1610612743, DET=1610612765, GS=1610612744, HOU=1610612745, IND=1610612754,
           LAC=1610612746, LAL=1610612747, MEM=1610612763, MIA=1610612748, MIL=1610612749, MIN=1610612750,
           NO=1610612740, NY=1610612752, OKC=1610612760, ORL=1610612753, PHI=1610612755, PHX=1610612756,
           POR=1610612757, SAC=1610612758, SA=1610612759, TOR=1610612761, UTAH=1610612762, WSH=1610612764)
CACHE_COLS = ["date", "game_id", "team_id", "athlete", "name", "starter"] + VEC
UA = {"User-Agent": "Mozilla/5.0 (BDH research)", "Accept": "application/json"}


def _now():
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------ modelo congelado
def pred(m, X):
    mu, sd = np.asarray(m["mu"]), np.asarray(m["sd"])
    return m["b0"] + ((np.asarray(X, float) - mu) / sd) @ np.asarray(m["b"])


def decomp(B, s, mn):
    """Igual a challengers.model.decomp: minutos × taxa por minuto; sem taxa, cai no V3 da métrica."""
    d = mn * B["rate_" + s]
    return d.fillna(B["v3_" + s])


def shadow(B, cfg=CFG):
    """B: v3_min, v3_<s>, rate_<s>, st, st_rec. Devolve minutos e produção do E1 (TIT) e a mesma produção com os minutos do V3."""
    W = cfg["titularidade"]
    B = B.copy()
    B["dst"] = B.st - B.st_rec
    B["big"] = (B.v3_min >= W["papel_grande_v3_min"]).astype(float)
    B["big_dst"], B["sm_dst"] = B.big * B.dst, (1 - B.big) * B.dst
    mm = cfg["modelos"]["minutos"]["TIT"]
    B["e1_min"] = np.clip(pred(mm, B[mm["cols"]].to_numpy(float)), 0, 48)
    for s in M:
        for name, mn in (("base", B.v3_min), ("e1", B.e1_min)):
            m = cfg["modelos"]["producao"][f"{'BASE' if name == 'base' else 'TIT'}_{s}"]
            X = np.column_stack([B["v3_" + s].to_numpy(float), decomp(B, s, mn).to_numpy(float)])
            B[f"{name}_{s}"] = np.clip(pred(m, X), 0, None)
    B["mudou"] = B.dst.abs() >= W["mudou_abs_dst"]
    return B


# ------------------------------------------------------------------ titulares da ESPN (cache por data)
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
    """Jogos de temporada regular da data; None se algum ainda não terminou."""
    s = _get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d:%Y%m%d}&limit=50")
    out = []
    for e in s.get("events", []):
        if (e.get("season") or {}).get("type") != 2:
            continue
        if not e.get("status", {}).get("type", {}).get("completed"):
            return None
        out.append(dict(game_id=e["id"], date=str(d)))
    return out


def _split(v):
    try:
        a, b = str(v).split("-")
        return int(a), int(b)
    except Exception:   # noqa: BLE001
        return 0, 0


def game_rows(g, get=_get):
    s = get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={g['game_id']}")
    rows = []
    for tm in (s.get("boxscore") or {}).get("players", []) or []:
        tid = IDS.get(str((tm.get("team") or {}).get("abbreviation")))
        for st in tm.get("statistics", []) or []:
            keys = [str(k).lower() for k in (st.get("keys") or st.get("labels") or [])]
            for a in st.get("athletes", []) or []:
                if a.get("didNotPlay"):
                    continue
                v = dict(zip(keys, a.get("stats") or []))
                fg = v.get("fieldgoalsmade-fieldgoalsattempted", v.get("fg"))
                ft = v.get("freethrowsmade-freethrowsattempted", v.get("ft"))
                fgm, fga = _split(fg)
                ftm, fta = _split(ft)
                try:
                    reb = int(v.get("rebounds", v.get("reb", 0)) or 0)
                except ValueError:
                    reb = 0
                at = a.get("athlete") or {}
                rows.append(dict(date=g["date"], game_id=g["game_id"], team_id=tid, athlete=str(at.get("id")), name=at.get("displayName"),
                                 starter=bool(a.get("starter")), fga=fga, fgm=fgm, fta=fta, ftm=ftm, reb=reb))
    return rows


def collect(records, target, fetch_day=day_events, fetch_game=game_rows, max_days=None):
    d0 = date.fromisoformat(CFG["inicio_temporada"])
    d1 = date.fromisoformat(str(target)[:10]) - timedelta(days=1)
    base = Path(records).joinpath(*CACHE)
    base.mkdir(parents=True, exist_ok=True)
    todo = [d0 + timedelta(i) for i in range((d1 - d0).days + 1) if not (base / f"{d0 + timedelta(i)}.csv").exists()]
    todo = todo[:max_days] if max_days else todo
    wrote = 0
    for d in todo:
        try:
            evs = fetch_day(d)
        except Exception as ex:   # noqa: BLE001
            print(f"E1 cache: {d} falhou ({ex!r})")
            continue
        if evs is None:
            continue
        with ThreadPoolExecutor(8) as ex:
            res = list(ex.map(fetch_game, evs))
        rows = [r for x in res for r in x]
        if evs and not rows:
            continue
        pd.DataFrame(rows, columns=CACHE_COLS).to_csv(base / f"{d}.csv", index=False)
        wrote += 1
    return dict(datas_novas=wrote, pendentes=len(todo) - wrote)


def load_cache(records, before):
    fs = [f for f in sorted(Path(records).joinpath(*CACHE).glob("*.csv")) if f.stem < str(before)[:10]]
    fr = [pd.read_csv(f, dtype={"game_id": str, "athlete": str}) for f in fs]
    fr = [x for x in fr if len(x)]
    return pd.concat(fr, ignore_index=True) if fr else pd.DataFrame(columns=CACHE_COLS)


def starters_by_pid(C, box):
    """Casa a cache da ESPN ao player_id da NBA (vetor único no time-jogo, mapeamento pela maioria por atleta)."""
    if C.empty:
        return pd.DataFrame(columns=["game_date", "team_id", "player_id", "starter"]), 0.0
    C = C.dropna(subset=["team_id"]).copy()
    C["date"] = pd.to_datetime(C.date).dt.normalize()
    C["team_id"] = C.team_id.astype("int64")
    B = box[box.minutes_numeric > 0][["game_date", "team_id", "player_id"] + VEC].copy()
    B["date"] = pd.to_datetime(B.game_date).dt.normalize()
    for c in VEC:
        B[c], C[c] = B[c].astype(int), C[c].astype(int)
    key = ["date", "team_id"] + VEC
    ua = C.groupby(key).athlete.transform("size") == 1
    ub = B.groupby(key).player_id.transform("size") == 1
    Mt = C[ua].merge(B[ub][key + ["player_id"]], on=key)
    mp = Mt.groupby("athlete").player_id.agg(lambda x: x.value_counts().index[0])
    C["player_id"] = C.athlete.map(mp)
    S = C.dropna(subset=["player_id"]).astype({"player_id": "int64"}).drop_duplicates(["date", "team_id", "player_id"])
    S = S.rename(columns={"date": "game_date"})[["game_date", "team_id", "player_id", "starter"]]
    cov = B[B.date.isin(set(S.game_date))].merge(S, left_on=["date", "team_id", "player_id"], right_on=["game_date", "team_id", "player_id"], how="left")
    return S, float(cov.starter.notna().mean()) if len(cov) else 0.0


def recent_start(box, S, target, cfg=CFG):
    """Por jogador: fração de titularidade nas últimas N aparições da temporada (mín. k com titular conhecido), senão a última."""
    W = cfg["titularidade"]
    tgt = pd.Timestamp(target).normalize()
    b = box[(box.minutes_numeric > 0) & (pd.to_datetime(box.game_date) < tgt) & (box.season_label == box.season_label.max())].copy()
    b["game_date"] = pd.to_datetime(b.game_date).dt.normalize()
    b = b.merge(S, on=["game_date", "team_id", "player_id"], how="left").sort_values(["player_id", "game_date"])
    b["st"] = b.starter.map({True: 1.0, False: 0.0, "True": 1.0, "False": 0.0})
    out = {}
    for pid, g in b.groupby("player_id"):
        last = g.st.tail(W["janela_recente"])
        if last.notna().sum() >= W["min_periods"]:
            out[pid] = float(last.mean())
        elif pd.notna(g.st.iloc[-1]):
            out[pid] = float(g.st.iloc[-1])
    return out


# ------------------------------------------------------------------ base do dia (motor congelado)
def load_engine(root):
    sys.path.insert(0, str(root))
    from challengers import bdh_io, features as ft  # noqa: E402
    spec = importlib.util.spec_from_file_location("project_v7", Path(root) / "scripts" / "project_v7.py")
    pv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pv)
    return bdh_io, ft, pv


def build_base(rec_dir, players, teams, engine_root="."):
    bdh_io, ft, pv = load_engine(Path(engine_root).resolve())
    rec = Path(rec_dir)
    d = pd.Timestamp(json.loads((rec / "manifest.json").read_text())["target_date"]).normalize()
    p = bdh_io.standardize(bdh_io.read_any(players), "players")
    t = bdh_io.standardize(bdh_io.read_any(teams), "teams")
    p, t = p[p.game_date < d].copy(), t[t.game_date < d].copy()
    fx = bdh_io.validate_fixtures(pd.read_csv(rec / "fixtures.csv", dtype={"game_id": str}))
    P, T = pv.build_target(p, t, fx, d)
    F, _ = ft.build(P, T)
    E = F[F.synthetic.astype(bool) & (F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna()].copy()
    B = E[["game_id", "team_id", "player_id", "v3_min"] + ["v3_" + s for s in M]].copy()
    B["rate_pts"] = E.r_tsa * E.eff_pps
    B["rate_fg3m"] = E.r_fg3a * E.eff_fg3
    B["rate_reb"] = E.r_reb
    B["rate_ast"] = E.r_ast
    B["target_date"] = str(d.date())
    return B


# ------------------------------------------------------------------ registro pré-jogo
def lineups(raw):
    import disponibilidade as DSP
    return DSP.times_escalacao(raw)


def record(day_dir, mode, records, players, rec_dir=None, engine_root=".", esc_file=None, now=None):
    now = now or _now()
    dd = Path(day_dir)
    tgt = dd.name
    bf = dd / f"BDH_{tgt}_E1BASE.csv"
    if not bf.exists():
        print("SOMBRA E1: sem base do dia (BDH_<d>_E1BASE.csv)"); return None
    B = pd.read_csv(bf, dtype={"game_id": str})
    ef = esc_file or (sorted(glob.glob(str(dd / f"BDH_{tgt}_{mode}_ESCALACAO_*.json"))) or [None])[-1]
    if not ef:
        print("SOMBRA E1: sem escalação nesta execução"); return None
    esc = lineups(json.loads(Path(ef).read_text(encoding="utf-8")))
    if not esc:
        print("SOMBRA E1: escalação vazia"); return None
    box = pd.read_parquet(players)
    box["team_id"], box["player_id"] = box.team_id.astype("int64"), box.player_id.astype("int64")
    S, cov = starters_by_pid(load_cache(records, tgt), box)
    rec = recent_start(box, S, tgt)
    rows = []
    for r in B.itertuples(index=False):
        t = esc.get(int(r.team_id))
        if not t or not t["status"] or not t["titulares"]:
            continue
        pid = int(r.player_id)
        if pid in t["inativos"]:
            continue
        st = 1.0 if pid in t["titulares"] else 0.0
        rows.append(dict(r._asdict(), st=st, st_rec=rec.get(pid, st), st_rec_conhecido=pid in rec, lineup_status=t["status"],
                         lineup_ts=t["ts"]))
    if not rows:
        print("SOMBRA E1: nenhum jogador com escalação"); return None
    X = shadow(pd.DataFrame(rows))
    proj = None
    if rec_dir and (Path(rec_dir) / "shadow_projections.csv").exists():
        proj = pd.read_csv(Path(rec_dir) / "shadow_projections.csv", dtype={"game_id": str})
        X = X.merge(proj[["game_id", "player_id", "start_utc"] + ["dec_mean_" + s for s in M]].rename(
            columns={f"dec_mean_{s}": f"op_{s}" for s in M}), on=["game_id", "player_id"], how="left")
    if "start_utc" not in X:
        X["start_utc"] = None
    X["generated_utc"] = now.isoformat()
    X["mode"] = mode
    X["pregame"] = [bool(pd.notna(s) and pd.Timestamp(s) > pd.Timestamp(now)) for s in X.start_utc]
    X["cobertura_cache"] = cov
    X["escalacao"] = Path(ef).name
    X["spec"] = CFG["versao"]
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    out = dd / f"BDH_{tgt}_{mode}_SOMBRAE1_{stamp}.csv"
    X.to_csv(out, index=False, float_format="%.4f")
    print(f"SOMBRA E1: {len(X)} jogadores, {int(X.mudou.sum())} com titularidade mudada, "
          f"{(X.lineup_status == 'Confirmed').mean():.0%} confirmados, cache {cov:.1%} -> {out.name}")
    return out


# ------------------------------------------------------------------ conferência (manhã seguinte)
def final_rows(day_dir):
    fs = sorted(glob.glob(str(Path(day_dir) / "BDH_*_SOMBRAE1_*.csv")))
    if not fs:
        return None
    X = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in fs], ignore_index=True)
    X = X[X.pregame.astype(str).str.lower() == "true"]
    if X.empty:
        return None
    return X.sort_values("generated_utc").groupby(["game_id", "player_id"], as_index=False).tail(1)


def divergence(day_dir):
    """Titulares 'Expected' da primeira escalação do dia × 'Confirmed' da última, por time."""
    fs = sorted(glob.glob(str(Path(day_dir) / "BDH_*_ESCALACAO_*.json")), key=lambda f: f.rsplit("_", 1)[-1])
    if len(fs) < 2:
        return None
    exp, conf = {}, {}
    for f in fs:
        try:
            esc = lineups(json.loads(Path(f).read_text(encoding="utf-8")))
        except Exception:   # noqa: BLE001
            continue
        for tid, t in esc.items():
            if t["status"] == "Expected" and tid not in exp and t["titulares"]:
                exp[tid] = set(t["titulares"])
            if t["status"] == "Confirmed" and t["titulares"]:
                conf[tid] = set(t["titulares"])
    both = [k for k in conf if k in exp]
    if not both:
        return None
    n = sum(len(conf[k]) for k in both)
    diff = sum(len(conf[k] - exp[k]) for k in both)
    return dict(times=len(both), titulares=n, divergentes=diff)


def grade(X, act):
    a = act[act.minutes_numeric.fillna(0) > 0][["player_id", "minutes_numeric"] + M].copy()
    a["player_id"] = a.player_id.astype("int64")
    X = X.copy()
    X["player_id"] = X.player_id.astype("int64")
    G = X.merge(a.rename(columns={"minutes_numeric": "real_min", **{s: "real_" + s for s in M}}), on="player_id", how="inner")
    return G


def record_eval(records, day, G, div):
    f = Path(records).joinpath(*LEDGER)
    old = pd.read_csv(f, dtype={"game_id": str}) if f.exists() else pd.DataFrame()
    if len(old) and day in set(old.target_date.astype(str)):
        return False
    G = G.assign(target_date=day, div_times=(div or {}).get("times"), div_titulares=(div or {}).get("titulares"),
                 div_divergentes=(div or {}).get("divergentes"))
    cols = ["target_date", "game_id", "team_id", "player_id", "mode", "lineup_status", "st", "st_rec", "dst", "mudou", "v3_min", "e1_min",
            "real_min"] + [f"{k}_{s}" for s in M for k in ("base", "e1", "op", "real")] + ["div_times", "div_titulares", "div_divergentes"]
    f.parent.mkdir(parents=True, exist_ok=True)
    G.reindex(columns=cols).to_csv(f, mode="a", header=not f.exists(), index=False, float_format="%.4f")
    return True


def boot_pct(a, b, dates, reps=2000, seed=7):
    df = pd.DataFrame(dict(a=a, b=b, d=dates)).groupby("d").agg(a=("a", "sum"), b=("b", "sum"))
    A, B = df.a.to_numpy(), df.b.to_numpy()
    pt = float(100 * (A.sum() - B.sum()) / B.sum()) if B.sum() > 0 else np.nan
    if len(A) < 2:
        return pt, np.nan, np.nan
    idx = np.random.default_rng(seed).integers(0, len(A), size=(reps, len(A)))
    v = 100 * (A[idx].sum(1) - B[idx].sum(1)) / B[idx].sum(1)
    return pt, float(np.quantile(v, .025)), float(np.quantile(v, .975))


def summary(H):
    if H is None or H.empty:
        return []
    H = H.dropna(subset=["real_min"])
    rows = []
    segs = [("Todos", H), ("Titularidade mudou", H[H.mudou.astype(str).str.lower() == "true"]),
            ("Só escalação confirmada", H[H.lineup_status == "Confirmed"])]
    for lab, h in segs:
        if h.empty:
            rows.append(dict(grupo=lab, n=0)); continue
        d = h.target_date.astype(str).to_numpy()
        r = dict(grupo=lab, n=len(h), rodadas=h.target_date.nunique())
        r["min"] = boot_pct((h.e1_min - h.real_min).abs(), (h.v3_min - h.real_min).abs(), d)
        for s in M:
            r[s] = boot_pct((h["e1_" + s] - h["real_" + s]).abs(), (h["base_" + s] - h["real_" + s]).abs(), d)
        if "op_pts" in h and h.op_pts.notna().any():
            k = h.op_pts.notna()
            r["pts_op"] = boot_pct((h.e1_pts[k] - h.real_pts[k]).abs(), (h.op_pts[k] - h.real_pts[k]).abs(), d[k.to_numpy()])
        rows.append(r)
    return rows


def _pc(t):
    if t is None or not np.isfinite(t[0]):
        return "—"
    f = lambda x: f"{x:+.1f}".replace(".", ",").replace("-", "−")
    ci = f" <span class='mu'>({f(t[1])} a {f(t[2])})</span>" if np.isfinite(t[1]) else ""
    return f"{f(t[0])}%{ci}"


def summary_html(rows, H, day=None):
    head = "<h2 id='sombra-e1'>Sombra E1: minutos pela escalação confirmada (pré-registrada em 05/12)</h2>"
    if not rows:
        return head + "<p class='mu'>Ainda sem rodada conferida. A sombra grava no T-30 e no T-15; nada do que é publicado muda.</p>"
    C = CFG["criterios"]
    t = []
    for r in rows:
        if not r.get("n"):
            t.append(f"<tr><td>{_h.escape(r['grupo'])}</td><td class='n'>0</td><td colspan='5' class='mu'>sem casos</td></tr>"); continue
        t.append(f"<tr><td>{_h.escape(r['grupo'])}</td><td class='n'>{r['n']}</td><td class='n'>{_pc(r['min'])}</td><td class='n'>{_pc(r['pts'])}</td>"
                 f"<td class='n'>{_pc(r['reb'])}</td><td class='n'>{_pc(r['ast'])}</td><td class='n'>{_pc(r['fg3m'])}</td></tr>")
    rd, n = int(H.target_date.nunique()), int(H.real_min.notna().sum())
    dv = H.drop_duplicates("target_date")[["div_titulares", "div_divergentes"]].apply(pd.to_numeric, errors="coerce").sum()
    dtx = f"{dv.div_divergentes / dv.div_titulares:.0%}".replace(".", ",") if dv.div_titulares > 0 else "—"
    a = rows[0]
    ok = (rd >= C["rodadas_min"] and n >= C["casos_min"] and a["min"][0] <= C["minutos_pct_max"] and a["min"][2] < 0
          and a["pts"][0] <= C["pts_pct_max"] and a["pts"][2] < 0)
    st = ("<b>dentro da régua</b>" if ok else
          ("amostra ainda abaixo da régua" if rd < C["rodadas_min"] or n < C["casos_min"] else "<b>fora da régua</b>"))
    return (head + f"<p class='mu'>Acumulado: {rd} rodada(s), {n} jogador-jogos (régua: {C['rodadas_min']} rodadas e {C['casos_min']} casos). "
            f"Situação: {st}. Titulares 'Expected' que mudaram até a confirmação: {dtx} (rejeita acima de {C['divergencia_max']:.0%}).</p>"
            "<div class='tw'><table><thead><tr><th>Grupo</th><th class='n'>n</th><th class='n'>Minutos × V3</th><th class='n'>Pontos</th>"
            f"<th class='n'>Rebotes</th><th class='n'>Assist.</th><th class='n'>Bolas de 3</th></tr></thead><tbody>{''.join(t)}</tbody></table></div>"
            "<p class='mu'>Variação do erro médio absoluto (IC 95%, bootstrap por rodada). Minutos: contra o V3. Produção: contra o mesmo modelo "
            "congelado com os minutos do V3, para isolar o efeito da escalação. Último registro antes do jogo (T-15, senão T-30). "
            "Régua: minutos ≤ −3% e pontos ≤ −0,5%, com IC abaixo de 0. Nada muda cartão, seleção ou motor.</p>")


def audit(records, day, act, no_ledger=False):
    dd = Path(records) / "reports" / day
    X = final_rows(dd)
    G = None
    if X is not None and len(X):
        G = grade(X, act)
        if not no_ledger:
            record_eval(records, day, G, divergence(dd))
    f = Path(records).joinpath(*LEDGER)
    hist = pd.read_csv(f, dtype={"game_id": str}) if f.exists() else pd.DataFrame()
    if no_ledger and G is not None and len(G):
        dv = divergence(dd) or {}
        G = G.assign(target_date=day, div_titulares=dv.get("titulares"), div_divergentes=dv.get("divergentes"))
        hist = pd.concat([hist[hist.target_date.astype(str) != day] if len(hist) else hist, G], ignore_index=True)
    return hist


def audit_block(records, day, act, no_ledger=False):
    H = audit(records, day, act, no_ledger)
    return summary_html(summary(H), H, day)


# ------------------------------------------------------------------ CLI
def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cache"); c.add_argument("--records", required=True); c.add_argument("--target", required=True)
    b = sub.add_parser("base")
    b.add_argument("--rec-dir", required=True); b.add_argument("--players", required=True); b.add_argument("--teams", required=True)
    b.add_argument("--out", required=True); b.add_argument("--engine-root", default=".")
    r = sub.add_parser("record")
    r.add_argument("--day-dir", required=True); r.add_argument("--mode", required=True); r.add_argument("--records", required=True)
    r.add_argument("--players", required=True); r.add_argument("--teams"); r.add_argument("--rec-dir"); r.add_argument("--engine-root", default=".")
    z = ap.parse_args()
    if z.cmd == "cache":
        print("E1 cache:", collect(z.records, z.target))
    elif z.cmd == "base":
        out = Path(z.out)
        tgt = json.loads((Path(z.rec_dir) / "manifest.json").read_text())["target_date"]
        f = out / f"BDH_{tgt}_E1BASE.csv"
        if f.exists():
            print(f"E1 base: já existe {f.name}"); return
        B = build_base(z.rec_dir, z.players, z.teams, z.engine_root)
        out.mkdir(parents=True, exist_ok=True)
        B.to_csv(f, index=False)
        print(f"E1 base: {len(B)} jogadores -> {f.name}")
    else:
        dd = Path(z.day_dir)
        tgt = dd.name
        if not (dd / f"BDH_{tgt}_E1BASE.csv").exists() and z.rec_dir and z.teams:
            B = build_base(z.rec_dir, z.players, z.teams, z.engine_root)
            B.to_csv(dd / f"BDH_{tgt}_E1BASE.csv", index=False)
        record(z.day_dir, z.mode, z.records, z.players, rec_dir=z.rec_dir)


if __name__ == "__main__":
    main()
