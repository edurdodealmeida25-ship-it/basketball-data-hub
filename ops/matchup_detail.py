"""BDH — camada analítica do confronto (revisão de 30/11): coletivo antes do individual, números por trás de cada leitura,
classificação explicável (direção × sustentação × risco) e rastreabilidade.

Regras (iguais às de ops/matchup.py): só jogos anteriores à data da rodada; tudo descritivo; nada altera V3/V7.1,
o registro prospectivo ou o pré-registro; nenhuma linha/odd de casa entra aqui; dado ausente aparece como ausente.
"""
import hashlib
import html
import re
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import matchup as M

SP = ZoneInfo("America/Sao_Paulo")
ET = ZoneInfo("America/New_York")

TM = ["pts", "reb", "oreb", "dreb", "ast", "fga", "fg3m", "fg3a", "fta", "tov", "stl", "blk", "pf"]
TLBL = dict(pts="Pontos", reb="Rebotes", oreb="Rebotes ofensivos", dreb="Rebotes defensivos", ast="Assistências", fga="Arremessos tentados",
            fg3m="Cestas de 3", fg3a="Tentativas de 3", fta="Lances livres tentados", tov="Turnovers", stl="Roubos", blk="Tocos", pf="Faltas")
MIN_ABS = dict(pts=2.0, reb=1.0, ast=1.0, fg3m=0.5)
STATUS_PT = dict(out="Fora", doubtful="Em dúvida (doubtful)", questionable="Em dúvida (questionable)", probable="Provável", available="Disponível")
FUNC_ORDER = ["Criador primário", "Criador secundário", "Pontuador de alto volume", "Arremessador de perímetro", "Finalizador interior",
              "Reboteiro", "Protetor de aro", "Baixo volume ofensivo"]
CLASSES = ["Convergência forte", "Convergência moderada", "Sinal individual isolado", "Sinal defensivo isolado", "Sinais em conflito",
           "Cenário condicionado à disponibilidade", "Dados insuficientes", "Estabilidade"]


def e(x):
    return html.escape("" if x is None else str(x))


def n1(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "—"
    return "—" if not np.isfinite(x) else f"{x:.{d}f}".replace(".", ",")


def pc(x, d=0):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "—"
    return "—" if not np.isfinite(x) else f"{100 * x:.{d}f}%".replace(".", ",")


def sg(x, d=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "—"
    return "—" if not np.isfinite(x) else f"{x:+.{d}f}".replace(".", ",")


def _div(a, b):
    return a / b if b and np.isfinite(b) and b != 0 else np.nan


def table(head, rows, num_from=1, cls=""):
    """head: lista de títulos; rows: lista de listas (strings já escapadas/HTML). Colunas >= num_from alinhadas à direita."""
    th = "".join(f"<th{' class=n' if i >= num_from else ''}>{h}</th>" for i, h in enumerate(head))
    tr = "".join("<tr>" + "".join(f"<td{' class=n' if i >= num_from else ''}>{c}</td>" for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f"<div class='tw'><table class='{cls}'><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>"


# =================================================================== COLETIVO
def team_frame(mx):
    """Uma linha por equipe-jogo: o que produziu, o que cedeu (al_*), margem, prorrogação, descanso e as referências
    PRÉ-JOGO (por 100 posses, só jogos anteriores na temporada; com < 5 jogos, temporada anterior completa)."""
    g = mx.g.copy()
    extra = [c for c in ("stl", "blk", "pf", "ftm") if "al_" + c not in g.columns]
    o = g[["game_id", "team_id"] + extra].rename(columns={"team_id": "opp_team_id", **{c: "al_" + c for c in extra}})
    g = g.merge(o, on=["game_id", "opp_team_id"], how="left")
    g = g.sort_values(["team_id", "game_date", "game_id"]).reset_index(drop=True)
    g["margin"] = g.pts - g.al_pts
    g["ot"] = pd.to_numeric(g["min"], errors="coerce") > 48.5 if "min" in g.columns else False
    g["rest"] = g.groupby("team_id").game_date.diff().dt.days
    key = ["team_id", "season_label"]
    g["pre_n"] = g.groupby(key).cumcount()
    cols = TM + ["tposs"] + ["al_" + c for c in TM] + ["al_tposs", "pace"]
    cs = g.groupby(key)[cols].cumsum() - g[cols]
    full = g.groupby(key)[cols].sum()
    nfull = g.groupby(key).size()
    seasons = sorted(g.season_label.unique())
    prev = {s: seasons[i - 1] for i, s in enumerate(seasons) if i}
    fb = g[key].apply(lambda r: (r.team_id, prev.get(r.season_label)), axis=1)
    use_fb = g.pre_n < 5
    for c in TM:
        for side, den in (("", "tposs"), ("al_", "al_tposs")):
            cur = 100 * cs[side + c] / cs[den].replace(0, np.nan)
            alt = fb.map(lambda k: 100 * full.at[k, side + c] / full.at[k, den] if k in full.index else np.nan)
            g[f"pre100_{side}{c}"] = np.where(use_fb, alt, cur)
    alt_pace = fb.map(lambda k: full.at[k, "pace"] / nfull[k] if k in full.index else np.nan)
    g["pre_pace"] = np.where(use_fb, alt_pace, cs["pace"] / g.pre_n.replace(0, np.nan))
    # referências pré-jogo do ADVERSÁRIO daquele jogo
    pre_cols = [f"pre100_{c}" for c in TM] + [f"pre100_al_{c}" for c in TM] + ["pre_pace"]
    opp = g[["game_id", "team_id"] + pre_cols].rename(columns={"team_id": "opp_team_id", **{c: "opp_" + c for c in pre_cols}})
    g = g.merge(opp, on=["game_id", "opp_team_id"], how="left")
    return g.sort_values(["team_id", "game_date", "game_id"]).reset_index(drop=True)


def _win_stats(v):
    if v.empty:
        return None
    r = dict(n=len(v), pace=v.pace.mean(), ortg=100 * v.pts.sum() / v.tposs.sum(), drtg=100 * v.al_pts.sum() / v.al_tposs.sum())
    r["net"] = r["ortg"] - r["drtg"]
    for c in TM:
        r[c] = v[c].mean()
        r["al_" + c] = v["al_" + c].mean()
        r[c + "100"] = 100 * v[c].sum() / v.tposs.sum()
        r["al_" + c + "100"] = 100 * v["al_" + c].sum() / v.al_tposs.sum()
        ex = (v[f"opp_pre100_al_{c}"] * v.tposs / 100)
        ok = ex.notna()
        r["rel_" + c] = _div(v.loc[ok, c].sum(), ex[ok].sum())          # produziu ÷ o que os adversários cediam antes do jogo
        ex2 = (v[f"opp_pre100_{c}"] * v.al_tposs / 100)
        ok2 = ex2.notna()
        r["al_rel_" + c] = _div(v.loc[ok2, "al_" + c].sum(), ex2[ok2].sum())  # cedeu ÷ o que os adversários produziam antes do jogo
        r["rel_n"] = int(ok.sum())
    r["w"] = int(v.win.astype(bool).sum()) if "win" in v.columns else None
    return r


class Collective:
    """Temporada, L5, L10 e mando por equipe, com rankings da liga (1º = maior valor)."""

    def __init__(self, mx):
        self.mx = mx
        self.g = team_frame(mx)
        self.cur = self.g[self.g.season_label == mx.season]
        self.season = {tid: _win_stats(v) for tid, v in self.cur.groupby("team_id")}
        self.ranks = {}
        keys = [k for k in next(iter(self.season.values())).keys() if k not in ("n", "w", "rel_n")] if self.season else []
        df = pd.DataFrame(self.season).T
        for k in keys:
            self.ranks[k] = df[k].astype(float).rank(ascending=False, method="min")

    def rank(self, tid, k):
        r = self.ranks.get(k)
        return int(r[tid]) if r is not None and tid in r.index and np.isfinite(r[tid]) else None

    def window(self, tid, w=None, home=None):
        v = self.cur[self.cur.team_id == tid]
        if home is not None:
            v = v[v.home.astype(bool) == home]
        if w:
            v = v.tail(w)
        return _win_stats(v)

    def last_games(self, tid, k=10):
        return self.cur[self.cur.team_id == tid].tail(k)


def _cell(col, tid, side, c, home):
    """Texto de uma célula da tabela produção × concessão: temporada (rank), L5, L10, por 100 e mando."""
    k = ("al_" if side == "c" else "") + c
    S, L5, L10, H = col.season.get(tid), col.window(tid, 5), col.window(tid, 10), col.window(tid, home=home)
    if not S:
        return "—"
    rk, rk100 = col.rank(tid, k), col.rank(tid, k + "100")
    return (f"<b>{n1(S[k])}</b> <span class='mu'>({rk}º)</span><br><span class='mu'>L5 {n1(L5[k] if L5 else None)} · L10 {n1(L10[k] if L10 else None)}</span>"
            f"<br><span class='mu'>/100: {n1(S[k + '100'])} ({rk100}º) · {'casa' if home else 'fora'} {n1(H[k] if H else None)}</span>")


def env_reading(col, att, dfn, c, A, B):
    """Leitura do ambiente de uma métrica: produção de 'att' × concessão de 'dfn' (rankings por 100 posses, que descontam o ritmo)."""
    ra, rd = col.rank(att, c + "100"), col.rank(dfn, "al_" + c + "100")
    if ra is None or rd is None:
        return None, 0
    if ra <= 10 and rd <= 10:
        txt, s = f"{A} produz muito ({ra}º/100) e {B} cede muito ({rd}º)", 1
    elif ra >= 21 and rd >= 21:
        txt, s = f"{A} produz pouco ({ra}º/100) e {B} cede pouco ({rd}º)", -1
    elif ra <= 10 and rd >= 21:
        txt, s = f"{A} produz muito ({ra}º/100), mas {B} é restritivo ({rd}º)", 0
    elif ra >= 21 and rd <= 10:
        txt, s = f"{A} produz pouco ({ra}º/100), mas {B} é permissivo ({rd}º)", 0
    else:
        return None, 0
    # divergência por jogo × por posse
    rpg, rdpg = col.rank(att, c), col.rank(dfn, "al_" + c)
    if rpg and abs(rpg - ra) >= 8:
        txt += f"; por jogo {A} é {rpg}º (ritmo muda a leitura)"
    if rdpg and abs(rdpg - rd) >= 8:
        txt += f"; por jogo {B} é {rdpg}º em concessão"
    return txt, s


def recent_change(col, tid, c, ab, side):
    S, L5 = col.season.get(tid), col.window(tid, 5)
    k = ("al_" if side == "c" else "") + c
    if not S or not L5 or not S[k]:
        return None
    d = L5[k] / S[k] - 1
    if abs(d) >= 0.12 and L5["n"] >= 5:
        return f"{ab} {'cede' if side == 'c' else 'produz'} {TLBL[c].lower()} {sg(100 * d, 0)}% no L5 ({n1(L5[k])} × {n1(S[k])})"
    return None


def collective_section(col, home, away, A, H):
    """C. Produção × concessão coletiva + interpretação. Retorna (html, ambientes) — ambientes: {(time_atacante, métrica): sinal}."""
    rows = []
    for c in TM:
        rows.append([f"<b>{TLBL[c]}</b>", _cell(col, away, "p", c, False), _cell(col, home, "c", c, True),
                     _cell(col, home, "p", c, True), _cell(col, away, "c", c, False)])
    # pace e ratings
    for k, lab in (("pace", "Pace (posses/48)"), ("ortg", "Offensive Rating"), ("drtg", "Defensive Rating"), ("net", "Net Rating")):
        cells = []
        for tid, hm in ((away, False), (home, True)):
            S, L5, L10, Hh = col.season.get(tid), col.window(tid, 5), col.window(tid, 10), col.window(tid, home=hm)
            rk = col.rank(tid, k)
            if k == "drtg" and rk:
                rk = 31 - rk   # 1º = melhor defesa
            cells.append(f"<b>{n1(S[k])}</b> <span class='mu'>({rk}º)</span><br><span class='mu'>L5 {n1(L5[k])} · L10 {n1(L10[k])} · {'casa' if hm else 'fora'} {n1(Hh[k] if Hh else None)}</span>"
                         if S else "—")
        rows.append([f"<b>{lab}</b>", cells[0], "", cells[1], ""])
    tbl = table(["Métrica", f"{A} produz", f"{H} concede", f"{H} produz", f"{A} concede"], rows, num_from=99, cls="coll")
    env, fav, unf, mix, chg = {}, [], [], [], []
    for c in TM:
        for att, dfn, a, b in ((away, home, A, H), (home, away, H, A)):
            txt, s = env_reading(col, att, dfn, c, a, b)
            env[(att, c)] = s
            if txt:
                (fav if s > 0 else unf if s < 0 else mix).append(f"{TLBL[c]}: {txt}.")
        for tid, ab in ((away, A), (home, H)):
            for side in ("p", "c"):
                x = recent_change(col, tid, c, ab, side)
                if x:
                    chg.append(x)
    interp = ["<h4>Leitura do ambiente</h4><ul>"]
    interp += [f"<li>🟢 {e(x)}</li>" for x in fav] or []
    interp += [f"<li>🔴 {e(x)}</li>" for x in unf]
    interp += [f"<li>🟡 {e(x)}</li>" for x in mix]
    if not (fav or unf or mix):
        interp.append("<li>Nenhuma métrica com produção e concessão nos extremos da liga (top-10 ou bottom-10 por 100 posses) neste jogo.</li>")
    interp.append("</ul>")
    if chg:
        interp.append("<details><summary>Mudanças recentes (L5 × temporada, ≥ 12%)</summary><ul>" + "".join(f"<li>{e(x)}</li>" for x in chg[:16]) + "</ul>"
                      "<p class='mu'>Mudança recente não é mudança estrutural: confira a qualidade dos adversários abaixo.</p></details>")
    note = ("<p class='mu'>Cada célula: temporada por jogo (ranking da liga, 1º = maior valor) · L5 · L10 · por 100 posses (ranking) · mesmo mando de hoje. "
            "Na concessão, 1º = quem mais cede. Defensive Rating: 1º = melhor defesa. Posses estimadas por FGA − OREB + TOV + 0,44·FTA. "
            "Leitura do ambiente usa os rankings por 100 posses (desconta o ritmo): 🟢 produz muito × cede muito, 🔴 produz pouco × cede pouco, 🟡 forças opostas.</p>")
    return tbl + note + "".join(interp), env


def relative_section(col, home, away, A, H):
    """§3/§4: qualidade dos 10 últimos adversários (referências pré-jogo) e concessão absoluta × por 100 × relativa."""
    out = []
    for tid, ab in ((away, A), (home, H)):
        lg = col.last_games(tid, 10)
        rows = []
        for x in lg.itertuples():
            oab = col.mx.abbr.get(int(x.opp_team_id), "?")
            rows.append([f"{x.game_date:%d/%m}", f"{'vs' if bool(x.home) else '@'} {e(oab)}", n1(x.opp_pre100_pts), n1(x.opp_pre100_al_pts),
                         n1(x.opp_pre_pace), f"{int(x.pts)}–{int(x.al_pts)}" + (" (prorr.)" if bool(x.ot) else ""),
                         pc(_div(x.pts, x.opp_pre100_al_pts * x.tposs / 100)), pc(_div(x.al_pts, x.opp_pre100_pts * x.al_tposs / 100))])
        S10 = col.window(tid, 10)
        lg_ortg = np.mean([v["ortg"] for v in col.season.values()])
        avg_o, avg_d = lg.opp_pre100_pts.mean(), lg.opp_pre100_al_pts.mean()
        qual = (f"Adversários do L10 de {ab}: ataque médio {n1(avg_o)}/100 e defesa média {n1(avg_d)}/100 antes de cada jogo (liga {n1(lg_ortg)}). "
                + ("Calendário de ataques fortes. " if avg_o - lg_ortg >= 1.5 else "Calendário de ataques fracos. " if lg_ortg - avg_o >= 1.5 else "")
                + ("Defesas adversárias permissivas. " if avg_d - lg_ortg >= 1.5 else "Defesas adversárias fortes. " if lg_ortg - avg_d >= 1.5 else ""))
        if S10:
            qual += (f"No L10, {ab} marcou {pc(S10['rel_pts'])} do que esses adversários costumavam ceder e cedeu {pc(S10['al_rel_pts'])} do que eles costumavam produzir.")
        out.append(f"<details><summary>Adversários recentes de {e(ab)} (L10)</summary><p>{e(qual)}</p>"
                   + table(["Data", "Adv.", "Ataque adv. pré", "Defesa adv. pré", "Pace adv. pré", "Placar", f"{e(ab)} marcou vs ref.", f"{e(ab)} cedeu vs ref."], rows)
                   + "<p class='mu'>Referências do adversário calculadas só com os jogos dele ANTES daquela partida (pontos/100 posses). "
                     "‘Marcou vs ref.’ = pontos marcados ÷ (o que o adversário cedia por 100 × posses do jogo). Desfalques do adversário em cada jogo não estão na base.</p></details>")
    # concessão absoluta × por 100 × relativa (temporada)
    rows = []
    for c in ("pts", "reb", "ast", "fg3m", "fg3a", "fta", "tov"):
        r = [TLBL[c]]
        for tid in (away, home):
            S = col.season.get(tid)
            r += [f"{n1(S['al_' + c])} <span class='mu'>({col.rank(tid, 'al_' + c)}º)</span>", f"{n1(S['al_' + c + '100'])} <span class='mu'>({col.rank(tid, 'al_' + c + '100')}º)</span>",
                  f"{pc(S['al_rel_' + c])} <span class='mu'>({col.rank(tid, 'al_rel_' + c)}º)</span>"]
        rows.append(r)
    out.append("<details><summary>Concessão: absoluta × por 100 posses × relativa ao adversário (temporada)</summary>"
               + table(["Métrica", f"{A} por jogo", f"{A} /100", f"{A} relativa", f"{H} por jogo", f"{H} /100", f"{H} relativa"], rows)
               + "<p class='mu'>Relativa (experimental, descritiva) = Σ produção dos adversários ÷ Σ (média por 100 posses de cada adversário ANTES do jogo × posses do jogo). "
                 "Acima de 100% = adversários produziram mais que a própria referência. Ranking: 1º = cede mais. Não validada prospectivamente; não entra no motor.</p></details>")
    return "".join(out)


def general_info(col, home, away, A, H, date):
    rows = []
    for tid, ab, hm in ((away, A, False), (home, H, True)):
        S, Hh = col.season.get(tid), col.window(tid, home=hm)
        lg = col.last_games(tid, 1)
        rest = (pd.Timestamp(date) - lg.game_date.iloc[-1]).days - 1 if len(lg) else None
        rest_txt = "—" if rest is None else ("back-to-back (jogou ontem)" if rest == 0 else f"{rest} dia(s) de descanso")
        rec = f"{S['w']}–{S['n'] - S['w']}" if S and S.get("w") is not None else "—"
        hrec = f"{Hh['w']}–{Hh['n'] - Hh['w']}" if Hh and Hh.get("w") is not None else "—"
        rows.append([f"{badge_txt(ab)} {'mandante' if hm else 'visitante'}", rec, f"{hrec} {'em casa' if hm else 'fora'}", n1(S["pace"]) if S else "—",
                     n1(S["ortg"]) if S else "—", n1(S["drtg"]) if S else "—", sg(S["net"]) if S else "—", rest_txt])
    return table(["Time", "Campanha", "No mando", "Pace", "ORtg", "DRtg", "Net", "Descanso"], rows)


def badge_txt(ab):
    return f"<b>{e(ab)}</b>"


def blowout_freq(col, tid, thr=15):
    v = col.cur[col.cur.team_id == tid]
    return int((v.margin.abs() >= thr).sum()), len(v)


# =================================================================== FUNÇÕES (proxy, multi-rótulo)
def function_labels(q, season):
    """Funções estatísticas (proxy, um jogador pode ter várias). Não são posições oficiais."""
    s = q[q.season_label == season].groupby("player_id").agg(n=("game_id", "count"), mins=("mins", "sum"), pts=("pts", "sum"), reb=("reb", "sum"),
                                                              ast=("ast", "sum"), fg3a=("fg3a", "sum"), fga=("fga", "sum"), blk=("blk", "sum"))
    per = s[["pts", "reb", "ast", "fg3a", "fga", "blk"]].div(s.mins.replace(0, np.nan), axis=0) * 36
    two_share = 1 - s.fg3a / s.fga.replace(0, np.nan)
    ok = (s.n >= 5) & (s.mins / s.n >= 10)
    lab = {}
    for pid in s.index[ok]:
        p, L = per.loc[pid], []
        if p.ast >= 7:
            L.append("Criador primário")
        elif p.ast >= 4.5:
            L.append("Criador secundário")
        if p.fga >= 15 or p.pts >= 20:
            L.append("Pontuador de alto volume")
        if p.fg3a >= 6 and (1 - two_share[pid]) >= 0.45:
            L.append("Arremessador de perímetro")
        if two_share[pid] >= 0.75 and p.fga >= 8:
            L.append("Finalizador interior")
        if p.reb >= 10:
            L.append("Reboteiro")
        if p.blk >= 1.6:
            L.append("Protetor de aro")
        if p.fga < 9:
            L.append("Baixo volume ofensivo")
        lab[int(pid)] = L
    return lab


def function_concession(q, season, labels):
    frames = []
    for f in FUNC_ORDER:
        members = pd.Series(f, index=[p for p, L in labels.items() if f in L])
        if len(members) < 5:
            continue
        c = M.concession(q, season, members)
        if len(c):
            frames.append(c)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


# =================================================================== INDIVIDUAL
def team_totals(mx):
    return mx.g[["game_id", "team_id", "fga", "fg3a", "reb", "fgm", "tposs"]].rename(columns={c: "t_" + c for c in ("fga", "fg3a", "reb", "fgm", "tposs")})


def pstats(v):
    """Indicadores de volume e eficiência de um conjunto de jogos (somas, não média de percentuais)."""
    if v is None or v.empty:
        return None
    s = v.sum(numeric_only=True)
    n, mins = len(v), s.mins
    two_a, two_m = s.fga - s.fg3a, s.fgm - s.fg3m
    r = dict(n=n, mins=mins / n, pts=s.pts / n, reb=s.reb / n, ast=s.ast / n, fg3m=s.fg3m / n, stl=s.stl / n, blk=s.blk / n, tov=s.tov / n,
             pra=(s.pts + s.reb + s.ast) / n, fga=s.fga / n, pa2=two_a / n, fg3a=s.fg3a / n, fta=s.fta / n, oreb=s.oreb / n, dreb=s.dreb / n,
             usg=v.usg_pct.mean() if "usg_pct" in v else np.nan, fgp=_div(s.fgm, s.fga), p2=_div(two_m, two_a), p3=_div(s.fg3m, s.fg3a),
             ftp=_div(s.ftm, s.fta), ts=_div(s.pts, 2 * (s.fga + 0.44 * s.fta)), reb_pct=v.reb_pct.mean() if "reb_pct" in v else np.nan,
             ast_pct=v.ast_pct.mean() if "ast_pct" in v else np.nan, reb36=36 * _div(s.reb, mins), ast36=36 * _div(s.ast, mins),
             fg3a36=36 * _div(s.fg3a, mins), fga36=36 * _div(s.fga, mins), tsa=(s.fga + 0.44 * s.fta) / n)
    if "t_fga" in v:
        r["fga_share"] = _div(s.fga, s.t_fga)
        r["fg3a_share"] = _div(s.fg3a, s.t_fg3a)
        r["reb_share"] = _div(s.reb, s.t_reb)
        r["mates_fg"] = _div(s.t_fgm - s.fgm, s.t_fga - s.fga)
    return r


NUM_ROWS = dict(
    pts=[("Minutos", "mins", 1), ("Pontos", "pts", 1), ("FGA", "fga", 1), ("2PA", "pa2", 1), ("3PA", "fg3a", 1), ("FTA", "fta", 1),
         ("USG% (média)", "usg", "%"), ("FG%", "fgp", "%"), ("2P%", "p2", "%"), ("3P%", "p3", "%"), ("FT%", "ftp", "%"), ("TS%", "ts", "%"),
         ("% dos FGA do time", "fga_share", "%")],
    reb=[("Minutos", "mins", 1), ("Rebotes", "reb", 1), ("Ofensivos", "oreb", 1), ("Defensivos", "dreb", 1), ("Rebotes por 36 min", "reb36", 1),
         ("% dos rebotes do time", "reb_share", "%"), ("REB% em quadra (média)", "reb_pct", "%")],
    ast=[("Minutos", "mins", 1), ("Assistências", "ast", 1), ("Assist. por 36 min", "ast36", 1), ("AST% em quadra (média)", "ast_pct", "%"),
         ("USG% (média)", "usg", "%"), ("Turnovers", "tov", 1), ("FG% dos companheiros", "mates_fg", "%")],
    fg3m=[("Minutos", "mins", 1), ("Cestas de 3", "fg3m", 1), ("3PA", "fg3a", 1), ("3P%", "p3", "%"), ("3PA por 36 min", "fg3a36", 1),
          ("% das 3PA do time", "fg3a_share", "%")],
)
UNAVAILABLE = dict(pts="", reb="Oportunidades de rebote (tracking) não estão na base.", ast="Assistências potenciais (tracking) não estão na base.", fg3m="")


def player_windows(cur):
    """Temporada, L5, L10 e os 10 jogos anteriores ao L5 (6º ao 15º mais recentes)."""
    return [("Temporada", pstats(cur)), ("L5", pstats(cur.tail(5))), ("L10", pstats(cur.tail(10))),
            ("10 antes do L5", pstats(cur.iloc[max(0, len(cur) - 15):max(0, len(cur) - 5)]))]


def numbers_table(W, m):
    head = ["Indicador"] + [f"{lab} <span class='mu'>({s['n'] if s else 0} j)</span>" for lab, s in W]
    rows = []
    for lab, k, fmt in NUM_ROWS[m]:
        rows.append([lab] + [("—" if not s else pc(s.get(k), 1) if fmt == "%" else n1(s.get(k), fmt)) for _, s in W])
    return table(head, rows)


def origin(fs, f5, m):
    """§7: origem da mudança L5 × temporada — minutos, volume, eficiência, combinada ou não explicada (decomposição log-média)."""
    d = M.decompose(fs, f5, m)
    if d is None:
        return dict(kind="sem dados", txt="Sem jogos suficientes.", delta=None, rel=None, parts=None)
    rel = _div(d["delta"], d["base"])
    if not np.isfinite(rel) or abs(rel) < 0.10 or abs(d["delta"]) < MIN_ABS.get(m, 1) / 2:
        return dict(kind="estável", txt=f"L5 {n1(d['recent'])} × temporada {n1(d['base'])} ({sg(100 * rel, 0) if np.isfinite(rel) else '—'}%): sem mudança relevante.",
                    delta=d["delta"], rel=rel, parts=d["parts"])
    if not d["parts"]:
        return dict(kind="não explicada", txt="Variação sem decomposição possível (valor zero em uma das janelas).", delta=d["delta"], rel=rel, parts=None)
    names = ["minutos", "volume por minuto" if m in ("pts", "fg3m") else "taxa por minuto", "eficiência"]
    parts = np.array(d["parts"][:3] if m in ("pts", "fg3m") else d["parts"][:2])
    same = parts * np.sign(d["delta"]) > 0
    share = np.abs(parts) / np.abs(parts).sum()
    k = int(np.argmax(share))
    if share[k] >= 0.6:
        kind = ["minutos", "volume", "eficiência"][k]
    elif (share[same] >= 0.3).sum() >= 2:
        kind = "combinada (" + " + ".join(nm for nm, s, ok in zip(names, share, same) if ok and s >= 0.3) + ")"
    else:
        kind = "não explicada"
    txt = (f"L5 {n1(d['recent'])} × temporada {n1(d['base'])} ({sg(d['delta'])}, {sg(100 * rel, 0)}%): "
           + ", ".join(f"{nm} {sg(p)}" for nm, p in zip(names, parts)))
    return dict(kind=kind, txt=txt, delta=d["delta"], rel=rel, parts=list(parts))


def efficiency_flag(W, m):
    S, L5 = W[0][1], W[1][1]
    if not S or not L5:
        return None
    if m == "pts" and np.isfinite(L5["ts"]) and np.isfinite(S["ts"]) and L5["ts"] - S["ts"] >= 0.05:
        return f"TS% no L5 {pc(L5['ts'], 1)} × {pc(S['ts'], 1)} na temporada: aproveitamento bem acima da própria referência; pode não se sustentar (não é previsão de queda)."
    if m == "fg3m" and np.isfinite(L5["p3"]) and np.isfinite(S["p3"]) and L5["p3"] - S["p3"] >= 0.10 and L5["fg3a"] * 5 >= 10:
        return f"3P% no L5 {pc(L5['p3'], 1)} × {pc(S['p3'], 1)} na temporada: aproveitamento bem acima da própria referência; pode não se sustentar."
    return None


def l10_table(mx, col, pid, tid, terc_today=None):
    """§8: os 10 últimos jogos DO TIME, com o jogador ou não (zero com minutos ≠ não entrou ≠ sem dado)."""
    tg = col.last_games(tid, 10)
    pg = mx.q[(mx.q.player_id == pid)].set_index("game_id")
    raw = mx.p_all[(mx.p_all.player_id == pid)].set_index("game_id") if hasattr(mx, "p_all") else None
    tm = mx.terc.set_index(["game_id", "opp_team_id"]) if len(mx.terc) else None
    rows, seq = [], []
    for x in tg.iloc[::-1].itertuples():
        oab = mx.abbr.get(int(x.opp_team_id), "?")
        ctx = []
        if abs(x.margin) >= 20:
            ctx.append(f"placar elástico ({sg(x.margin, 0)})")
        if bool(x.ot):
            ctx.append("prorrogação")
        if x.rest == 1:
            ctx.append("back-to-back")
        if tm is not None and (x.game_id, x.opp_team_id) in tm.index:
            t = tm.loc[(x.game_id, x.opp_team_id)]
            ctx.append(f"def. pré-jogo pts {t.t_pts}, reb {t.t_reb}")
        head = [f"{x.game_date:%d/%m}", f"{'vs' if bool(x.home) else '@'} {e(oab)}"]
        if x.game_id in pg.index:
            r = pg.loc[x.game_id]
            if isinstance(r, pd.DataFrame):
                r = r.iloc[0]
            if r.pf >= 5:
                ctx.append(f"{int(r.pf)} faltas")
            seq.append(dict(game_id=x.game_id, played=True, pts=int(r.pts), reb=int(r.reb), ast=int(r.ast), fg3m=int(r.fg3m), mins=float(r.mins)))
            rows.append(head + [n1(r.mins), f"{int(r.pts)} / {int(r.reb)} / {int(r.ast)} / {int(r.fg3m)}",
                                f"{int(r.fga)} FGA · {int(r.fg3a)} 3PA · {int(r.fta)} FTA", pc(_div(r.pts, 2 * (r.fga + 0.44 * r.fta)), 0), e("; ".join(ctx)) or "—"])
        else:
            played0 = raw is not None and x.game_id in raw.index
            why = "no registro com 0 min (não entrou)" if played0 else "sem registro na base (não jogou/não relacionado; motivo não informado)"
            seq.append(dict(game_id=x.game_id, played=False))
            rows.append(head + ["0" if played0 else "—", f"<span class='mu'>{why}</span>", "", "", e("; ".join(ctx)) or "—"])
    return table(["Data", "Adv.", "Min", "PTS / REB / AST / 3PM", "Volume", "TS%", "Contexto"], rows, num_from=2), seq


def similar_table(mx, sim, m, oab):
    if not sim or sim["n"] == 0:
        return f"<p class='mu'>{e(M.MLBL[m])}: nenhum adversário passado com perfil pré-jogo próximo o bastante (distância ≤ 1,0 desvio) — sem comparação.</p>"
    rows = []
    for x in sim["rows"].itertuples():
        ex = getattr(x, "exp_pre_" + m)
        val = getattr(x, m)
        rows.append([f"{e(mx.abbr.get(int(x.opp_team_id), '?'))}", f"{x.game_date:%d/%m/%y}", f"{max(0.0, 1 - x.dist) * 100:.0f}%".replace(".", ","), n1(x.mins),
                     str(int(val)), n1(ex), sg(val - ex)])
    crit = ", ".join(M.FEAT_LBL[f] for f in M.FEATS[m])
    return (f"<p><b>{e(M.MLBL[m].capitalize())}</b> — adversários parecidos com {e(oab)} em: {e(crit)} (perfil de cada um ANTES daquele jogo).</p>"
            + table(["Adv.", "Data", "Similaridade", "Min", "Produção", "Ref. pré-jogo", "Diferença"], rows, num_from=2)
            + f"<p class='mu'>n = {sim['n']} · média {n1(sim['mean'])} · mediana {n1(sim['med'])} · desvio {n1(sim['sd'])} · relativo Σprodução ÷ Σreferência = {pc(sim['ratio'])}. "
              "Referência = taxa por minuto do próprio jogador até a véspera × minutos jogados. Similaridade = 1 − distância média padronizada. "
              "Seleção feita só pelo perfil defensivo pré-jogo, nunca pelo resultado. Validação: a razão contra defesas parecidas não previu o jogo seguinte (correlação ≈ 0).</p>")


def h2h_table(mx, pid, oid, season, cur_team):
    v = mx.q[(mx.q.player_id == pid) & (mx.q.opp_team_id == oid)].sort_values("game_date", ascending=False)
    if v.empty:
        return "<p class='mu'>Sem jogos contra este adversário na base (temporadas disponíveis: " + e(", ".join(sorted(mx.q.season_label.unique()))) + ").</p>", v
    cur_mpg = mx.q[(mx.q.player_id == pid) & (mx.q.season_label == season)].mins.mean()
    rows = []
    for x in v.itertuples():
        flag = []
        if x.season_label != season:
            flag.append("temporada anterior")
        if int(x.team_id) != cur_team:
            flag.append(f"jogava no {mx.abbr.get(int(x.team_id), '?')}")
        if np.isfinite(cur_mpg) and cur_mpg > 0 and abs(x.mins - cur_mpg) / cur_mpg >= 0.25:
            flag.append("minutos bem diferentes dos atuais")
        rows.append([f"{x.game_date:%d/%m/%y}", e(x.season_label), "casa" if bool(x.home) else "fora", n1(x.mins), f"{int(x.pts)} / {int(x.reb)} / {int(x.ast)} / {int(x.fg3m)}",
                     f"{int(x.fga)} FGA · {int(x.fg3a)} 3PA", pc(_div(x.pts, 2 * (x.fga + 0.44 * x.fta)), 0), e("; ".join(flag)) or "comparável"])
    return (table(["Data", "Temp.", "Mando", "Min", "PTS / REB / AST / 3PM", "Volume", "TS%", "Comparabilidade"], rows, num_from=3)
            + "<p class='mu'>Composição do adversário naqueles jogos não está na base. Confronto direto é retrato, não ajuste: não entra na projeção.</p>"), v


def freq(values, line, side):
    """(acertos, n) — 'Over' conta valores > linha; 'Under', valores < linha."""
    vals = [v for v in values if v is not None and np.isfinite(v)]
    k = sum(1 for v in vals if (v > line if side == "Over" else v < line))
    return k, len(vals)


def freq_block(mx, pid, m, line, side, seq, h2h, sim, v3_min, season):
    cur = mx.q[(mx.q.player_id == pid) & (mx.q.season_label == season)].sort_values("game_date")
    played = [s for s in seq if s["played"]]
    comp = cur[(cur.mins - v3_min).abs() <= 4] if np.isfinite(v3_min) else cur.iloc[0:0]
    items = [("Temporada", cur[m].tolist()), ("L5 (jogos com minutos)", cur[m].tail(5).tolist()),
             ("L10 do time (sequência mostrada)", [s[m] for s in played]),
             ("Contra o mesmo adversário", h2h[m].tolist() if len(h2h) else []),
             ("Contra adversários semelhantes", sim["rows"][m].tolist() if sim and sim.get("n") else []),
             (f"Com minutos comparáveis (±4 de {n1(v3_min)})", comp[m].tolist())]
    cells = []
    for lab, vals in items:
        k, n = freq(vals, line, side)
        cells.append([lab, f"{k}/{n}" if n else "sem jogos", pc(k / n) if n else "—"])
    return (f"<p><b>Frequência observada · {side} {n1(line)} {e(M.MLBL[m])}</b></p>" + table(["Recorte", "Acertos/jogos", "%"], cells)
            + "<p class='mu'>Frequência histórica não é probabilidade futura. Jogos sem minutos ficam fora do denominador e aparecem na tabela do L10.</p>")


def model_divergence(pr, m, W):
    """§15: V3 × média V7.1 × mediana V7.1, e de onde vem a diferença. Retorna (html, material?)."""
    v3, mean, med = float(getattr(pr, "v3_" + m)), float(getattr(pr, "dec_mean_" + m)), float(getattr(pr, "dec_med_" + m))
    p10, p90 = float(getattr(pr, "p10_" + m)), float(getattr(pr, "p90_" + m))
    S, L5, L10 = (W[0][1] or {}).get(m), (W[1][1] or {}).get(m), (W[2][1] or {}).get(m)
    why = []
    if S and L5 and np.isfinite(S) and np.isfinite(L5):
        pos = _div(v3 - S, L5 - S) if abs(L5 - S) > 1e-9 else np.nan
        if np.isfinite(pos):
            why.append(f"O V3 (média exponencial da temporada, meia-vida de {10 if m != 'fg3m' else 15} jogos) ficou a {pc(min(max(pos, 0), 1.5))} do caminho entre a temporada e o L5")
    if np.isfinite(mean) and np.isfinite(v3) and abs(mean - v3) >= max(0.08 * max(v3, 1), 0.5):
        why.append(f"A média do V7.1 ({n1(mean)}) {'sobe' if mean > v3 else 'desce'} em relação ao V3 porque recalcula minutos × volume × eficiência com encolhimento à média")
    if np.isfinite(mean) and np.isfinite(med) and abs(mean - med) >= 0.5:
        why.append(f"A mediana ({n1(med, 0)}) fica {'abaixo' if med < mean else 'acima'} da média ({n1(mean)}) porque a distribuição é assimétrica: mediana e média são alvos diferentes")
    material = (S and np.isfinite(S) and abs(v3 - S) / max(S, 1) >= 0.12) or (L5 and np.isfinite(L5) and abs(L5 - v3) / max(v3, 1) >= 0.20) or abs(mean - v3) >= max(0.1 * max(v3, 1), 1)
    html_ = table(["V3", "Média V7.1", "Mediana V7.1", "Intervalo 10–90%", "Temporada", "L5", "L10"],
                  [[n1(v3), n1(mean), n1(med, 0), f"{n1(p10, 0)}–{n1(p90, 0)}", n1(S), n1(L5), n1(L10)]], num_from=0)
    return html_ + ("<ul>" + "".join(f"<li>{e(x)}.</li>" for x in why) + "</ul>" if why else ""), bool(material)


def b2b_profile(mx, col, pid, tid):
    """§22: o jogador na 2ª noite de back-to-back × demais jogos (esta temporada e a anterior)."""
    rest = col.g[["game_id", "team_id", "rest"]]
    v = mx.q[mx.q.player_id == pid].merge(rest, on=["game_id", "team_id"], how="left")
    b, o = v[v.rest == 1], v[v.rest != 1]
    if len(b) < 4:
        return None, len(b)
    sb, so = pstats(b), pstats(o)
    return dict(n=len(b), mins=(sb["mins"], so["mins"]), pts=(sb["pts"], so["pts"]), fga=(sb["fga"], so["fga"]), ts=(sb["ts"], so["ts"])), len(b)


# =================================================================== CLASSIFICAÇÃO
def classify(m, form, oc, oc_kind, model_rel, env_s, own_status, cond_min, n_season, n5, risks):
    """§13/§14: direção × sustentação × classe, com o porquê de cada decisão.
    form: origin(); oc: (razão, rank, n, rótulo) do adversário; oc_kind: 'posição' | 'função' | None;
    model_rel: média V7.1 ÷ temporada − 1; env_s: ambiente coletivo (+1/−1/0); cond_min: Δ minutos no cenário de um companheiro em dúvida."""
    why = []
    # sinal individual
    ind, ind_strong = 0, False
    rel = form.get("rel")
    if rel is not None and np.isfinite(rel) and form["kind"] not in ("estável", "sem dados"):
        big = abs(rel) >= 0.15 and abs(form["delta"]) >= MIN_ABS[m]
        mid = abs(rel) >= 0.10 and abs(form["delta"]) >= 0.75 * MIN_ABS[m]
        if big or mid:
            ind = int(np.sign(rel))
            ind_strong = big and not form["kind"].startswith("eficiência")
        why.append(f"individual: {sg(100 * rel, 0)}% no L5, origem {form['kind']}" + ("" if big else " (abaixo do corte forte de 15%)" if mid else ""))
    else:
        why.append("individual: sem mudança relevante no L5")
    eff_only = form.get("kind") == "eficiência"
    # sinal defensivo
    dfn, dfn_strong = 0, False
    if oc:
        ratio, rk, npg, lab = oc
        if rk <= 8 and ratio >= 1.06:
            dfn, dfn_strong = 1, True
        elif rk >= 23 and ratio <= 0.94:
            dfn, dfn_strong = -1, True
        elif rk <= 12 and ratio >= 1.04:
            dfn = 1
        elif rk >= 19 and ratio <= 0.96:
            dfn = -1
        if oc_kind == "função":
            dfn_strong = False
        why.append(f"defesa: {round(100 * ratio)}% ({rk}º {lab}, {npg} atuações)" + ("" if dfn else " — fora das faixas (top-12 com ≥104% ou bottom-12 com ≤96%)"))
    else:
        why.append("defesa: sem amostra suficiente contra a posição/função")
    mod = int(np.sign(model_rel)) if model_rel is not None and np.isfinite(model_rel) and abs(model_rel) >= 0.05 else 0
    why.append(f"modelo: média V7.1 {sg(100 * model_rel, 0) if model_rel is not None and np.isfinite(model_rel) else '—'}% vs temporada")
    if env_s:
        why.append("ambiente coletivo " + ("favorável" if env_s > 0 else "desfavorável"))
    sig = [s for s in (ind, dfn, mod, env_s) if s]
    # conflito = o próprio jogador aponta para um lado e o adversário (defesa ou ambiente coletivo) para o outro
    if ind and ((dfn and ind != dfn) or (env_s and ind != env_s)):
        direction = "conflito"
    elif sig:
        tot = sum(sig)
        direction = "alta" if tot > 0 else "baixa" if tot < 0 else "conflito"
    else:
        direction = "estabilidade"
    d = 1 if direction == "alta" else -1 if direction == "baixa" else 0
    agree = sum(1 for s in (ind, dfn, mod, env_s) if s == d and d)
    against = sum(1 for s in (ind, dfn, mod, env_s) if s == -d and d)
    insufficient = n_season < 8 or n5 < 5
    if insufficient:
        strength = "insuficiente"
    elif d and ind == d and ind_strong and dfn == d and dfn_strong and mod == d and not against:
        strength = "forte"
    elif d and ind == d and not eff_only and (dfn == d or env_s == d) and not against:
        strength = "moderada"     # exige sinal individual de minutos/volume + adversário na mesma direção
    elif d and agree >= 1:
        strength = "fraca"
    else:
        strength = "fraca" if direction == "conflito" else "—"
    if own_status in ("doubtful", "questionable") or (cond_min is not None and abs(cond_min) >= 3):
        klass = "Cenário condicionado à disponibilidade"
    elif insufficient:
        klass = "Dados insuficientes"
    elif direction == "conflito":
        klass = "Sinais em conflito"
    elif strength == "forte":
        klass = "Convergência forte"
    elif strength == "moderada":
        klass = "Convergência moderada"
    elif ind and ind == d:
        klass = "Sinal individual isolado"
    elif (dfn and dfn == d) or (env_s and env_s == d):
        klass = "Sinal defensivo isolado"
    else:
        klass = "Estabilidade"
    return dict(direction=direction, strength=strength, klass=klass, why=why, ind=ind, dfn=dfn, mod=mod, env=env_s, risks=risks)


# =================================================================== DISPONIBILIDADE
def report_time(src):
    m = re.search(r"Injury-Report_(\d{4}-\d{2}-\d{2})_(\d{1,2})_(\d{2})(AM|PM)", str(src or ""))
    if not m:
        return None
    h = int(m.group(2)) % 12 + (12 if m.group(4) == "PM" else 0)
    return pd.Timestamp(f"{m.group(1)} {h:02d}:{m.group(3)}").tz_localize(ET)


def availability_section(mx, status, tid, ab, game_label, roles, funcs, proj_pids):
    """§21: todos os jogadores do boletim para este time + o que significa não estar listado."""
    cur = mx.q[(mx.q.season_label == mx.season)]
    mpg = cur.groupby("player_id").mins.mean()
    l5 = cur.sort_values("game_date").groupby("player_id").tail(5).groupby("player_id").mins.mean()
    if status is None or status.empty:
        return f"<p><b>{e(ab)}</b>: boletim oficial indisponível nesta execução — disponibilidade NÃO verificada.</p>", []
    s = status[status.team_id == tid].copy()
    in_report = (status.matchup.astype(str) == game_label).any() if "matchup" in status else len(s) > 0
    if s.empty:
        txt = ("nenhum jogador listado no boletim para este time" if in_report else
               "este jogo não aparece no boletim coletado (time pode não ter enviado ainda ou não ter desfalques)")
        return f"<p><b>{e(ab)}</b>: {txt}. Não estar listado não confirma participação nem elenco completo.</p>", []
    s["player_id"] = pd.to_numeric(s.player_id, errors="coerce")
    s["mpg"] = s.player_id.map(mpg)
    s = s.sort_values("mpg", ascending=False, na_position="last")
    rows, rel = [], []
    for x in s.itertuples():
        pid = int(x.player_id) if pd.notna(x.player_id) else None
        nm = (mx.names.get(pid) if pid else None) or str(x.player)
        st = str(x.status).lower()
        f = ", ".join(funcs.get(pid, [])) if pid else ""
        pub = report_time(x.source)
        rows.append([e(nm), STATUS_PT.get(st, e(x.status)), n1(x.mpg) if pd.notna(x.mpg) else "sem jogos na temporada",
                     n1(l5.get(pid)) if pid in l5.index else "—", e(f or roles.get(pid, "—") if pid else "—"),
                     f"{pub.tz_convert(SP):%Hh%M}" if pub is not None else "—"])
        if pid and pd.notna(x.mpg) and x.mpg >= 15:
            rel.append((pid, st, float(x.mpg)))
    return (f"<p><b>{e(ab)}</b></p>" + table(["Jogador", "Status", "Min/jogo temp.", "Min L5", "Função (proxy)", "Boletim (Brasília)"], rows, num_from=2)), rel


def absence_impact(mx, tid, pid_out, today_pids, ab, max_mates=5):
    """§11: companheiros com × sem o jogador ausente nesta temporada (descritivo; outras ausências simultâneas não controladas)."""
    cur = mx.q[(mx.q.season_label == mx.season) & (mx.q.team_id == tid)]
    tg = mx.g[(mx.g.season_label == mx.season) & (mx.g.team_id == tid)].game_id
    played = set(cur[cur.player_id == pid_out].game_id)
    if not played:
        return None
    without = set(tg) - played
    nm = mx.names.get(pid_out, f"ID {pid_out}")
    me = pstats(cur[cur.player_id == pid_out])
    prof = (f"{e(nm)}: {n1(me['mins'])} min, {n1(me['fga'])} FGA, USG {pc(me['usg'])}, AST% {pc(me['ast_pct'])}, REB% {pc(me['reb_pct'])}, "
            f"{n1(me['pts'])} pts / {n1(me['reb'])} reb / {n1(me['ast'])} ast por jogo ({me['n']} jogos).")
    if len(without) < 2:
        return f"<p>{prof} Só {len(without)} jogo(s) do {e(ab)} sem ele nesta temporada — amostra insuficiente para com × sem.</p>"
    # outras ausências relevantes nos jogos sem ele (não controladas)
    regulars = cur.groupby("player_id").mins.mean()
    regulars = [p for p in regulars[regulars >= 25].index if p != pid_out]
    other = sum(1 for gid in without if any(gid not in set(cur[cur.player_id == p].game_id) for p in regulars))
    rows = []
    mates = []
    for p in today_pids:
        if p == pid_out:
            continue
        v = cur[cur.player_id == p]
        w, wo = v[v.game_id.isin(played)], v[v.game_id.isin(without)]
        if len(wo) < 2 or len(w) < 3:
            continue
        a, b = pstats(w), pstats(wo)
        mates.append((b["mins"] - a["mins"], p, a, b, len(w), len(wo)))
    mates.sort(key=lambda x: -abs(x[0]))
    for dm, p, a, b, nw, nwo in mates[:max_mates]:
        rows.append([e(mx.names.get(p, p)), f"{n1(a['mins'])} → {n1(b['mins'])}", f"{n1(a['fga'])} → {n1(b['fga'])}", f"{pc(a['usg'])} → {pc(b['usg'])}",
                     f"{n1(a['pts'])} → {n1(b['pts'])}", f"{n1(a['reb'])} → {n1(b['reb'])}", f"{n1(a['ast'])} → {n1(b['ast'])}", f"{nw} × {nwo}"])
    body = table(["Companheiro", "Min", "FGA", "USG", "PTS", "REB", "AST", "Jogos com × sem"], rows, num_from=1) if rows else "<p class='mu'>Nenhum companheiro com amostra suficiente.</p>"
    return (f"<p>{prof} {len(without)} jogo(s) do {e(ab)} sem ele nesta temporada"
            + (f"; em {other} deles outro jogador de ≥ 25 min também faltou (efeito misturado)" if other else "") + ".</p>" + body
            + "<p class='mu'>Com → sem. Descritivo: não atribui toda a diferença ao desfalque, não controla adversários nem outras mudanças e não altera projeções.</p>")


def scenario_lines(scen, pid_doubt, names):
    if scen is None or not len(scen):
        return None
    g = scen[scen.jogador_em_duvida == pid_doubt]
    if g.empty:
        return None
    j, f = g[g.hipotese == "joga"].set_index("player_id"), g[g.hipotese == "fora"].set_index("player_id")
    idx = j.index.intersection(f.index)
    dm = (f.loc[idx, "cond_min"] - j.loc[idx, "cond_min"]).sort_values(ascending=False)
    dm = dm[dm.abs() >= 1.0].head(4)
    if dm.empty:
        return None
    return "Cenário condicional do motor (registrado antes do jogo), se ele ficar fora: " + ", ".join(f"{names.get(int(i), i)} {sg(v)} min" for i, v in dm.items())


def file_hash(path):
    try:
        return hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]
    except OSError:
        return None
