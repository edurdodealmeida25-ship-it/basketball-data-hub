"""BDH — relatórios HTML por partida (PRELIMINAR / T60 / T15).

Camada de APRESENTAÇÃO. Não calcula nem altera projeções: lê o registro prospectivo já gravado
(shadow_projections.csv do motor congelado V3 + V7.1, SHA fixado) e a base histórica, e descreve
produção, concessão, tendências, histórico comparável, disponibilidade e cenários.

Regras: nada inventado; só jogos de datas anteriores à rodada; jogo já iniciado não recebe relatório
pré-jogo; status vem só do boletim oficial válido mais recente antes do início; posições oficiais não
existem na base — funções estatísticas são proxies declarados.
"""
import argparse
import glob
import hashlib
import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

SP = ZoneInfo("America/Sao_Paulo")
ET = ZoneInfo("America/New_York")
ABBR = dict(zip(range(1610612737, 1610612767),
                "ATL BOS CLE NOP CHI DAL DEN GSW HOU LAC LAL MIA MIL MIN BKN NYK ORL IND PHI PHX POR SAC SAS OKC TOR UTA MEM WAS DET CHA".split()))
STATS = ["pts", "reb", "ast", "fg3m"]
LBL = dict(pts="Pontos", reb="Rebotes", ast="Assistências", fg3m="Cestas de 3", pra="PRA", min="Minutos")
STATUS_PT = dict(out="Fora", doubtful="Duvidoso", questionable="Questionável", probable="Provável", available="Disponível",
                 unverified="Sem status no boletim")


def h(x):
    return html.escape("" if x is None else str(x))


def f1(x, d=1):
    try:
        if x is None or (isinstance(x, float) and not np.isfinite(x)) or pd.isna(x):
            return "—"
    except (TypeError, ValueError):
        pass
    return f"{float(x):.{d}f}"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------- nomes (somente por ID exato)
def load_registry():
    """Registro estático do nba_api: ID -> nome. Nunca casa por nome aproximado."""
    import ast
    import requests
    try:
        r = requests.get("https://raw.githubusercontent.com/swar/nba_api/master/src/nba_api/stats/library/data.py", timeout=30)
        r.raise_for_status()
        for node in ast.parse(r.text).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "players" for t in node.targets):
                rows = ast.literal_eval(node.value)
                return {int(x[0]): f"{x[2]} {x[1]}" for x in rows if len(x) >= 3}, "registro nba_api (ID exato)"
    except Exception as e:
        print("::warning::registro de nomes indisponível:", repr(e))
    return {}, "indisponível"


# ---------------------------------------------------------------- base
def load_base(players, teams, date):
    p = pd.read_parquet(players)
    t = pd.read_parquet(teams)
    for d in (p, t):
        d.columns = d.columns.str.lower()
        d["game_id"] = d.game_id.astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(10)
        d["game_date"] = pd.to_datetime(d.game_date).dt.tz_localize(None).dt.normalize()
        for c in ("team_id", "opp_team_id") + (("player_id",) if "player_id" in d.columns else ()):
            d[c] = pd.to_numeric(d[c]).astype("int64")
        if "matchup" in d.columns:
            d["is_home"] = d.matchup.astype(str).str.contains(" vs. ", regex=False)
        elif "home" in d.columns:
            d["is_home"] = d.home.astype(bool)
        else:
            d["is_home"] = np.nan
    p = p[p.game_date < date].copy()
    t = t[t.game_date < date].copy()
    if "minutes_numeric" not in p.columns:
        raise SystemExit("base sem minutes_numeric — rode scripts/normalize_cloud.py")
    p["min"] = p.minutes_numeric
    t["poss"] = t.fga - t.oreb + t.tov + 0.44 * t.fta
    return p, t


def team_table(t, season):
    """Produção (o próprio time) e concessão (o adversário naquele jogo), por jogo e por 100 posses."""
    cols = ["pts", "reb", "oreb", "dreb", "ast", "fg3m", "fg3a", "fga", "fgm", "fta", "ftm", "stl", "blk", "tov", "pf", "poss"]
    cols = [c for c in cols if c in t.columns]
    cur = t[t.season_label == season].copy()
    opp = cur[["game_id", "team_id"] + cols].rename(columns={"team_id": "opp_team_id", **{c: "al_" + c for c in cols}})
    cur = cur.merge(opp, on=["game_id", "opp_team_id"], how="left")
    cur["pace"] = (cur.poss + cur.al_poss) / 2
    return cur.sort_values(["team_id", "game_date"]), cols


def team_summary(cur, cols, tid, window=None, home=None):
    g = cur[cur.team_id == tid]
    if home is not None:
        g = g[g.is_home == home]
    if window:
        g = g.tail(window)
    if g.empty:
        return None
    s = dict(n=len(g), pace=g.pace.mean())
    for c in cols:
        s[c] = g[c].mean()
        s["al_" + c] = g["al_" + c].mean()
    s["ortg"] = 100 * g.pts.sum() / g.poss.sum()
    s["drtg"] = 100 * g.al_pts.sum() / g.al_poss.sum()
    s["net"] = s["ortg"] - s["drtg"]
    s["ts"] = g.pts.sum() / (2 * (g.fga.sum() + 0.44 * g.fta.sum()))
    s["al_ts"] = g.al_pts.sum() / (2 * (g.al_fga.sum() + 0.44 * g.al_fta.sum()))
    s["fg3p"] = g.fg3m.sum() / max(g.fg3a.sum(), 1)
    s["al_fg3p"] = g.al_fg3m.sum() / max(g.al_fg3a.sum(), 1)
    for c in ("pts", "reb", "ast", "fg3m", "fg3a", "oreb", "tov"):
        s["p100_" + c] = 100 * g[c].sum() / g.poss.sum()
        s["al_p100_" + c] = 100 * g["al_" + c].sum() / g.al_poss.sum()
    s["wins"] = int((g.pts > g.al_pts).sum())
    return s


def league_ranks(cur, cols):
    rows = {tid: team_summary(cur, cols, tid) for tid in cur.team_id.unique()}
    df = pd.DataFrame(rows).T
    rk = {}
    # produção: maior = 1º; concessão: menor concedido = 1º (melhor defesa); pace maior = 1º
    for c in df.columns:
        if c in ("n", "wins"):
            continue
        asc = c.startswith("al_") or c == "drtg"
        rk[c] = df[c].astype(float).rank(ascending=asc, method="min")
    return df, pd.DataFrame(rk)


# ---------------------------------------------------------------- jogadores
def player_frame(p, t):
    tt = t[["game_id", "team_id", "fga", "fta", "tov", "poss"]].rename(columns={"fga": "t_fga", "fta": "t_fta", "tov": "t_tov", "poss": "t_poss"})
    tmin = p.groupby(["game_id", "team_id"])["min"].sum().rename("t_min").reset_index()
    q = p.merge(tt, on=["game_id", "team_id"], how="left").merge(tmin, on=["game_id", "team_id"], how="left")
    q["pra"] = q.pts + q.reb + q.ast
    q["tsa"] = q.fga + 0.44 * q.fta
    q["usg_num"] = (q.fga + 0.44 * q.fta + q.tov) * (q.t_min / 5)
    q["usg_den"] = q["min"] * (q.t_fga + 0.44 * q.t_fta + q.t_tov)
    return q


def pwin(g, n=None):
    if n:
        g = g.tail(n)
    g = g[g["min"] > 0]
    if g.empty:
        return None
    mins = g["min"].sum()
    s = dict(n=len(g), min=g["min"].mean())
    for c in ["pts", "reb", "ast", "fg3m", "pra", "fga", "fg3a", "fta", "stl", "blk", "tov"] + (["pf"] if "pf" in g.columns else []):
        s[c] = g[c].mean()
        s["pm_" + c] = g[c].sum() / mins * 36 if mins else np.nan
    s["ts"] = g.pts.sum() / (2 * g.tsa.sum()) if g.tsa.sum() else np.nan
    s["usg"] = 100 * g.usg_num.sum() / g.usg_den.sum() if g.usg_den.sum() else np.nan
    s["tsa_pm"] = g.tsa.sum() / mins * 36 if mins else np.nan
    for c in STATS + ["pra"]:
        s["med_" + c] = g[c].median()
        s["sd_" + c] = g[c].std()
    return s


def roles(s):
    """Funções estatísticas (proxies, NÃO posições oficiais), por 36 minutos na temporada."""
    if not s or s["min"] < 8:
        return ["baixo volume"] if s else []
    r = []
    if s["pm_ast"] >= 7:
        r.append("criador primário")
    elif s["pm_ast"] >= 4.5:
        r.append("criador secundário")
    if s["pm_fg3a"] >= 7:
        r.append("arremessador")
    if s["pm_reb"] >= 10:
        r.append("reboteiro")
    if s["pm_blk"] >= 1.8:
        r.append("protetor de aro")
    if s["pm_fga"] >= 16 and s["pm_fg3a"] < 7:
        r.append("finalizador")
    if s["usg"] >= 27:
        r.append("alto Usage")
    if s["usg"] < 15 and not r:
        r.append("baixo volume")
    return r or ["função mista"]


# ---------------------------------------------------------------- similaridade (descritiva)
SIM = dict(pts=["al_p100_pts", "al_ts"], reb=["al_p100_reb", "al_p100_oreb"], ast=["al_p100_ast", "al_ts"], fg3m=["al_p100_fg3a", "al_fg3p"])


def similar_teams(df, opp, metric, k=6):
    cols = SIM[metric]
    z = df[cols].astype(float)
    z = (z - z.mean()) / z.std(ddof=0)
    d = ((z - z.loc[opp]) ** 2).sum(axis=1) ** 0.5
    return d.drop(index=opp, errors="ignore").sort_values().head(k).index.tolist()


# ---------------------------------------------------------------- convergência
def evidence(ps, s5, s10, metric, opp_rank_conc, sim_mean, status, b2b):
    """Uma direção por dimensão (+1 alta, -1 baixa, 0 neutra/insuficiente). Minutos, tentativas e
    produção do mesmo fenômeno contam UMA vez (dimensão volume)."""
    ev = {}
    ev["Disponibilidade"] = (-1, f"status {STATUS_PT.get(status, status)}") if status in ("doubtful", "questionable") else (0, f"status {STATUS_PT.get(status, status)}")
    if s5 and ps and s5["n"] >= 4:
        dmin = s5["min"] - ps["min"]
        vol_key = dict(pts="tsa_pm", reb="pm_reb", ast="pm_ast", fg3m="pm_fg3a")[metric]
        dvol = (s5[vol_key] - ps[vol_key]) / max(ps[vol_key], 0.1)
        sig = 0
        if dmin >= 3 or (dvol >= 0.12 and dmin > -2):
            sig = 1
        elif dmin <= -3 or (dvol <= -0.12 and dmin < 2):
            sig = -1
        ev["Volume"] = (sig, f"L5 {f1(s5['min'])} min vs {f1(ps['min'])} na temporada; volume/36 L5 {f1(s5[vol_key])} vs {f1(ps[vol_key])}")
        if metric in ("pts", "fg3m"):
            eff5 = s5["ts"] if metric == "pts" else (s5["fg3m"] / max(s5["fg3a"], 0.01))
            effs = ps["ts"] if metric == "pts" else (ps["fg3m"] / max(ps["fg3a"], 0.01))
            de = eff5 - effs
            e_sig = 1 if de >= 0.05 else -1 if de <= -0.05 else 0
            ev["Eficiência"] = (e_sig, f"{'TS%' if metric == 'pts' else '3P%'} L5 {f1(100*eff5)}% vs {f1(100*effs)}% na temporada" +
                                (" — alta sustentada só por aproveitamento tende a regredir" if e_sig == 1 and sig <= 0 else ""))
    if opp_rank_conc is not None and np.isfinite(opp_rank_conc):
        r = int(opp_rank_conc)
        ev["Adversário"] = (1 if r >= 24 else -1 if r <= 7 else 0, f"adversário é o {r}º que menos concede por 100 posses nesta métrica (1º = melhor defesa)")
    if sim_mean is not None and ps and sim_mean[1] >= 3:
        diff = (sim_mean[0] - ps[metric]) / max(ps[metric], 0.5)
        ev["Histórico comparável"] = (1 if diff >= 0.15 else -1 if diff <= -0.15 else 0, f"{f1(sim_mean[0])} em {sim_mean[1]} jogos contra adversários semelhantes vs {f1(ps[metric])} geral")
    if b2b:
        ev["Contexto"] = (-1, "segundo jogo em noites consecutivas (back-to-back)")
    return ev


def verdict(ev):
    """Convergência exige 3+ dimensões alinhadas, sem oposição, e que uma delas seja o VOLUME do próprio
    jogador (sinais só de equipe/adversário/calendário não bastam). Conflito: volume contra outra dimensão."""
    pos = [k for k, (s, _) in ev.items() if s > 0]
    neg = [k for k, (s, _) in ev.items() if s < 0]
    vol = ev.get("Volume", (0, ""))[0]
    if len(pos) >= 3 and not neg and vol > 0:
        return "convergência de alta", pos, neg
    if len(neg) >= 3 and not pos and vol < 0:
        return "convergência de baixa", pos, neg
    if (vol > 0 and neg) or (vol < 0 and pos):
        return "sinais em conflito", pos, neg
    return "sem conclusão robusta", pos, neg


# ---------------------------------------------------------------- HTML
CSS = """
:root{--bg:#f7f8fa;--fg:#17202b;--mut:#5b6775;--card:#fff;--line:#dde3ea;--acc:#1d5fa8;--up:#1f7a4d;--dn:#b3412e;--warn:#9a6b00}
@media (prefers-color-scheme:dark){:root{--bg:#12161c;--fg:#e6ebf1;--mut:#9aa6b3;--card:#1a2029;--line:#2c3540;--acc:#7fb0ea;--up:#5fc08f;--dn:#ef8a75;--warn:#e0b84f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:1180px;margin:auto;padding:16px}h1{font-size:1.5rem;margin:.2em 0}h2{font-size:1.15rem;margin-top:1.6em;border-bottom:2px solid var(--line);padding-bottom:4px}
h3{font-size:1rem;margin:1.2em 0 .4em}.mut{color:var(--mut)}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin:10px 0}
.tw{overflow-x:auto;-webkit-overflow-scrolling:touch}table{border-collapse:collapse;font-size:13px;width:100%}th,td{padding:5px 7px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{position:sticky;top:0;background:var(--card);font-weight:600}td:first-child,th:first-child{text-align:left}
.up{color:var(--up);font-weight:600}.dn{color:var(--dn);font-weight:600}.warn{color:var(--warn);font-weight:600}
.pill{display:inline-block;padding:1px 8px;border-radius:99px;border:1px solid var(--line);font-size:12px;margin:1px}
details{margin:6px 0}summary{cursor:pointer;font-weight:600}nav a{margin-right:12px;color:var(--acc)}code{font-size:12px;word-break:break-all}
ul{padding-left:20px}
"""


def tbl(head, rows):
    out = ['<div class="tw"><table><thead><tr>' + "".join(f"<th>{h(x)}</th>" for x in head) + "</tr></thead><tbody>"]
    for r in rows:
        out.append("<tr>" + "".join(f"<td>{x}</td>" for x in r) + "</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def arrow(sig):
    return '<span class="up">▲</span>' if sig > 0 else '<span class="dn">▼</span>' if sig < 0 else "■"


def render_game(G, ctx):
    p, cur, cols, lg, rk, q, proj, scen, inj, names, meta = (ctx[k] for k in ("p", "cur", "cols", "lg", "rk", "q", "proj", "scen", "inj", "names", "meta"))
    gid, home, away, tip = G.game_id, int(G.home_team_id), int(G.away_team_id), G.start_utc
    tip_sp = tip.tz_convert(SP)
    A, H = ABBR[away], ABBR[home]
    now = pd.Timestamp.now(tz="UTC")
    pr = proj[proj.game_id == gid].copy()
    parts = [f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
             f"<title>BDH {A} @ {H} {ctx['mode']}</title><style>{CSS}</style></head><body><main>"]
    parts.append(f"<p class='mut'>Basketball Data Hub · relatório {h(ctx['mode'])} · gerado {now.tz_convert(SP):%d/%m/%Y %H:%M} (Brasília) / {now:%H:%M} UTC</p>")
    parts.append(f"<h1>{A} @ {H}</h1><p><b>Início oficial:</b> {tip_sp:%d/%m %H:%M} Brasília · {tip.tz_convert(ET):%H:%M} ET · {tip:%Y-%m-%d %H:%M} UTC · "
                 f"<b>Entrega T-60 prevista:</b> {(tip_sp - pd.Timedelta(minutes=60)):%H:%M} Brasília</p>")
    parts.append("<nav><a href='#b1'>Resumo</a><a href='#b2'>Coletivo</a><a href='#b3'>Individual</a><a href='#b4'>Histórico</a><a href='#b6'>Cenários</a><a href='#b7'>Conclusão</a><a href='#b8'>Rastreabilidade</a></nav>")

    # ---- contexto coletivo
    S = {tid: dict(season=team_summary(cur, cols, tid), l3=team_summary(cur, cols, tid, 3), l5=team_summary(cur, cols, tid, 5),
                   l10=team_summary(cur, cols, tid, 10), l15=team_summary(cur, cols, tid, 15),
                   loc=team_summary(cur, cols, tid, home=(tid == home))) for tid in (away, home)}
    last = {tid: cur[cur.team_id == tid].game_date.max() for tid in (away, home)}
    gday = tip.tz_convert(ET).tz_localize(None).normalize()
    rest = {tid: (gday - last[tid]).days if pd.notna(last[tid]) else None for tid in (away, home)}
    b2b = {tid: rest[tid] == 1 for tid in (away, home)}
    pace_exp = np.nanmean([S[away]["season"]["pace"], S[home]["season"]["pace"]])
    net_gap = S[home]["season"]["net"] - S[away]["season"]["net"]

    # ---- disponibilidade
    inj_g = inj[inj.team_id.isin([home, away])] if inj is not None and len(inj) else pd.DataFrame()
    stat_of = {}
    if len(inj_g):
        for r in inj_g.itertuples():
            if pd.notna(r.player_id):
                stat_of[int(r.player_id)] = str(r.status).lower()
    outs = inj_g[inj_g.status.str.lower() == "out"] if len(inj_g) else inj_g
    doubts = inj_g[inj_g.status.str.lower().isin(["doubtful", "questionable"])] if len(inj_g) else inj_g
    not_sub = sorted(set(inj_g[inj_g.status == "NOT_YET_SUBMITTED"].team.dropna())) if len(inj_g) else []
    rep_time = ctx["inj_meta"].get("report_time_et") if ctx.get("inj_meta") else None

    # ---- jogadores
    season = ctx["season"]
    cards, conv_rows, all_ev = [], [], []
    for tid, oid in ((away, home), (home, away)):
        tp = pr[pr.team_id == tid].copy()
        tp["v3_min"] = tp.v3_min.astype(float)
        tp = tp.sort_values("v3_min", ascending=False)
        opp_df = lg
        for r in tp.itertuples():
            pid = int(r.player_id)
            g_all = q[q.player_id == pid].sort_values("game_date")
            g_s = g_all[(g_all.season_label == season) & (g_all.team_id == tid)]
            ps, s5, s10 = pwin(g_s), pwin(g_s, 5), pwin(g_s, 10)
            st = str(r.status) if pd.notna(r.status) else "unverified"
            evs = {}
            for m in STATS:
                sims = similar_teams(opp_df, oid, m)
                gs = g_all[(g_all.season_label == season) & g_all.opp_team_id.isin(sims) & (g_all["min"] > 0)]
                sim_mean = (gs[m].mean(), len(gs)) if len(gs) else None
                rcol = {"pts": "al_p100_pts", "reb": "al_p100_reb", "ast": "al_p100_ast", "fg3m": "al_p100_fg3m"}[m]
                evs[m] = evidence(ps, s5, s10, m, rk.loc[oid, rcol] if oid in rk.index else None, sim_mean, st, b2b[tid])
            all_ev.append((pid, tid, r, ps, s5, s10, evs, g_all))
    # ---- Bloco 1 resumo
    parts.append("<h2 id='b1'>1 · Resumo executivo</h2><div class='card'>")
    fav = H if net_gap > 0 else A
    parts.append(f"<p><b>Contexto.</b> Ritmo esperado ≈ {f1(pace_exp)} posses (média simples do pace das duas equipes na temporada; liga {f1(lg.pace.mean())}). "
                 f"Net Rating na temporada: {A} {f1(S[away]['season']['net'])}, {H} {f1(S[home]['season']['net'])} — diferença de {f1(abs(net_gap))} pontos/100 a favor de {fav} antes do mando. "
                 + ("Diferença grande: há risco de jogo desequilibrado e de menos minutos para titulares no 4º período. " if abs(net_gap) >= 8 else "")
                 + f"Descanso: {A} {rest[away] if rest[away] is not None else '?'} dia(s), {H} {rest[home] if rest[home] is not None else '?'} dia(s)"
                 + "".join(f"; <span class='warn'>{ABBR[t]} em back-to-back</span>" for t in (away, home) if b2b[t]) + ".</p>")
    tops = []
    is_out = lambda r_: str(r_.status).lower() == "out"
    for pid, tid, r, ps, s5, s10, evs, _ in all_ev:
        if ps and ps["min"] >= 20 and not is_out(r):
            for m in STATS:
                v, pos, neg = verdict(evs[m])
                if v.startswith("convergência"):
                    tops.append((names.get(pid, f"ID {pid}"), ABBR[tid], LBL[m], v, pos))
    parts.append("<p><b>Principais convergências (jogadores com 20+ min):</b> " + (", ".join(f"{h(n)} ({t}) — {l}: {v}" for n, t, l, v, _ in tops[:8]) or "nenhuma com 3+ dimensões alinhadas e sem conflito.") + "</p>")
    confl = [(names.get(pid, f"ID {pid}"), ABBR[tid], LBL[m]) for pid, tid, r, ps, s5, s10, evs, _ in all_ev if ps and ps["min"] >= 24 and not is_out(r) for m in STATS if verdict(evs[m])[0] == "sinais em conflito"]
    parts.append("<p><b>Conflitos relevantes (24+ min):</b> " + (", ".join(f"{h(n)} ({t}) {l}" for n, t, l in confl[:8]) or "nenhum.") + "</p>")
    parts.append("<p><b>Desfalques (boletim oficial):</b> " + (", ".join(f"{h(x.player)} ({ABBR.get(int(x.team_id), '?')}, {STATUS_PT.get(str(x.status).lower(), x.status)})" for x in pd.concat([outs, doubts]).itertuples() if isinstance(x.player, str)) or "nenhum listado.")
                 + (f" <span class='warn'>Boletim ainda não enviado por: {h(', '.join(not_sub))}.</span>" if not_sub else "")
                 + f" <span class='mut'>Boletim usado: {h(rep_time) if rep_time else 'indisponível'} ET.</span></p>")
    # mudanças de status desde o registro anterior da mesma rodada (essencial na revisão T-15)
    ps_, cs_ = ctx.get("prev_status"), ctx.get("cur_status")
    if cs_ is not None:
        cur_m = {(int(a), int(b)): (c, n) for a, b, c, n in zip(cs_.player_id, cs_.team_id, cs_.status, cs_.player) if int(b) in (home, away)}
        if ps_ is not None:
            prv_m = {(int(a), int(b)): c for a, b, c in zip(ps_.player_id, ps_.team_id, ps_.status) if int(b) in (home, away)}
            ch = [(n, prv_m.get(k, "não listado"), c) for k, (c, n) in cur_m.items() if prv_m.get(k) != c]
            ch += [(names.get(k[0], f"ID {k[0]}"), c, "não listado") for k, c in prv_m.items() if k not in cur_m]
            parts.append(f"<p><b>Mudanças de status desde o registro anterior ({h(ps_.prev_dir.iloc[0])}):</b> "
                         + ("; ".join(f"{h(n)}: {STATUS_PT.get(str(a).lower(), a)} → <b>{STATUS_PT.get(str(b).lower(), b)}</b>" for n, a, b in ch) if ch else "nenhuma mudança material (conferência registrada).") + "</p>")
    parts.append("<p class='mut'><b>Limitações.</b> Projeções são do registro prospectivo; V7.1 é candidato congelado em validação (não promovido). Sem escalações confirmadas nem posições oficiais. "
                 "Histórico comparável e funções são descritivos. Ausência no boletim não confirma disponibilidade.</p></div>")

    # ---- Bloco 2 coletivo
    parts.append("<h2 id='b2'>2 · Análise coletiva — produção × concessão</h2>")
    rows_def = [("Pontos", "pts"), ("Rebotes", "reb"), ("Reb. ofensivos", "oreb"), ("Reb. defensivos", "dreb"), ("Assistências", "ast"), ("Cestas de 3", "fg3m"),
                ("Tentativas de 3", "fg3a"), ("Arremessos (FGA)", "fga"), ("Lances livres (FTA)", "fta"), ("Roubos", "stl"), ("Tocos", "blk"), ("Turnovers", "tov"), ("Faltas", "pf")]
    for win, lab in (("season", "Temporada"), ("l10", "Últimos 10"), ("l5", "Últimos 5")):
        a, b = S[away][win], S[home][win]
        if not a or not b:
            continue
        head = ["Métrica (por jogo)", f"{A} produz", f"{H} concede", f"{H} produz", f"{A} concede"]
        rows = []
        for nm, c in rows_def:
            if c not in cols:
                continue
            rk_p = f" <span class='mut'>({int(rk.loc[away, c])}º)</span>" if win == "season" and c in rk.columns else ""
            rk_c = lambda t_: f" <span class='mut'>({int(rk.loc[t_, 'al_' + c])}º)</span>" if win == "season" and "al_" + c in rk.columns else ""
            rk_p2 = f" <span class='mut'>({int(rk.loc[home, c])}º)</span>" if win == "season" and c in rk.columns else ""
            rows.append([nm, f1(a[c]) + rk_p, f1(b["al_" + c]) + rk_c(home), f1(b[c]) + rk_p2, f1(a["al_" + c]) + rk_c(away)])
        for nm, k in (("Pace", "pace"), ("Offensive Rating", "ortg"), ("Defensive Rating", "drtg"), ("Net Rating", "net")):
            rows.append([nm, f1(a[k]) + (f" <span class='mut'>({int(rk.loc[away, k])}º)</span>" if win == "season" else ""), "", f1(b[k]) + (f" <span class='mut'>({int(rk.loc[home, k])}º)</span>" if win == "season" else ""), ""])
        rows.append(["TS% (produzido / concedido)", f1(100 * a["ts"]), f1(100 * b["al_ts"]), f1(100 * b["ts"]), f1(100 * a["al_ts"])])
        rows.append(["3P% (produzido / concedido)", f1(100 * a["fg3p"]), f1(100 * b["al_fg3p"]), f1(100 * b["fg3p"]), f1(100 * a["al_fg3p"])])
        for nm, c in (("Pontos /100 posses", "pts"), ("Rebotes /100", "reb"), ("Assistências /100", "ast"), ("Cestas de 3 /100", "fg3m"), ("Tentativas de 3 /100", "fg3a")):
            rows.append([nm, f1(a["p100_" + c]), f1(b["al_p100_" + c]), f1(b["p100_" + c]), f1(a["al_p100_" + c])])
        parts.append(f"<h3>{lab} <span class='mut'>({A} {a['n']} jogos, {a['wins']}V · {H} {b['n']} jogos, {b['wins']}V)</span></h3>")
        parts.append(tbl(head, rows))
    parts.append("<p class='mut'>Ranking entre parênteses (temporada): produção, 1º = maior; concessão e Defensive Rating, 1º = quem menos cede. "
                 "Posses estimadas por FGA − OREB + TOV + 0,44·FTA. Valores por jogo dependem do ritmo — compare também as linhas por 100 posses antes de concluir que uma defesa é fraca.</p>")
    loc_rows = []
    for tid in (away, home):
        s_ = S[tid]["loc"]
        if s_:
            loc_rows.append([f"{ABBR[tid]} {'em casa' if tid == home else 'fora'}", s_["n"], f1(s_["pts"]), f1(s_["al_pts"]), f1(s_["ortg"]), f1(s_["drtg"]), f1(s_["net"]), f1(s_["pace"])])
        s3 = S[tid]["l3"]
        if s3:
            loc_rows.append([f"{ABBR[tid]} últimos 3 (complementar)", s3["n"], f1(s3["pts"]), f1(s3["al_pts"]), f1(s3["ortg"]), f1(s3["drtg"]), f1(s3["net"]), f1(s3["pace"])])
    parts.append("<h3>Mando e forma curta</h3>" + tbl(["Recorte", "Jogos", "Pts", "Pts cedidos", "ORtg", "DRtg", "Net", "Pace"], loc_rows))
    h2h = cur[(cur.team_id == home) & (cur.opp_team_id == away)]
    if len(h2h):
        parts.append("<p><b>Confronto direto na temporada:</b> " + "; ".join(f"{d:%d/%m} {H} {int(a_)}–{int(b_)} {A}" for d, a_, b_ in zip(h2h.game_date, h2h.pts, h2h.al_pts)) + "</p>")

    # ---- Bloco 3 individual
    parts.append("<h2 id='b3'>3 · Análise individual</h2><p class='mut'>Ordenado por minutos projetados (V3). Projeções do registro prospectivo; V3 = baseline oficial; V7.1 = candidato congelado (média e mediana separadas; intervalo 10–90%). "
                 "Jogador <b>Fora</b> no boletim permanece listado só para auditoria, sem tratamento como disponível.</p>")
    for tid in (away, home):
        rows = []
        for pid, t_, r, ps, s5, s10, evs, _ in all_ev:
            if t_ != tid:
                continue
            st = str(r.status) if pd.notna(r.status) else "unverified"
            cls = "dn" if st == "out" else "warn" if st in ("doubtful", "questionable") else ""
            nm = h(names.get(pid, f"ID {pid}"))
            rl = ", ".join(roles(ps))
            rows.append([f"<b>{nm}</b><br><span class='mut'>{h(rl)}</span>", f"<span class='{cls}'>{STATUS_PT.get(st, st)}</span>",
                         f"{f1(r.v3_min)}<br><span class='mut'>T {f1(ps['min']) if ps else '—'} · L5 {f1(s5['min']) if s5 else '—'}</span>"]
                        + [f"<b>{f1(getattr(r, 'v3_' + m))}</b> | {f1(getattr(r, 'dec_mean_' + m))} | {f1(getattr(r, 'dec_med_' + m), 0)}<br>"
                           f"<span class='mut'>[{f1(getattr(r, 'p10_' + m), 0)}–{f1(getattr(r, 'p90_' + m), 0)}] · T {f1(ps[m]) if ps else '—'} · L5 {f1(s5[m]) if s5 else '—'} · L10 {f1(s10[m]) if s10 else '—'}</span>"
                           for m in STATS]
                        + [f"<b>{f1(r.v3_pra)}</b> | {f1(r.dec_mean_pra)}<br><span class='mut'>T {f1(ps['pra']) if ps else '—'} · L5 {f1(s5['pra']) if s5 else '—'}</span>",
                           f"{f1(ps['usg']) if ps else '—'} / {f1(100 * ps['ts']) if ps else '—'}<br><span class='mut'>L5 {f1(s5['usg']) if s5 else '—'} / {f1(100 * s5['ts']) if s5 else '—'}</span>"])
        parts.append(f"<h3>{ABBR[tid]}</h3>" + tbl(["Jogador · função (proxy)", "Status", "Min proj.", "Pontos V3 | V7.1 média | mediana", "Rebotes", "Assistências", "Cestas de 3", "PRA V3 | V7.1", "USG% / TS%"], rows))
        nproj = q[(q.team_id == tid) & (q.season_label == season)]
        recent = cur[cur.team_id == tid].game_id.tail(10)
        miss = nproj[nproj.game_id.isin(recent) & ~nproj.player_id.isin(pr.player_id) & (nproj["min"] > 0)].groupby("player_id")["min"].agg(["count", "mean"])
        if len(miss):
            parts.append("<p class='mut'>Atuaram nos últimos 10 jogos mas sem projeção (menos de 10 jogos na temporada ou troca de equipe — regra de elegibilidade do V3): "
                         + ", ".join(f"{h(names.get(int(i), f'ID {i}'))} ({int(c)} j, {f1(m_)} min)" for i, (c, m_) in miss.sort_values("mean", ascending=False).iterrows()) + "</p>")

    # ---- Bloco 4 histórico comparável + Bloco 5 interpretação
    parts.append("<h2 id='b4'>4 · Histórico comparável e 5 · Interpretação</h2><p class='mut'>Para jogadores com 20+ minutos na temporada. Adversários semelhantes: os 6 times mais próximos do adversário de hoje no perfil de concessão específico de cada métrica "
                 "(pontos: pontos/100 e TS% cedidos; rebotes: rebotes/100 e rebotes ofensivos/100 cedidos; assistências: assistências/100 e TS% cedidos; 3: tentativas de 3/100 e 3P% cedidos), "
                 "usando o perfil da temporada atual completo até ontem — leitura descritiva, sem efeito na projeção. Confronto direto inclui temporadas anteriores, com a equipe em que o jogador atuava.</p>")
    for pid, tid, r, ps, s5, s10, evs, g_all in all_ev:
        if not ps or ps["min"] < 20:
            continue
        if is_out(r):
            parts.append(f"<p class='card dn'>{h(names.get(pid, f'ID {pid}'))} ({ABBR[tid]}) — FORA pelo boletim oficial: sem leitura operacional; projeção preservada só para auditoria.</p>")
            continue
        oid = away if tid == home else home
        nm = names.get(pid, f"ID {pid}")
        st = str(r.status) if pd.notna(r.status) else "unverified"
        parts.append(f"<details class='card'><summary>{h(nm)} ({ABBR[tid]}) — {STATUS_PT.get(st, st)} · " + " · ".join(f"{LBL[m]}: {verdict(evs[m])[0]}" for m in STATS) + "</summary>")
        # interpretação por métrica
        for m in STATS:
            v, pos, neg = verdict(evs[m])
            parts.append(f"<p><b>{LBL[m]}</b> — {v}. " + "; ".join(f"{arrow(s)} <i>{k}</i>: {h(txt)}" for k, (s, txt) in evs[m].items()) + "</p>")
        # comparáveis
        hh = g_all[(g_all.opp_team_id == oid) & (g_all["min"] > 0)].sort_values("game_date", ascending=False).head(8)
        if len(hh):
            parts.append("<h3>Mesmo adversário</h3>" + tbl(["Data", "Temp.", "Equipe", "Mando", "Min", "Pts", "Reb", "Ast", "3PM"],
                         [[f"{d.game_date:%d/%m/%Y}", d.season_label, ABBR.get(d.team_id, "?"), "casa" if d.is_home is True else "fora" if d.is_home is False else "?", f1(d["min"]), int(d.pts), int(d.reb), int(d.ast), int(d.fg3m)] for _, d in hh.iterrows()]))
        else:
            parts.append("<p class='mut'>Sem jogos contra este adversário na base (2023-24 em diante).</p>")
        sims = similar_teams(lg, oid, "pts")
        gs = g_all[(g_all.season_label == season) & g_all.opp_team_id.isin(sims) & (g_all["min"] > 0)].sort_values("game_date")
        if len(gs):
            parts.append(f"<h3>Adversários semelhantes — perfil de pontos ({', '.join(ABBR[s] for s in sims)})</h3>"
                         + tbl(["Data", "Adv.", "Mando", "Min", "Pts", "Reb", "Ast", "3PM"], [[f"{d.game_date:%d/%m}", ABBR.get(d.opp_team_id, "?"), "casa" if d.is_home is True else "fora" if d.is_home is False else "?", f1(d["min"]), int(d.pts), int(d.reb), int(d.ast), int(d.fg3m)] for _, d in gs.iterrows()])
                         + f"<p class='mut'>{len(gs)} jogos · pontos: média {f1(gs.pts.mean())}, mediana {f1(gs.pts.median())}, desvio {f1(gs.pts.std())} · minutos médios {f1(gs['min'].mean())}. Amostra pequena: não é evidência definitiva.</p>")
        parts.append("</details>")

    # ---- Bloco 6 cenários
    parts.append("<h2 id='b6'>6 · Cenários de disponibilidade</h2><div class='card'>")
    parts.append("<p><b>Elenco base:</b> projeções acima consideram somente status declarados no boletim; jogadores <b>Fora</b> já são excluídos da redistribuição; nenhuma ausência foi presumida.</p>")
    sc = scen[scen.game_id == gid] if scen is not None and len(scen) else pd.DataFrame()
    if len(sc):
        for dp, grp in sc.groupby("jogador_em_duvida"):
            nmd = names.get(int(dp), f"ID {dp}")
            j = grp[grp.hipotese == "joga"].set_index("player_id")
            f_ = grp[grp.hipotese == "fora"].set_index("player_id")
            idx = j.index.intersection(f_.index)
            dd = pd.DataFrame({"min": f_.loc[idx, "cond_min"] - j.loc[idx, "cond_min"], "pts": f_.loc[idx, "cond_pts"] - j.loc[idx, "cond_pts"],
                               "ast": f_.loc[idx, "cond_ast"] - j.loc[idx, "cond_ast"], "reb": f_.loc[idx, "cond_reb"] - j.loc[idx, "cond_reb"]}).sort_values("min", ascending=False)
            dd = dd[dd["min"].abs() >= 0.5]
            parts.append(f"<h3>Se {h(nmd)} ({STATUS_PT.get(stat_of.get(int(dp), ''), 'em dúvida')}) não jogar</h3>"
                         + (tbl(["Companheiro", "Δ min", "Δ pts", "Δ reb", "Δ ast"], [[h(names.get(int(i), f'ID {i}')), f"{x['min']:+.1f}", f"{x.pts:+.1f}", f"{x.reb:+.1f}", f"{x.ast:+.1f}"] for i, x in dd.head(8).iterrows()]) if len(dd) else "<p class='mut'>Sem mudança relevante estimada (&lt;0,5 min).</p>"))
        parts.append("<p class='mut'>Cenários condicionais do motor (modelo de cenário ajustado com disponibilidade conhecida depois do fato no histórico). Não são previsões de que o jogador jogará ou não.</p>")
    else:
        parts.append("<p>Sem jogadores relevantes (15+ min) declarados como Duvidoso/Questionável neste jogo no boletim usado — nenhum cenário condicional gerado.</p>")
    parts.append("</div>")

    # ---- Bloco 7 conclusão
    parts.append("<h2 id='b7'>7 · Conclusão</h2><div class='card'><ul>")
    if tops:
        for n, t, l, v, pos in tops[:6]:
            parts.append(f"<li><b>{h(n)} ({t}) — {l}:</b> {v}; dimensões alinhadas: {', '.join(pos)}.</li>")
    else:
        parts.append("<li>Nenhuma hipótese individual com convergência robusta (3+ dimensões independentes alinhadas, sem conflito).</li>")
    parts.append(f"<li><b>Ritmo:</b> {'acima' if pace_exp > lg.pace.mean() + 1.5 else 'abaixo' if pace_exp < lg.pace.mean() - 1.5 else 'próximo'} da média da liga ({f1(pace_exp)} vs {f1(lg.pace.mean())}).</li>")
    if abs(net_gap) >= 8:
        parts.append(f"<li><b>Atenção:</b> diferença de Net Rating de {f1(abs(net_gap))}/100 — risco de minutos reduzidos para titulares em caso de placar elástico.</li>")
    if not_sub or len(doubts):
        parts.append("<li><b>Informação insuficiente:</b> " + ("; ".join([f"boletim não enviado por {', '.join(not_sub)}"] if not_sub else []) + (f"{len(doubts)} jogador(es) em dúvida" if len(doubts) else "")) + ". Conferir revisão T-15.</li>")
    parts.append("<li><b>Acompanhar na auditoria:</b> minutos reais vs projetados, participação dos jogadores em dúvida, prorrogação e placar elástico.</li></ul></div>")

    # ---- Bloco 8 rastreabilidade
    parts.append("<h2 id='b8'>8 · Rastreabilidade</h2><div class='card'><ul>")
    parts.append(f"<li>ID da partida: <code>{h(gid)}</code> (ESPN) · tipo de registro: {h(pr.record_type.iloc[0] if len(pr) else '—')}</li>")
    parts.append(f"<li>Registro prospectivo: <code>{h(ctx['rec_dir'])}</code> · run_id <code>{h(meta.get('run_id'))}</code> · gerado {h(meta.get('generated_at_utc'))}</li>")
    parts.append(f"<li>Motor (V3 + V7.1 congelado): <code>{h(meta.get('git_sha'))}</code> · spec {h(meta.get('spec_version'))} · relatório: <code>{h(ctx['ops_sha'])}</code></li>")
    parts.append(f"<li>Base: histórico até {h(meta.get('history_max_date'))} · sha256 jogadores <code>{h(meta.get('inputs', {}).get('players', '')[:16])}</code> · equipes <code>{h(meta.get('inputs', {}).get('teams', '')[:16])}</code></li>")
    parts.append(f"<li>Boletim oficial: {h(ctx['inj_meta'].get('source') if ctx.get('inj_meta') else 'indisponível')} · publicado {h(rep_time)} ET · coletado {h(ctx['inj_meta'].get('fetched_at_utc') if ctx.get('inj_meta') else '—')} UTC</li>")
    parts.append(f"<li>Fontes: basketball-data.billmill.org (estatísticas), ESPN scoreboard (calendário e horário), official.nba.com (boletim); nomes: {h(ctx['name_src'])}. Execução: {h(ctx['run_url'])}</li>")
    parts.append("<li>Status da entrega: ver manifesto do dia (SLA).</li></ul></div>")
    parts.append("<p class='mut'>Análise estatística independente de linhas de casas de apostas. Médias ≠ medianas. Sinais correlacionados (minutos, tentativas, pontos, PRA) contam como uma única dimensão.</p></main></body></html>")
    return "".join(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--rec-dir", required=True, help="pasta do registro prospectivo desta execução")
    ap.add_argument("--injury-dir", default="data/injury_reports")
    ap.add_argument("--mode", choices=["PRELIMINAR", "T60", "T15"], required=True)
    ap.add_argument("--window-min", type=int, default=0, help="T60/T15: só jogos que começam nos próximos N minutos (0 = todos)")
    ap.add_argument("--out", required=True); ap.add_argument("--ops-sha", default="unknown"); ap.add_argument("--run-url", default="local")
    z = ap.parse_args()
    rec = Path(z.rec_dir)
    meta = json.loads((rec / "manifest.json").read_text())
    proj = pd.read_csv(rec / "shadow_projections.csv", dtype={"game_id": str})
    scen = pd.read_csv(rec / "shadow_scenarios.csv", dtype={"game_id": str}) if (rec / "shadow_scenarios.csv").exists() else None
    fx = pd.read_csv(rec / "fixtures.csv", dtype={"game_id": str})
    fx["start_utc"] = pd.to_datetime(fx.start_utc, utc=True)
    target = pd.Timestamp(meta["target_date"])
    season = f"{target.year if target.month >= 10 else target.year - 1}-{(target.year + 1 if target.month >= 10 else target.year) % 100:02d}"
    p, t = load_base(z.players, z.teams, target)
    names, name_src = {}, "indisponível"
    if "player_name" in p.columns:
        names = p.sort_values("game_date").drop_duplicates("player_id", keep="last").set_index("player_id").player_name.astype(str).to_dict()
        name_src = "base (player_name)"
    if not names:
        names, name_src = load_registry()
    cur, cols = team_table(t, season)
    lg, rk = league_ranks(cur, cols)
    q = player_frame(p, t)
    # boletim: o mais recente coletado nesta execução (já filtrado por horário no status do motor)
    inj, inj_meta = None, {}
    js = sorted(glob.glob(f"{z.injury_dir}/**/*.json", recursive=True))
    if js:
        inj_meta = json.loads(Path(js[-1]).read_text())
        csvs = sorted(glob.glob(f"{z.injury_dir}/**/injury_report_*.csv", recursive=True))
        if csvs:
            inj = pd.read_csv(csvs[-1], dtype={"player_id": "Int64", "team_id": "Int64"})
    if inj is not None and len(inj):
        for r in inj.dropna(subset=["player_id", "player"]).itertuples():
            if int(r.player_id) not in names and "," in str(r.player):
                a, b = str(r.player).split(",", 1)
                names[int(r.player_id)] = f"{b.strip()} {a.strip()}"
    prev_status = None
    prevs = sorted(d for d in glob.glob(str(rec.parent / "*")) if Path(d).name < rec.name and (Path(d) / "status_pre_jogo.csv").exists())
    if prevs:
        prev_status = pd.read_csv(Path(prevs[-1]) / "status_pre_jogo.csv").assign(prev_dir=Path(prevs[-1]).name)
    cur_status = pd.read_csv(rec / "status_pre_jogo.csv") if (rec / "status_pre_jogo.csv").exists() else None
    now = pd.Timestamp.now(tz="UTC")
    sel = fx[fx.start_utc > now]
    if z.window_min:
        sel = sel[sel.start_utc <= now + pd.Timedelta(minutes=z.window_min)]
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    ctx = dict(p=p, cur=cur, cols=cols, lg=lg, rk=rk, q=q, proj=proj, scen=scen, inj=inj, inj_meta=inj_meta, names=names, meta=meta,
               mode=z.mode, season=season, name_src=name_src, prev_status=prev_status, cur_status=cur_status, rec_dir=str(rec), ops_sha=z.ops_sha, run_url=z.run_url)
    done, fail = [], []
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    for G in sel.itertuples():
        if (proj.game_id == G.game_id).sum() == 0:
            fail.append(dict(game_id=G.game_id, error="sem projeções no registro")); continue
        try:
            doc = render_game(G, ctx)
        except Exception as e:   # falha nunca silenciosa: registrada no manifesto e no log
            fail.append(dict(game_id=G.game_id, error=repr(e))); print("::error::", G.game_id, repr(e)); continue
        name = f"BDH_{meta['target_date']}_{ABBR[int(G.away_team_id)]}-{ABBR[int(G.home_team_id)]}_{G.game_id.replace(':', '')}_{z.mode}_{stamp}.html"
        if (out / name).exists():
            raise SystemExit(f"{name} já existe — nada sobrescrito")
        (out / name).write_text(doc, encoding="utf-8")
        done.append(dict(game_id=G.game_id, matchup=f"{ABBR[int(G.away_team_id)]}@{ABBR[int(G.home_team_id)]}", start_utc=G.start_utc.isoformat(),
                         start_sp=G.start_utc.tz_convert(SP).strftime("%Y-%m-%d %H:%M"), t60_due_sp=(G.start_utc - pd.Timedelta(minutes=60)).tz_convert(SP).strftime("%H:%M"),
                         file=name, sha256=sha(out / name), players=int((proj.game_id == G.game_id).sum()), generated_at_utc=pd.Timestamp.now(tz="UTC").isoformat(),
                         minutes_before_tip=round((G.start_utc - pd.Timestamp.now(tz="UTC")).total_seconds() / 60, 1)))
    # arquivo único da execução (todos os jogos), útil no Drive, onde links relativos não funcionam
    if done:
        body = []
        for d in done:
            t_ = (out / d["file"]).read_text(encoding="utf-8")
            inner = t_.split("<main>", 1)[1].rsplit("</main>", 1)[0]
            body.append(f"<details class='card'><summary>{h(d['matchup'])} · {h(d['start_sp'][11:])} Brasília</summary>{inner}</details>")
        (out / f"BDH_{meta['target_date']}_{z.mode}_RODADA_{stamp}.html").write_text(
            f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>BDH {meta['target_date']} {z.mode}</title><style>{CSS}</style></head><body><main>"
            f"<h1>BDH — rodada {meta['target_date']} · {z.mode}</h1><p class='mut'>Gerado {now.tz_convert(SP):%d/%m %H:%M} Brasília · {len(done)} jogo(s). Abra cada partida abaixo.</p>"
            + "".join(body) + "</main></body></html>", encoding="utf-8")
    # índice da execução
    idx = [f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>BDH {meta['target_date']} {z.mode}</title><style>{CSS}</style></head><body><main>",
           f"<h1>BDH — rodada {meta['target_date']} · {z.mode}</h1><p class='mut'>Gerado {now.tz_convert(SP):%d/%m %H:%M} Brasília. Jogos no calendário: {len(fx)} · não iniciados: {int((fx.start_utc > now).sum())} · relatórios nesta execução: {len(done)} · falhas: {len(fail)}</p>",
           tbl(["Jogo", "Início (Brasília)", "T-60", "Jogadores", "Arquivo"], [[d["matchup"], d["start_sp"][11:], d["t60_due_sp"], d["players"], f"<a href='{h(d['file'])}'>{h(d['file'])}</a>"] for d in done])]
    if fail:
        idx.append("<p class='dn'>Falhas: " + h(json.dumps(fail)) + "</p>")
    idx.append("</main></body></html>")
    (out / f"BDH_{meta['target_date']}_{z.mode}_INDICE_{stamp}.html").write_text("".join(idx), encoding="utf-8")
    man = dict(mode=z.mode, target_date=meta["target_date"], generated_at_utc=now.isoformat(), engine_sha=meta.get("git_sha"), ops_sha=z.ops_sha,
               projection_run_id=meta.get("run_id"), rec_dir=str(rec), games_in_calendar=int(len(fx)), games_selected=int(len(sel)), reports=done, failures=fail,
               injury_report=inj_meta.get("report_time_et"), run_url=z.run_url)
    (out / f"BDH_{meta['target_date']}_{z.mode}_MANIFEST_{stamp}.json").write_text(json.dumps(man, indent=1, ensure_ascii=False))
    print(json.dumps(dict(mode=z.mode, reports=len(done), failures=fail), ensure_ascii=False))
    if fail or (len(sel) and not done):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
