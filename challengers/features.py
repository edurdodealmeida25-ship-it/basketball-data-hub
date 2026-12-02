"""BDH V7 experimental — variáveis ponto-no-tempo para os módulos desafiantes.

Toda variável de uma linha (jogador, jogo) usa apenas jogos de datas anteriores.
O baseline V3 é replicado aqui só para comparação na mesma amostra; o motor original
(models/bdh_motor_v3.py) não é importado nem alterado.
"""
import numpy as np
import pandas as pd

M = ["pts", "reb", "ast", "fg3m"]
HL = dict(minutes_numeric=3, pts=10, reb=10, ast=10, fg3m=15, pra=5)   # meias-vidas do V3
K_TEAM = 8          # pseudo-jogos de encolhimento da concessão/ritmo do time
K_TSA, K_3PA = 100, 150   # pseudo-tentativas de encolhimento da eficiência
LAM_CAREER = 0.5 ** (1 / 40)
ROLE_THR = dict(criador=("ast", 6), arremessador=("fg3a", 7), reboteiro=("reb", 10), finalizador=("fga", 16))
SIM_COLS = dict(pts=["pts", "fta"], reb=["reb", "oreb"], ast=["ast", "pts"], fg3m=["fg3m", "fg3a"])
DEF_COLS = ["pts", "reb", "ast", "fg3m", "fg3a", "fta", "oreb", "fga"]
SIM_H, K_SIM, K_H2H = 0.75, 5.0, 2.0
FUNC_K = (0, 10, 40, 160)


def _prior_cumsum(g, col):
    return g[col].transform(lambda x: x.cumsum().shift())


def team_features(t):
    t = t.sort_values(["game_date", "game_id"]).reset_index(drop=True).copy()
    opp = t[["game_id", "team_id"] + DEF_COLS + ["poss"]].rename(
        columns={"team_id": "opp_team_id", "poss": "opp_poss", **{c: "al_" + c for c in DEF_COLS}})
    t = t.merge(opp, on=["game_id", "opp_team_id"], validate="one_to_one")
    t["tsa"] = t.fga + 0.44 * t.fta
    # médias da liga antes de cada data (temporada corrente; início de temporada usa a temporada anterior)
    agg = ["al_" + c for c in DEF_COLS] + ["opp_poss", "pace", "pts", "tsa", "fg3m", "fg3a"]
    d = t.groupby(["season_label", "game_date"])[agg].sum(min_count=1).fillna(0)
    d["n"] = t.groupby(["season_label", "game_date"]).pace.count()
    cum = d.groupby(level=0).cumsum() - d
    fin = d.groupby(level=0).sum()
    seasons = sorted(fin.index)
    prev = {s: (seasons[i - 1] if i > 0 else s) for i, s in enumerate(seasons)}   # 1ª temporada: aquecimento com a própria
    lg = pd.DataFrame(index=d.index)
    for name, num, den in [("lg_" + c, "al_" + c, "opp_poss") for c in DEF_COLS] + [("lg_pace", "pace", "n"), ("lg_pps", "pts", "tsa"), ("lg_fg3", "fg3m", "fg3a")]:
        scale = 100 if den == "opp_poss" else 1
        cur = scale * cum[num] / cum[den].replace(0, np.nan)
        fb = pd.Series([scale * fin.loc[prev[s], num] / fin.loc[prev[s], den] for s, _ in d.index], index=d.index)
        lg[name] = cur.where(cum.n >= 60, fb)
    t = t.merge(lg.reset_index(), on=["season_label", "game_date"], how="left")
    t = t.sort_values(["team_id", "game_date", "game_id"]).reset_index(drop=True)
    g = t.groupby(["team_id", "season_label"])
    t["tgp"] = g.cumcount()
    cp = _prior_cumsum(g, "opp_poss").fillna(0)
    for c in DEF_COLS:
        ca = _prior_cumsum(g, "al_" + c).fillna(0)
        t["rate_" + c] = 100 * (ca + K_TEAM * t["lg_" + c]) / (cp + K_TEAM * 100)
        t["dfac_" + c] = t["rate_" + c] / t["lg_" + c]
    t["pace_sh"] = (_prior_cumsum(g, "pace").fillna(0) + K_TEAM * t.lg_pace) / (t.tgp + K_TEAM)
    t["net_sh"] = _prior_cumsum(g, "net_rating").fillna(0) / (t.tgp + K_TEAM)
    t["rest"] = g.game_date.diff().dt.days
    t["b2b"] = (t.rest == 1).astype(float)
    keep = ["game_id", "team_id", "tgp", "pace_sh", "net_sh", "rest", "b2b", "lg_pace", "lg_pps", "lg_fg3"] + \
           ["rate_" + c for c in DEF_COLS] + ["dfac_" + c for c in DEF_COLS]
    return t[keep]


def roster_pass(p, t):
    """Para cada jogo de cada time: jogadores vistos nos 10 jogos anteriores do time, com jogos
    consecutivos perdidos (c), presença recente e médias móveis — tudo conhecido antes do jogo."""
    lam3, lam10 = 0.5 ** (1 / 3), 0.5 ** (1 / 10)
    recs = []
    p = p.assign(tsa=p.fga + 0.44 * p.fta)
    rows_by = {k: v for k, v in p.groupby(["team_id", "season_label"])[["game_id", "player_id", "minutes_numeric", "tsa", "ast", "reb", "synthetic"]]}
    for key, tg in t.sort_values(["game_date", "game_id"]).groupby(["team_id", "season_label"]):
        if key not in rows_by:
            continue
        by_game = {}
        for gid, pid, mn, tsa, ast, reb, syn in rows_by[key].itertuples(index=False):
            by_game.setdefault(gid, []).append((pid, mn, tsa, ast, reb, syn))
        state = {}
        for i, gid in enumerate(tg.game_id.tolist()):
            rows = by_game.get(gid, [])
            played = {r[0] for r in rows if not r[5]}
            for pid, s in state.items():
                c = i - 1 - s[0]
                if c >= 10:
                    continue
                idx = s[1]
                recs.append((gid, key[0], pid, c, sum(k >= i - 5 for k in idx) / min(5, i), sum(k >= i - 10 for k in idx) / min(10, i),
                             s[2] / s[3], s[4] / s[7], s[5] / s[7], s[6] / s[7], pid in played, len(idx)))
            for pid, mn, tsa, ast, reb, syn in rows:
                if syn:
                    continue
                s = state.get(pid)
                if s is None:
                    s = state[pid] = [i, [], 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
                s[0] = i; s[1].append(i)
                s[2] = s[2] * lam3 + mn; s[3] = s[3] * lam3 + 1
                s[4] = s[4] * lam10 + tsa; s[5] = s[5] * lam10 + ast; s[6] = s[6] * lam10 + reb; s[7] = s[7] * lam10 + 1
    return pd.DataFrame(recs, columns=["game_id", "team_id", "player_id", "c_miss", "pres5", "pres10", "m_e3", "tsa_pg", "ast_pg", "reb_pg", "played", "n_prev"])


def pplay_table(R, train_mask):
    b = R.c_miss.clip(upper=4)
    return R[train_mask].groupby(b[train_mask]).played.mean()


def redistribution(R, pplay, oracle=False, p_override=None):
    """Variação esperada do 'bolo' de minutos/volume disponível para os demais, relativa à
    composição recente do time. P = chance de jogar (proxy por jogos perdidos) ou, no modo
    oracle, quem de fato jogou (só como teto de referência — usa informação posterior)."""
    if oracle:
        P = Pu = R.played.astype(float)
    elif pplay is not None:
        P = Pu = R.c_miss.clip(upper=4).map(pplay)
    else:                            # sem proxy: quem não tem status declarado mantém a presença recente (efeito zero)
        P, Pu = R.pres5.astype(float), R.pres10.astype(float)
    if p_override is not None:      # status declarado (fora = 0, joga = 1) prevalece
        o = p_override.reindex(R.index)
        P, Pu = o.fillna(P), o.fillna(Pu)
    key = [R.game_id, R.team_id]
    out = pd.DataFrame(index=R.index)
    s1 = (R.m_e3 * (R.pres5 - P)).groupby(key).transform("sum") - R.m_e3 * (R.pres5 - P)
    s2 = (P * R.m_e3).groupby(key).transform("sum") - P * R.m_e3 + R.m_e3
    out["redis_min"] = s1 * R.m_e3 / s2
    for c in ("tsa", "ast", "reb"):
        u = R[c + "_pg"]
        a = (u * (R.pres10 - Pu)).groupby(key).transform("sum") - u * (R.pres10 - Pu)
        b = (Pu * u).groupby(key).transform("sum") - Pu * u + u
        out["rel_" + c] = a / b.replace(0, np.nan)
    return out


def build(p, t):
    """p, t já padronizados (bdh_io.standardize). Linhas sintéticas (synthetic=True) representam
    jogos futuros e só recebem variáveis; nunca entram em nenhum histórico."""
    if "synthetic" not in p.columns:
        p = p.assign(synthetic=False)
    p = p[(p.minutes_numeric > 0) | p.synthetic].copy()
    p["pra"] = p.pts + p.reb + p.ast
    p["tsa"] = p.fga + 0.44 * p.fta
    p = p.sort_values(["player_id", "game_date", "game_id"]).reset_index(drop=True)
    gs = p.groupby(["player_id", "season_label"])
    p["prior_games"] = gs.cumcount()
    p["same_team_prev"] = p.team_id.eq(gs.team_id.shift())
    ew = lambda c, h: gs[c].transform(lambda x: x.shift().ewm(halflife=h).mean())
    roll = lambda c, n, mp, lag=1: gs[c].transform(lambda x: x.shift(lag).rolling(n, min_periods=mp).sum())
    # baseline V3 replicado
    for s in M + ["pra"]:
        p["v3_" + s] = ew(s, HL[s])
    p["v3_min"] = ew("minutes_numeric", 3)
    # minutos
    p["min_e10"] = ew("minutes_numeric", 10)
    p["min_seas"] = gs.minutes_numeric.transform(lambda x: x.shift().expanding().mean())
    p["min_last"] = gs.minutes_numeric.shift()
    m5, m10 = roll("minutes_numeric", 5, 3), roll("minutes_numeric", 10, 5, 6)
    n5 = gs.minutes_numeric.transform(lambda x: x.shift().rolling(5, min_periods=3).count())
    n10 = gs.minutes_numeric.transform(lambda x: x.shift(6).rolling(10, min_periods=5).count())
    p["min_L5"], p["min_p10"] = m5 / n5, m10 / n10
    p["regime"] = (p.min_L5 - p.min_p10)
    # volume por minuto (oportunidades) e variação recente de função
    e_min = ew("minutes_numeric", 10)
    for c in ["tsa", "fga", "fg3a", "reb", "ast", "pts", "fg3m"]:
        p["r_" + c] = ew(c, 10) / e_min
        p["rL5_" + c] = roll(c, 5, 3) / m5
        p["rP10_" + c] = roll(c, 10, 5, 6) / m10
    p["usg_e10"] = ew("usg_pct", 10)
    # eficiência regularizada (somas decaídas na carreira, encolhidas para a liga)
    gp = p.groupby("player_id")
    n = gp.cumcount() + 1
    W = (1 - LAM_CAREER ** n) / (1 - LAM_CAREER)
    for c in ["pts", "tsa", "fg3m", "fg3a"]:
        s = gp[c].transform(lambda x: x.ewm(alpha=1 - LAM_CAREER, adjust=True, ignore_na=True).mean()) * W
        p["S_" + c] = s.groupby(p.player_id).shift()
    # times
    tf = team_features(t)
    own = tf[["game_id", "team_id", "tgp", "pace_sh", "net_sh", "rest", "b2b", "lg_pace", "lg_pps", "lg_fg3"]]
    p = p.merge(own, on=["game_id", "team_id"], how="left", validate="many_to_one")
    oc = tf.drop(columns=["tgp", "lg_pace", "lg_pps", "lg_fg3", "rest"]).rename(
        columns={"team_id": "opp_team_id", "pace_sh": "opp_pace", "net_sh": "opp_net", "b2b": "opp_b2b"})
    p = p.merge(oc, on=["game_id", "opp_team_id"], how="left", validate="many_to_one")
    p["eff_pps"] = (p.S_pts.fillna(0) + K_TSA * p.lg_pps) / (p.S_tsa.fillna(0) + K_TSA)
    p["eff_fg3"] = (p.S_fg3m.fillna(0) + K_3PA * p.lg_fg3) / (p.S_fg3a.fillna(0) + K_3PA)
    p["pace_fac"] = p.opp_pace / p.lg_pace
    p["exp_margin"] = p.net_sh - p.opp_net
    p["home_c"] = p.home.fillna(0.5) - 0.5
    # funções estatísticas (múltiplas) + proxy de posição (NÃO oficial: a base não tem posição)
    r10m = roll("minutes_numeric", 10, 5)
    per36 = {c: 36 * roll(c, 10, 5) / r10m for c in ["ast", "fg3a", "reb", "fga"]}
    roles = {r: (per36[c] >= v) for r, (c, v) in ROLE_THR.items()}
    roles["alto_uso"] = p.usg_e10 >= 0.25
    roles["px_pivo"] = (per36["reb"] >= 9) & (per36["ast"] < 5)
    roles["px_armador"] = (per36["ast"] >= 5) & (per36["reb"] < 7)
    roles["px_ala"] = per36["reb"].notna() & ~roles["px_pivo"] & ~roles["px_armador"]
    for r, v in roles.items():
        p["role_" + r] = v.fillna(False)
    p["ast36"], p["reb36"], p["fg3a36"], p["fga36"] = per36["ast"], per36["reb"], per36["fg3a"], per36["fga"]
    # resíduos frente ao V3 (só entram em históricos de jogos anteriores)
    ok = (p.prior_games >= 5) & ~p.synthetic
    for s in M:
        p["res_" + s] = (p[s] - p["v3_" + s]).where(ok)
    p = _functional(p, list(roles))
    p = _pairs(p, t)
    # disponibilidade (proxy) e redistribuição
    R = roster_pass(p, t)
    p = p.merge(R[["game_id", "team_id", "player_id", "c_miss"]], on=["game_id", "team_id", "player_id"], how="left")
    p = p.copy()
    p["returning"] = (p.c_miss >= 1).astype(float)
    p["miss_clip"] = p.c_miss.clip(upper=5).fillna(0)
    return p, R


def _functional(p, roles):
    """Concessão por função: razão realizado/projetado (V3) dos jogadores de cada função contra
    cada adversário, antes do jogo, com encolhimento n/(n+k)."""
    base = p[(p.prior_games >= 5)]
    parts = []
    for r in roles:
        b = base[base["role_" + r]]
        a = b[~b.synthetic].groupby(["season_label", "opp_team_id", "game_id", "game_date"]).agg(
            n=("pts", "size"), **{"A_" + s: (s, "sum") for s in M}, **{"P_" + s: ("v3_" + s, "sum") for s in M}).reset_index()
        tgt = b[["season_label", "opp_team_id", "game_id", "game_date"]].drop_duplicates()
        a = tgt.merge(a, how="left").fillna({"n": 0, **{"A_" + s: 0 for s in M}, **{"P_" + s: 0 for s in M}})
        a = a.sort_values(["season_label", "opp_team_id", "game_date", "game_id"])
        g = a.groupby(["season_label", "opp_team_id"])
        o = a[["game_id", "opp_team_id"]].copy()
        o["cn"] = g.n.cumsum() - a.n
        for s in M:
            o["ratio_" + s] = (g["A_" + s].cumsum() - a["A_" + s]) / (g["P_" + s].cumsum() - a["P_" + s]).replace(0, np.nan)
        o["role"] = r
        parts.append(o)
    F = pd.concat(parts)
    num = {(k, s): np.zeros(len(p)) for k in FUNC_K for s in M}
    cnt = np.zeros(len(p)); nobs = np.zeros(len(p))
    for r in roles:
        f = F[F.role == r].drop(columns="role")
        j = p[["game_id", "opp_team_id"]].merge(f, on=["game_id", "opp_team_id"], how="left")
        has = p["role_" + r].to_numpy() & j.cn.notna().to_numpy()
        cnt += has; nobs += np.where(has, j.cn.fillna(0), 0)
        for s in M:
            dev = (j["ratio_" + s] - 1).fillna(0).to_numpy()
            for k in FUNC_K:
                w = 1.0 if k == 0 else (j.cn / (j.cn + k)).fillna(0).to_numpy()
                num[(k, s)] += np.where(has, dev * w, 0)
    extra = {f"func{k}_{s}": np.where(cnt > 0, v / np.maximum(cnt, 1), 0.0) for (k, s), v in num.items()}
    extra["func_obs"] = np.where(cnt > 0, nobs / np.maximum(cnt, 1), 0.0)
    return pd.concat([p, pd.DataFrame(extra, index=p.index)], axis=1)


def _pairs(p, t):
    """Similaridade de adversários por métrica e confronto direto contextualizado."""
    zc = {}
    first = sorted(p.season_label.unique())[0]
    ref = p[(p.season_label == first) & (p.tgp >= 10)]
    for s, cols in SIM_COLS.items():
        z = np.column_stack([(p["rate_" + c] - ref["rate_" + c].mean()) / ref["rate_" + c].std() for c in cols])
        zc[s] = z
    # escalações por jogo e elenco recente (5 jogos anteriores) de cada time
    real = p[~p.synthetic]
    lineup = {k: dict(zip(v.player_id, v.minutes_numeric)) for k, v in real.groupby(["game_id", "team_id"])}
    recent = {}
    for (tid, season), tg in t.sort_values(["game_date", "game_id"]).groupby(["team_id", "season_label"]):
        gids = tg.game_id.tolist()
        for i, gid in enumerate(gids):
            s = set()
            for g in gids[max(0, i - 5):i]:
                s |= set(lineup.get((g, tid), ()))
            recent[(gid, tid)] = s
    n = len(p)
    out = {k: np.zeros((n, 4)) for k in ("sim", "h2h", "h2hn")}
    out_n = np.zeros(n); out_w = np.zeros(n); out_sw = np.zeros(n)
    days = (p.game_date - pd.Timestamp("2000-01-01")).dt.days.to_numpy()
    seas = p.season_label.map({s: i for i, s in enumerate(sorted(p.season_label.unique()))}).to_numpy()
    opp, team, gid = p.opp_team_id.to_numpy(), p.team_id.to_numpy(), p.game_id.to_numpy()
    mins, v3m = p.minutes_numeric.to_numpy(), p.v3_min.to_numpy()
    res = np.column_stack([p["res_" + s].to_numpy() for s in M])
    bounds = np.flatnonzero(np.r_[True, p.player_id.to_numpy()[1:] != p.player_id.to_numpy()[:-1], True])
    for a, b in zip(bounds[:-1], bounds[1:]):
        if b - a < 2:
            continue
        sl = slice(a, b)
        dd = days[sl][:, None] - days[sl][None, :]
        past = dd > 0
        rec = np.where(past, 0.5 ** (np.maximum(dd, 0) / 365.0), 0.0)
        same = opp[sl][:, None] == opp[sl][None, :]
        near = (seas[sl][:, None] - seas[sl][None, :]) <= 1
        ctx = np.where(team[sl][:, None] == team[sl][None, :], 1.0, 0.5)
        md = np.abs(mins[sl][None, :] - v3m[sl][:, None])
        ctx = ctx * np.exp(-np.nan_to_num(md, nan=0.0) / 10.0)
        hp = past & same
        ov = np.ones_like(ctx)
        for i, k in zip(*np.nonzero(hp)):
            lu = lineup.get((gid[a + k], opp[a + k]))
            ro = recent.get((gid[a + i], opp[a + i]))
            if lu and ro:
                tot = sum(lu.values())
                ov[i, k] = sum(m for q, m in lu.items() if q in ro) / tot if tot > 0 else 1.0
        cnt = hp.sum(1)
        out_n[sl] = cnt
        for j, s in enumerate(M):
            z = zc[s][sl]
            d2 = ((z[:, None, :] - z[None, :, :]) ** 2).sum(-1)
            r = res[sl, j]
            valid = ~np.isnan(r)
            r0 = np.nan_to_num(r)
            w = np.where(past & ~same & near & valid[None, :] & ~np.isnan(d2), np.exp(-np.nan_to_num(d2) / (2 * SIM_H ** 2)) * rec, 0.0)
            out["sim"][sl, j] = (w * r0[None, :]).sum(1) / (w.sum(1) + K_SIM)
            if j == 0:
                out_sw[sl] = w.sum(1)
            wh = np.where(hp & valid[None, :], rec * ctx * ov * np.exp(-np.nan_to_num(d2) / 2.0), 0.0)
            out["h2h"][sl, j] = (wh * r0[None, :]).sum(1) / (wh.sum(1) + K_H2H)
            wn = (hp & valid[None, :]).astype(float)
            out["h2hn"][sl, j] = (wn * r0[None, :]).sum(1) / (wn.sum(1) + K_H2H)
            if j == 0:
                out_w[sl] = wh.sum(1)
    extra = {f"{k}_{s}": v[:, j] for k, v in out.items() for j, s in enumerate(M)}
    extra.update(h2h_n=out_n, h2h_w=out_w, sim_w=out_sw)
    return pd.concat([p, pd.DataFrame(extra, index=p.index)], axis=1)
