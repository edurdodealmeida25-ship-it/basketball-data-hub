"""BDH · Inteligência esportiva — linha esportiva determinística (spec 06/12, §5–13).

Tudo aqui é cálculo (Python), sem preço de casa: identidade, curva de sustentação, matriz de contexto, exceções,
influência do adversário, oportunidades e reação ao placar. Reaproveita ops/potential.py (carga, equipe-jogo, potencial
do confronto) e ops/evidence.py (quadro do jogador, janelas, defesa em camadas, mudança estrutural, Wilson).

Regra de tempo: só entram jogos com game_date < data da rodada. Características conhecidas antes de cada jogo histórico
(mando, descanso, classe do adversário até a véspera, ritmo esperado até a véspera, titularidade) ficam separadas das
circunstâncias realizadas (vitória, margem final, minutos, presença de companheiros no box).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OPS = HERE.parent
sys.path.insert(0, str(OPS))
import evidence as EV  # noqa: E402
import potential as PT  # noqa: E402

PAR = json.loads((HERE / "params.json").read_text(encoding="utf-8"))
METRICS = PAR["metrics"]
COMBOS = PAR.get("combos", {})                 # mercados combinados: soma das métricas do MESMO jogador no MESMO jogo (descritivo)
ALL = METRICS + list(COMBOS)
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3", pr="pontos + rebotes", pa="pontos + assistências",
          ra="rebotes + assistências", pra="pontos + rebotes + assistências")
TEAM_KEY = dict(pts="pts", reb="reb", ast="ast", fg3m="fg3m")


def jf(x, d=4):
    if x is None:
        return None
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    try:
        v = float(x)
    except (TypeError, ValueError):
        return x
    return round(v, d) if np.isfinite(v) else None


def band(n):
    for lo, hi, lab in PAR["sample_bands"]:
        if lo <= n <= hi:
            return lab
    return "inexistente"


def wilson(k, n, z=None):
    z = PAR["curve"]["wilson_z"] if z is None else z
    lo, hi = EV.wilson(k, n, z)
    return jf(lo, 3), jf(hi, 3)


def level_stats(vals, L):
    """Frequência num nível. Linha inteira: valor igual à linha é devolução (não conta como acerto nem erro)."""
    v = np.asarray(vals, float)
    v = v[np.isfinite(v)]
    over, under = int((v > L).sum()), int((v < L).sum())
    push = int(len(v) - over - under)
    dec = over + under
    return dict(L=L, n=len(v), over=over, under=under, push=push, f_over=jf(over / dec) if dec else None, f_under=jf(under / dec) if dec else None)


# ------------------------------------------------------------------ base
def load(players, teams):
    p, t = PT.load(players, teams)
    return p, t, PT.team_games(t)


def _asof(g, season, col_num, col_den=None, per=100.0, min_n=5):
    """Valor de cada equipe ATÉ A VÉSPERA de cada data da temporada (sem o jogo do dia): tabela data × equipe."""
    s = g[g.season_label == season].sort_values(["game_date", "game_id"])
    dates = pd.DatetimeIndex(sorted(s.game_date.unique()))
    num = s.pivot_table(index="game_date", columns="team_id", values=col_num, aggfunc="sum").reindex(dates).fillna(0).cumsum()
    cnt = s.pivot_table(index="game_date", columns="team_id", values=col_num, aggfunc="size").reindex(dates).fillna(0).cumsum()
    if col_den:
        den = s.pivot_table(index="game_date", columns="team_id", values=col_den, aggfunc="sum").reindex(dates).fillna(0).cumsum()
        val = per * num / den.replace(0, np.nan)
    else:
        val = num / cnt.replace(0, np.nan)
    val = val.where(cnt >= min_n)
    return val.shift(1)          # na data D vale o acumulado das datas anteriores


def pregame_tables(g, date):
    """Classe do adversário por métrica (terços da concessão por 100 posses até a véspera) e ritmo até a véspera, por data."""
    pre = g[g.game_date < pd.Timestamp(date)]
    out = {}
    for season in sorted(pre.season_label.unique())[-2:]:
        d = {}
        for m in METRICS:
            d["conc_" + m] = _asof(pre, season, "al_" + TEAM_KEY[m], "al_poss")
        d["pace"] = _asof(pre, season, "pace")
        out[season] = d
    return out


def _tercile(tab, date, team, invert=False):
    """Terço de `team` entre as equipes naquela data: 0 = menos, 2 = mais."""
    if tab is None or date not in tab.index:
        return None
    row = tab.loc[date].dropna()
    if team not in row.index or len(row) < 10:
        return None
    r = row.rank(pct=True)[team]
    return 0 if r <= 1 / 3 else (2 if r > 2 / 3 else 1)


def _relv(tab, date, team):
    """Concessão do adversário até a véspera ÷ mediana das equipes naquela data (1,10 = cede 10% acima da mediana)."""
    if tab is None or date not in tab.index:
        return np.nan
    row = tab.loc[date].dropna()
    if team not in row.index or len(row) < 10 or not row.median():
        return np.nan
    return float(row[team] / row.median())


AG_MIN_L5, AG_MIN_T = 4, 10


def agenda(fr, m):
    """Adversários anteriores (diretriz 09/12 §4): quanto da mudança recente acompanha a dificuldade do calendário. Descritivo e sem
    vazamento (concessão de cada adversário até a véspera do jogo). Não separa causa: 'parte associada ao calendário' é uma conta
    proporcional simples (a produção acompanharia a concessão do adversário), uma referência, não um efeito estimado."""
    parts = COMBOS.get(m, (m,))
    if not all(f"oppr_{c}" in fr for c in parts) or len(fr) < 8:
        return None
    if len(parts) > 1:   # combinado: média dos componentes ponderada pelo peso de cada um na temporada
        w = np.array([max(fr[c].mean(), 1e-9) for c in parts])
        rel = sum(wi * fr[f"oppr_{c}"] for wi, c in zip(w, parts)) / w.sum()
    else:
        rel = fr[f"oppr_{m}"]
    out = {}
    S = fr.assign(_r=rel)
    for lab, w in (("temporada", S), ("L10", S.tail(10)), ("L5", S.tail(5))):
        out[lab] = dict(n=int(len(w)), media=jf(w[m].mean(), 2), min=jf(w.mins.mean(), 1), por36=jf((w[m] / w.mins.clip(lower=1) * 36).mean(), 2),
                        adv_rel=jf(w._r.mean(), 3), adv_n=int(w._r.notna().sum()),
                        adv_fortes=int((w._r < 0.95).sum()), adv_permissivos=int((w._r > 1.05).sum()))
    T, L = out["temporada"], out["L5"]
    # INTEL-1.2: cobertura mínima de adversários com concessão conhecida (L5 ≥ 4 de 5; temporada ≥ 10 e ≥ 60%)
    cov_ok = L["adv_n"] >= AG_MIN_L5 and T["adv_n"] >= AG_MIN_T and T["adv_n"] >= 0.6 * T["n"]
    out["cobertura_ok"] = bool(cov_ok)
    if not cov_ok:
        out["txt"] = (f"Cobertura insuficiente da concessão dos adversários anteriores (L5 {L['adv_n']}/{L['n']}, temporada {T['adv_n']}/{T['n']}): "
                      "sem leitura de calendário.")
        return out
    if not (T["media"] and T["media"] >= 1 and T["adv_rel"] and L["adv_rel"] and L["media"] is not None):   # média < 1: variação % sem sentido
        out["txt"] = "Média da temporada baixa demais para variação percentual: sem leitura de calendário."
        return out
    obs = L["media"] / T["media"] - 1
    cal = L["adv_rel"] / T["adv_rel"] - 1
    mn = (L["min"] / T["min"] - 1) if T["min"] else None
    p36 = (L["por36"] / T["por36"] - 1) if T["por36"] else None
    out["L5_var"], out["L5_cal"], out["L5_resto"], out["L5_min_var"], out["L5_por36_var"] = jf(obs, 3), jf(cal, 3), jf(obs - cal, 3), jf(mn, 3), jf(p36, 3)
    lab = ("calendário mais fácil" if cal >= 0.05 else "calendário mais difícil" if cal <= -0.05 else "calendário parecido com o da temporada")
    out["txt"] = (f"L5 {obs:+.0%} contra a temporada. Exposição: minutos {mn:+.0%}" if mn is not None else f"L5 {obs:+.0%} contra a temporada. Exposição: minutos —")
    out["txt"] += ((f"; por 36 min {p36:+.0%}" if p36 is not None else "") +
                   f". Calendário: os adversários do L5 cederam {L['adv_rel']:.0%} da mediana da liga (temporada {T['adv_rel']:.0%}), {lab}; "
                   f"pela referência proporcional, {cal:+.0%} da variação acompanha o calendário e {obs - cal:+.0%} não é associado a ele "
                   "(não é efeito individual). Associação descritiva, não causa.")
    return out


OPP_LBL = {0: "forte (cede pouco)", 1: "intermediário", 2: "permissivo (cede muito)"}
PACE_LBL = {0: "baixo", 1: "intermediário", 2: "alto"}


def team_rest(g):
    """Dias desde o jogo anterior da equipe (conhecido antes do jogo)."""
    x = g[["game_id", "team_id", "game_date"]].drop_duplicates().sort_values(["team_id", "game_date"])
    x["rest"] = x.groupby("team_id").game_date.diff().dt.days
    return x.set_index(["game_id", "team_id"]).rest


def starters_map(records, p, date):
    """Titularidade histórica (cache ESPN do E1 em records/ops/e1_tit, casada ao player_id pelo vetor do box)."""
    try:
        import e1_sombra as E1
        C = E1.load_cache(records, date)
        S, cov = E1.starters_by_pid(C, p.rename(columns={"mins": "_m"}))
        S = S.copy()
        S["starter"] = S.starter.map({True: 1, False: 0, "True": 1, "False": 0})
        return S.set_index(["game_date", "team_id", "player_id"]).starter, cov
    except Exception as ex:   # noqa: BLE001
        print("::warning::titularidade histórica indisponível:", repr(ex))
        return pd.Series(dtype=float), 0.0


# ------------------------------------------------------------------ quadro do jogador
def player_games(p, t, g, pid, tid, date, pre_tabs, rest, starters):
    """Jogos do jogador antes da data (temporada atual; se curta, completa com a anterior), com contexto pré-jogo e realizado."""
    H = PAR["history"]
    seasons = sorted(t[t.game_date < pd.Timestamp(date)].season_label.unique())
    cur = seasons[-1]
    x = p[(p.player_id == pid) & (p.game_date < pd.Timestamp(date)) & (p.mins > 0) & p.season_label.isin(seasons[-2:])].sort_values("game_date")
    xc = x[x.season_label == cur]
    mixed = False
    if len(xc) < H["min_games_current"]:
        x = x.tail(max(len(xc), H["fallback_games"]))
        mixed = bool((x.season_label != cur).any())
    else:
        x = xc
    if x.empty:
        return x, dict(cur=cur, mixed=False, n_cur=0)
    tt = t[["game_id", "team_id", "fga", "fgm", "fg3a", "fg3m", "fta", "reb", "ast", "pts", "min"]].rename(
        columns=lambda c: c if c in ("game_id", "team_id") else "t_" + c)
    oo = t[["game_id", "team_id", "reb", "pts", "fga", "fgm"]].rename(columns={"team_id": "opp_team_id", "reb": "o_reb", "pts": "o_pts", "fga": "o_fga", "fgm": "o_fgm"})
    gp = g[["game_id", "team_id", "pace", "poss"]].rename(columns={"pace": "g_pace", "poss": "g_poss"})
    x = x.merge(tt, on=["game_id", "team_id"], how="left").merge(oo, on=["game_id", "opp_team_id"], how="left").merge(gp, on=["game_id", "team_id"], how="left")
    for c, parts in COMBOS.items():
        x[c] = x[list(parts)].sum(axis=1, min_count=len(parts))
    x["glen"] = pd.to_numeric(x.t_min, errors="coerce").clip(lower=48).fillna(48)
    x["margin"] = x.t_pts - x.o_pts
    x["win"] = (x.margin > 0).astype(int)
    x["tsa"] = x.fga + 0.44 * x.fta
    x["game_reb"] = x.t_reb + x.o_reb
    x["mates_fgm"] = x.t_fgm - x.fgm
    x["reb_opp"] = x.game_reb * x.mins / x.glen          # rebotes do jogo enquanto em quadra (proxy de oportunidade)
    x["ast_opp"] = x.mates_fgm * x.mins / x.glen         # cestas dos companheiros enquanto em quadra (proxy)
    x["rest"] = [rest.get((a, b), np.nan) for a, b in zip(x.game_id, x.team_id)]
    x["home"] = x.home.map({True: 1, False: 0, 1: 1, 0: 0})
    for m in METRICS:   # INTEL-1.2: concessão relativa NUMÉRICA do adversário até a véspera daquele jogo (sem vazamento)
        x["oppr_" + m] = [_relv(pre_tabs.get(s, {}).get("conc_" + m), d, o) for s, d, o in zip(x.season_label, x.game_date, x.opp_team_id)]
    for m in METRICS:
        x["opp_" + m] = [_tercile(pre_tabs.get(s, {}).get("conc_" + m), d, o) for s, d, o in zip(x.season_label, x.game_date, x.opp_team_id)]
    pace_t = [_tercile(pre_tabs.get(s, {}).get("pace"), d, a) for s, d, a in zip(x.season_label, x.game_date, x.team_id)]
    pace_o = [_tercile(pre_tabs.get(s, {}).get("pace"), d, o) for s, d, o in zip(x.season_label, x.game_date, x.opp_team_id)]
    x["pace_exp"] = [None if a is None or b is None else int(round((a + b) / 2)) for a, b in zip(pace_t, pace_o)]
    x["starter"] = [starters.get((d, a, pid), np.nan) for d, a in zip(x.game_date, x.team_id)]
    return x.reset_index(drop=True), dict(cur=cur, mixed=mixed, n_cur=int(len(xc)))


def teammates(p, tid, pid, date, cur):
    """Companheiros relevantes (≥ 20 min/jogo e ≥ 5 jogos na temporada atual), em ordem de minutos."""
    C = PAR["contexts"]
    q = p[(p.team_id == tid) & (p.season_label == cur) & (p.game_date < pd.Timestamp(date)) & (p.mins > 0) & (p.player_id != pid)]
    a = q.groupby("player_id").agg(mpg=("mins", "mean"), n=("game_id", "nunique"))
    a = a[(a.mpg >= C["teammate_min_mpg"]) & (a.n >= C["teammate_min_games"])].sort_values("mpg", ascending=False)
    return [(int(i), float(r.mpg)) for i, r in a.head(C["teammates_top"]).iterrows()]


# ------------------------------------------------------------------ identidade (§6)
def _w(v):
    v = np.asarray(v, float)
    v = v[np.isfinite(v)]
    if not len(v):
        return None
    q = np.quantile(v, [0.1, 0.25, 0.5, 0.75, 0.9])
    return dict(n=int(len(v)), mean=jf(v.mean(), 2), med=jf(q[2], 2), sd=jf(v.std(ddof=1) if len(v) > 1 else np.nan, 2),
                q10=jf(q[0], 2), q25=jf(q[1], 2), q75=jf(q[3], 2), q90=jf(q[4], 2), min=jf(v.min(), 1), max=jf(v.max(), 1))


def identity(fr, m, info):
    S, L10, L5 = fr, fr.tail(10), fr.tail(5)
    win = {lab: _w(w[m]) for lab, w in (("temporada", S), ("L10", L10), ("L5", L5))}
    mins = {lab: _w(w.mins) for lab, w in (("temporada", S), ("L10", L10), ("L5", L5))}
    st = fr.starter.dropna()
    vol_col = dict(pts="tsa", fg3m="fg3a", reb="reb_opp", ast="ast_opp", ra="reb_opp").get(m, "tsa")
    try:
        sus = EV.sustain(_ev_frame(fr), m)
    except KeyError:   # combinado: a tendência é lida nos componentes (pts/reb/ast), não no total
        sus = dict(structural=dict(label="ver componentes", txt="Combinado: tendência lida em cada componente."), txt="Combinado: ver os componentes.")
    cvm = (mins["temporada"] or {}).get("sd")
    return dict(windows=win, minutes=mins,
                minutes_stability=("estável" if cvm is not None and mins["temporada"]["mean"] and cvm / mins["temporada"]["mean"] < 0.15 else
                                   "instável" if cvm is not None else "—"),
                starter_rate=jf(st.mean(), 2) if len(st) else None, starter_n=int(len(st)),
                starter_l5=jf(fr.tail(5).starter.dropna().mean(), 2) if fr.tail(5).starter.notna().any() else None,
                volume=dict(col=vol_col, season=jf(fr[vol_col].mean(), 2), l10=jf(L10[vol_col].mean(), 2), l5=jf(L5[vol_col].mean(), 2)),
                usage=dict(season=jf(fr.usg_pct.mean(), 3) if "usg_pct" in fr else None, l5=jf(L5.usg_pct.mean(), 3) if "usg_pct" in fr else None),
                trend=dict(label=sus["structural"]["label"], txt=sus["structural"]["txt"], driver=sus["txt"]),
                mixed_seasons=info.get("mixed", False), n_current=info.get("n_cur"))


def _ev_frame(fr):
    """Quadro no formato de ops/evidence.sustain (mesmas colunas)."""
    return fr


# ------------------------------------------------------------------ curva de sustentação (§7)
def ladder(vals):
    v = np.asarray(vals, float)
    v = v[np.isfinite(v)]
    top = int(np.ceil(v.max())) if len(v) else 0
    return [k + 0.5 for k in range(0, max(top, 1) + 1)]


def curve(fr, m):
    C = PAR["curve"]
    v_s, v10, v5 = fr[m].to_numpy(float), fr.tail(10)[m].to_numpy(float), fr.tail(5)[m].to_numpy(float)
    steps = []
    for L in ladder(v_s):
        s = level_stats(v_s, L)
        lo, hi = wilson(s["over"], s["n"])
        a = v_s[v_s > L] - L
        b = L - v_s[v_s < L]
        steps.append(dict(L=L, n=s["n"], k=s["over"], f=s["f_over"], lo=lo, hi=hi,
                          f10=level_stats(v10, L)["f_over"], k10=level_stats(v10, L)["over"], n10=len(v10),
                          f5=level_stats(v5, L)["f_over"], k5=level_stats(v5, L)["over"], n5=len(v5),
                          mag_over=jf(a.mean(), 2) if len(a) else None, mag_under=jf(b.mean(), 2) if len(b) else None))
    n = len(v_s)
    over_lvl = max((s["L"] for s in steps if s["f"] is not None and s["f"] >= C["over_sustained"]), default=None) if n >= C["min_n"] else None
    under_lvl = min((s["L"] for s in steps if s["f"] is not None and (1 - s["f"]) >= C["under_sustained"]), default=None) if n >= C["min_n"] else None
    ctx = [s["L"] for s in steps if s["f"] is not None and C["context_low"] <= s["f"] <= C["context_high"]]
    atyp = min((s["L"] for s in steps if s["f"] is not None and s["f"] <= C["atypical"]), default=None)
    return dict(steps=steps, n=n, over_level=over_lvl, under_level=under_lvl,
                context_zone=[min(ctx), max(ctx)] if ctx else None, atypical_from=atyp,
                note="Frequência histórica, não probabilidade calibrada. Degraus .5 não têm devolução; linhas inteiras são tratadas no cruzamento com o mercado.")


def monotone(steps, key="f"):
    vals = [s[key] for s in steps if s.get(key) is not None]
    return all(a >= b - 1e-12 for a, b in zip(vals, vals[1:]))


# ------------------------------------------------------------------ matriz de contexto (§8–9)
def context_defs(fr, m, mates, names):
    C = PAR["contexts"]
    mb = C["minutes_bands"]
    d = [
        ("Resultado (realizado)", "realizado", [("vitória", fr.win == 1), ("derrota", fr.win == 0)]),
        ("Placar final (realizado)", "realizado", [(f"equilibrado (≤ {C['margin_close']})", fr.margin.abs() <= C["margin_close"]),
                                                   (f"elástico (≥ {C['margin_elastic']})", fr.margin.abs() >= C["margin_elastic"])]),
        ("Placar final do time (realizado)", "realizado", [(f"venceu por ≥ {C['margin_elastic']}", fr.margin >= C["margin_elastic"]),
                                                          (f"perdeu por ≥ {C['margin_elastic']}", fr.margin <= -C["margin_elastic"])]),
        ("Ritmo esperado (até a véspera)", "pré-jogo", [(PACE_LBL[k], fr.pace_exp == k) for k in (0, 1, 2)]),
        ("Titularidade (ESPN)", "pré-jogo*", [("titular", fr.starter == 1), ("reserva", fr.starter == 0)]),
        ("Minutos (realizado)", "realizado", [(f"{a}–{b} min" if b < 99 else f"{a}+ min", (fr.mins >= a) & (fr.mins < b)) for a, b in zip(mb, mb[1:])]),
        ("Mando", "pré-jogo", [("casa", fr.home == 1), ("fora", fr.home == 0)]),
        ("Descanso", "pré-jogo", [("2º jogo seguido", fr.rest == 1), ("1 dia", fr.rest == 2), ("2+ dias", fr.rest >= 3)]),
    ]
    if "opp_" + m in fr:   # combinados não têm concessão própria da defesa (ver componentes)
        d.insert(3, (f"Adversário em {ML[m]} (até a véspera)", "pré-jogo", [(OPP_LBL[k], fr["opp_" + m] == k) for k in (0, 1, 2)]))
    for mid, mpg in mates:
        pres = fr.game_id.isin(set(MATE_GAMES.get(mid, ())))
        d.append((f"Com {names.get(mid, mid)} ({mpg:.0f} min/j)", "pré-jogo*", [("presente", pres), ("ausente", ~pres)]))
    return d


MATE_GAMES: dict = {}


def matrix(fr, m, levels, mates, names):
    rows = []
    v = fr[m].to_numpy(float)
    for title, kind, cells in context_defs(fr, m, mates, names):
        out = []
        for lab, mask in cells:
            mk = np.asarray(mask.fillna(False) if hasattr(mask, "fillna") else mask, bool)
            idx = np.where(mk)[0].tolist()
            cc = dict(lab=lab, n=len(idx), band=band(len(idx)), idx=idx, mean=jf(v[mk].mean(), 2) if len(idx) else None, lv={})
            for L in levels:
                s = level_stats(v[mk], L)
                cc["lv"][str(L)] = dict(k=s["over"], f=s["f_over"])
            out.append(cc)
        rows.append(dict(title=title, kind=kind, cells=out))
    return rows


# ------------------------------------------------------------------ exceções (§13)
def _norms(fr):
    med = lambda c: float(np.nanmedian(fr[c])) if c in fr and fr[c].notna().any() else np.nan   # noqa: E731
    tsa_pm = fr.tsa / fr.mins
    return dict(mins=med("mins"), tsa_pm=float(np.nanmedian(tsa_pm)), ppt=float(fr.pts.sum() / max(fr.tsa.sum(), 1e-9)),
                fg3a_pm=float(np.nanmedian(fr.fg3a / fr.mins)), p3=float(fr.fg3m.sum() / fr.fg3a.sum()) if fr.fg3a.sum() else np.nan,
                reb_opp_pm=float(np.nanmedian(fr.reb_opp / fr.mins)), cap=float(fr.reb.sum() / max(fr.reb_opp.sum(), 1e-9)),
                ast_opp_pm=float(np.nanmedian(fr.ast_opp / fr.mins)), cre=float(fr.ast.sum() / max(fr.ast_opp.sum(), 1e-9)),
                starter=float(fr.starter.dropna().mean()) if fr.starter.notna().any() else np.nan)


def factors(r, m, N, direction, mates_absent):
    """Fatores observados no box daquele jogo, no sentido do desvio (direction = -1 ficou abaixo, +1 acima)."""
    E = PAR["exceptions"]
    C = PAR["contexts"]
    f = []
    if np.isfinite(N["mins"]) and N["mins"] > 0:
        rel = r.mins / N["mins"]
        if direction < 0 and rel <= E["min_low"]:
            f.append(("exposição", f"{r.mins:.0f} min (mediana {N['mins']:.0f})", "observado"))
        if direction > 0 and rel >= E["min_high"]:
            f.append(("exposição", f"{r.mins:.0f} min (mediana {N['mins']:.0f})", "observado"))
    vol = dict(pts=(r.tsa / r.mins, N["tsa_pm"], "tentativas/min"), fg3m=(r.fg3a / r.mins, N["fg3a_pm"], "3PA/min"),
               reb=(r.reb_opp / r.mins, N["reb_opp_pm"], "rebotes do jogo em quadra/min (proxy)"),
               ast=(r.ast_opp / r.mins, N["ast_opp_pm"], "cestas dos companheiros em quadra/min (proxy)"),
               ra=(r.reb_opp / r.mins, N["reb_opp_pm"], "rebotes do jogo em quadra/min (proxy)")).get(m, (r.tsa / r.mins, N["tsa_pm"], "tentativas/min"))
    if np.isfinite(vol[0]) and vol[1] > 0:
        rv = vol[0] / vol[1]
        if (direction < 0 and rv <= E["vol_low"]) or (direction > 0 and rv >= E["vol_high"]):
            f.append(("volume/oportunidade", f"{vol[2]} {rv - 1:+.0%} da mediana", "observado"))
    if m == "pts" and r.tsa > 0:
        re = (r.pts / r.tsa) / N["ppt"] if N["ppt"] else np.nan
        if (direction < 0 and re <= E["eff_low"]) or (direction > 0 and re >= E["eff_high"]):
            f.append(("eficiência", f"pontos por tentativa {re - 1:+.0%} do habitual", "observado"))
    if m == "fg3m" and r.fg3a >= 3 and np.isfinite(N["p3"]):
        d = r.fg3m / r.fg3a - N["p3"]
        if (direction < 0 and d <= -E["p3_pp"]) or (direction > 0 and d >= E["p3_pp"]):
            f.append(("eficiência", f"3P% {r.fg3m:.0f}/{r.fg3a:.0f} ({d:+.0%} p.p. vs temporada)", "observado"))
    if m == "reb" and r.reb_opp > 0:
        re = (r.reb / r.reb_opp) / N["cap"] if N["cap"] else np.nan
        if (direction < 0 and re <= E["eff_low"]) or (direction > 0 and re >= E["eff_high"]):
            f.append(("participação", f"captura {re - 1:+.0%} do habitual", "observado"))
    if m == "ast" and r.ast_opp > 0:
        re = (r.ast / r.ast_opp) / N["cre"] if N["cre"] else np.nan
        if (direction < 0 and re <= E["eff_low"]) or (direction > 0 and re >= E["eff_high"]):
            f.append(("participação", f"criação {re - 1:+.0%} do habitual", "observado"))
    if abs(r.margin) >= C["blowout"]:
        f.append(("roteiro", f"placar elástico ({int(r.margin):+d})", "observado"))
    if r.glen > 48:
        f.append(("roteiro", "prorrogação", "observado"))
    oc = getattr(r, "opp_" + m, None)
    if oc is not None and np.isfinite(oc if oc is not None else np.nan):
        if (direction < 0 and oc == 0) or (direction > 0 and oc == 2):
            f.append(("adversário", f"adversário {OPP_LBL[int(oc)]} em {ML[m]}", "associado (hipótese)"))
    if np.isfinite(N["starter"]) and pd.notna(r.starter):
        if N["starter"] >= 0.7 and r.starter == 0 and direction < 0:
            f.append(("função", "saiu do banco (titular habitual)", "observado"))
        if N["starter"] <= 0.3 and r.starter == 1 and direction > 0:
            f.append(("função", "foi titular (reserva habitual)", "observado"))
    if mates_absent:
        f.append(("companheiros", "sem " + ", ".join(mates_absent), "associado (hipótese)"))
    return f


def exceptions(fr, m, L, side, mates, names):
    """Jogos que contrariaram o nível (side='Over': ficou abaixo; 'Under': ficou acima), com fatores e classe."""
    if L is None or fr.empty:
        return []
    E = PAR["exceptions"]
    N = _norms(fr)
    out = []
    for i, r in enumerate(fr.itertuples()):
        v = getattr(r, m)
        fail = (v < L) if side == "Over" else (v > L)
        if not fail:
            continue
        direction = -1 if side == "Over" else 1
        absent = [names.get(mid, str(mid)) for mid, _ in mates if r.game_id not in MATE_GAMES.get(mid, ())]
        fs = factors(r, m, N, direction, absent)
        gap = abs(v - L) / max(L, 1)
        if any(np.isnan(x) for x in (r.t_fga, r.t_reb) if x is not None):
            cls = "evidência insuficiente"
        elif any(x[2] == "observado" for x in fs):
            cls = "atípico explicado"
        elif gap <= E["near_miss"]:
            cls = "habitual"
        else:
            cls = "atípico sem explicação"
        out.append(dict(i=i, d=f"{r.game_date:%d/%m/%y}", v=jf(v, 1), min=jf(r.mins, 1), cls=cls,
                        f=[dict(k=a, t=b, src=c) for a, b, c in fs]))
    return out


def surpasses(fr, m, L, mates, names):
    """Simetria: jogos em que superou um nível normalmente difícil (frequência ≤ atípico)."""
    return exceptions(fr, m, L, "Under", mates, names) if L is not None else []


# ------------------------------------------------------------------ interação com o adversário (§10)
class Opp:
    """Cache por rodada: defesa em camadas (ops/evidence) e produção de funções semelhantes contra cada defesa."""

    def __init__(self, p, g, date):
        self.p, self.g, self.date = p, g, pd.Timestamp(date)
        self.dt, self.cur = EV.defense_table(g, date)
        self.lg = PT.League(g[g.game_date < self.date])
        self._lay = {}
        cur = self.cur
        q = p[(p.game_date < self.date) & (p.season_label == cur) & (p.mins > 0)].copy()
        q["tsa"] = q.fga + 0.44 * q.fta
        for c, parts in COMBOS.items():
            q[c] = q[list(parts)].sum(axis=1)
        self.q = q
        agg = q.groupby("player_id").agg(n=("game_id", "size"), mins=("mins", "sum"), **{f"s_{k}": (k, "sum") for k in ("pts", "reb", "ast", "fg3m", "fg3a", "tsa", *COMBOS)})
        self.agg = agg

    def layers(self, oid, m):
        k = (oid, m)
        if k not in self._lay:
            try:
                self._lay[k] = EV.defense_layers(self.dt, self.cur, oid, m, self.lg)
            except Exception as ex:   # noqa: BLE001
                print("::warning::camadas", oid, m, repr(ex))
                self._lay[k] = None
        return self._lay[k]

    def similar(self, pid, oid, m):
        O = PAR["opponent"]
        A = self.agg
        if pid not in A.index:
            return None
        rate = A[f"s_{m}"] / A.mins
        me = rate.get(pid, np.nan)
        if not np.isfinite(me) or me <= 0:
            return None
        ok = A[(A.mins / A.n >= O["similar_min_mpg"]) & ((rate / me - 1).abs() <= O["similar_rate_tol"]) & (A.n >= 5)].index
        x = self.q[(self.q.opp_team_id == oid) & self.q.player_id.isin(ok) & (self.q.player_id != pid)].copy()
        if x.empty:
            return dict(n=0, players=0, txt="Nenhum jogador de produção semelhante enfrentou esta defesa na temporada.")
        a = A.loc[x.player_id]
        n1 = (a.n.to_numpy() - 1).clip(min=1)
        base_m = (a[f"s_{m}"].to_numpy() - x[m].to_numpy()) / n1            # média do próprio jogador SEM aquele jogo
        base_min = (a.mins.to_numpy() - x.mins.to_numpy()) / n1
        vc = dict(pts="tsa", fg3m="fg3a", reb="mins", ast="mins").get(m, "mins")
        base_vol = (a[f"s_{vc}"].to_numpy() - x[vc].to_numpy()) / n1 if vc != "mins" else base_min
        x["r"] = x[m].to_numpy() / np.where(base_m > 0, base_m, np.nan)
        x["r_min"] = x.mins.to_numpy() / np.where(base_min > 0, base_min, np.nan)
        x["r_vol"] = x[vc].to_numpy() / np.where(base_vol > 0, base_vol, np.nan)
        x = x.sort_values("game_date")
        h = len(x) // 2
        r1, r2 = x.r.iloc[:h].mean() if h else np.nan, x.r.iloc[h:].mean()
        stab = ("estável" if np.isfinite(r1) and np.sign(r1 - 1) == np.sign(r2 - 1) else "instável" if np.isfinite(r1) else "sem divisão")
        mr = float(x.r.mean())
        src = "minutos" if abs(x.r_min.mean() - 1) >= abs(mr - 1) * 0.6 else ("volume" if m in ("pts", "fg3m") and abs(x.r_vol.mean() - 1) >= abs(mr - 1) * 0.6 else "eficiência/participação")
        return dict(n=int(len(x)), players=int(x.player_id.nunique()), ratio=jf(mr, 3), r_min=jf(x.r_min.mean(), 3), r_vol=jf(x.r_vol.mean(), 3),
                    stability=stab, source=src, band=band(len(x)),
                    txt=(f"{x.player_id.nunique()} jogadores de produção semelhante ({len(x)} jogos) fizeram {mr - 1:+.0%} da própria média contra esta defesa; "
                         f"minutos {x.r_min.mean() - 1:+.0%}; diferença mais ligada a {src}; estabilidade entre metades: {stab}. Descritivo, não é multiplicador."))

    def h2h(self, fr, oid, m):
        x = fr[fr.opp_team_id == oid]
        return [dict(d=f"{r.game_date:%d/%m/%y}", v=jf(getattr(r, m), 1), min=jf(r.mins, 1)) for r in x.itertuples()]


# ------------------------------------------------------------------ reação ao placar (§12)
def reaction(fr, m):
    C = PAR["contexts"]
    groups = [("à frente no fim (≥ 10)", fr.margin >= 10), ("equilibrado (< 10)", fr.margin.abs() < 10), ("atrás no fim (≥ 10)", fr.margin <= -10),
              (f"elástico (≥ {C['blowout']})", fr.margin.abs() >= C["blowout"])]
    out = []
    for lab, mk in groups:
        x = fr[mk]
        out.append(dict(lab=lab, n=int(len(x)), band=band(len(x)), mins=jf(x.mins.mean(), 1), v=jf(x[m].mean(), 2),
                        rate=jf(x[m].sum() / x.mins.sum() * 36, 2) if len(x) and x.mins.sum() else None,
                        fga=jf(x.fga.mean(), 1)))
    return dict(groups=out, note="Placar FINAL do jogo (box). Tempo à frente/atrás durante a partida exige play-by-play, que não está na base diária.")


def clean(o):
    """JSON estrito: NaN/inf viram null; tipos numpy viram nativos (todo arquivo gravado passa por aqui)."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set)):
        return [clean(v) for v in o]
    if isinstance(o, (bool, np.bool_)):
        return bool(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (float, np.floating)):
        return float(o) if np.isfinite(o) else None
    if isinstance(o, (pd.Timestamp,)):
        return o.isoformat()
    return o
