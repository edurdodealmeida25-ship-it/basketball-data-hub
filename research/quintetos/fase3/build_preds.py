"""Fase 3 — previsões C0/C1/C1-aditivo e referências R1–R4 por jogador-jogo, só com jogos anteriores (PREREGISTRO_FASE3.md).
Também acumula as medidas do Q4 (split-half por dupla). Nada é ajustado aqui: os parâmetros vêm de params_fase3.json.

Uso: python build_preds.py --hist base|S5|S6 --out out
  base = histórico de stints só de times-jogo íntegros e sem garbage
  S5   = histórico com os períodos válidos dos times-jogo excluídos (validade por stint)
  S6   = histórico com garbage time
"""
import argparse, json, sys
from collections import defaultdict, deque
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
Q = HERE.parent
P3 = json.loads((HERE / "params_fase3.json").read_text())
K = float(P3["eb_k_min"])
ST = ["fga", "fg3a", "fta", "pts", "ast", "reb", "oreb", "dreb"]       # estatísticas previstas
PS = ["fga", "fg3a", "fta", "pts", "ast", "oreb", "dreb", "tov"]       # colunas do player_stint
Q4S = ["fga", "usg", "ast", "reb"]
CK = P3["companheiros_chave"]


def load(sn):
    D, R = Q / "data", Q / "out" / "rec"
    games = pd.read_csv(D / f"games_{sn}.csv", dtype={"game_id": str, "home_id": str, "away_id": str})
    box = pd.read_csv(D / f"box_{sn}.csv.gz", dtype={"game_id": str, "team_id": str, "athlete": str},
                      usecols=["game_id", "team_id", "athlete", "name", "starter", "dnp"])
    box = box.dropna(subset=["athlete", "team_id"]).copy()
    box["starter"] = box.starter.astype(str) == "True"
    stn = pd.read_csv(R / f"stints_{sn}.csv.gz", dtype={"game_id": str, "home5": str, "away5": str})
    tp = pd.read_csv(R / f"team_periods_{sn}.csv", dtype={"game_id": str, "team_id": str})
    gs = pd.read_csv(R / f"game_summary_{sn}.csv", dtype={"game_id": str})
    ps = pd.read_csv(HERE / "data" / f"player_stint_{sn}.csv.gz", dtype={"game_id": str, "athlete": str})
    nba = pd.read_csv(HERE / "data" / f"nba_{sn}.csv.gz", dtype={"espn_game_id": str, "athlete": str, "nba_game_id": str})
    return games, box, stn, tp, gs, ps, nba


def exclusions(sn, games, tp, gs):
    j = gs.merge(games[["game_id", "home_final", "away_final"]], on="game_id")
    bad = j[(j.pts_pbp_h != j.home_final) | (j.pts_pbp_a != j.away_final) | (j.ptsv_h != j.home_final) | (j.ptsv_a != j.away_final)]
    bad_games = set(bad.game_id)
    if sn == "2023-24":
        assert bad_games == set(P3["excluir_2023_24_pontos"]), sorted(bad_games)
    tgv = tp.groupby(["game_id", "team_id"]).valid.min()
    return bad_games, {k: int(v) for k, v in tgv.items()}


def garbage(stn):
    stn = stn.sort_values(["game_id", "period", "stint"]).copy()
    d = stn.ptsv_h - stn.ptsv_a
    stn["m0"] = d.groupby(stn.game_id).cumsum() - d
    L = np.where(stn.period <= 4, 720.0, 300.0)
    rem = L - stn.start.to_numpy(float)
    m = stn.m0.abs().to_numpy()
    g = np.zeros(len(stn), bool)
    for lo, hi, thr in P3["garbage"]["faixas"]:
        g |= (rem >= lo) & (rem <= hi if hi == 720 else rem < hi) & (m >= thr)
    stn["garbage"] = (stn.period >= P3["garbage"]["periodo_min"]).to_numpy() & g
    return stn


PREV = {}


def season(sn, hist, out):
    games, box, stn, tp, gs, ps, nba = load(sn)
    bad_games, tgv = exclusions(sn, games, tp, gs)
    stn = garbage(stn)
    games = games[games.game_id.isin(set(nba.espn_game_id.dropna()))].copy()   # universo = calendário NBA
    games = games.sort_values(["date", "game_id"])
    # box NBA por (jogo ESPN, atleta)
    nba = nba[nba.athlete.notna() & nba.espn_game_id.notna()].copy()
    nba["reb"] = nba.oreb + nba.dreb
    # taxa R1 (temporada até o jogo anterior, por jogador, qualquer time) — mesma definição do E1
    nba["game_date"] = pd.to_datetime(nba.game_date)
    nba = nba.sort_values(["player_id", "game_date", "nba_game_id"])
    g = nba.groupby("player_id")
    cm = g["min"].transform(lambda x: x.shift().fillna(0).cumsum())
    for s in ST:
        nba["r1_" + s] = (g[s].transform(lambda x: x.shift().fillna(0).cumsum()) / cm).where(cm > 0)
    nba["cmin"] = cm
    # âncora do C0: taxa da temporada anterior do jogador (>= 300 min) ou média da liga até o dia anterior
    day = nba.groupby("game_date")[ST + ["min"]].sum().sort_index()
    lg = (day.cumsum() - day)
    for s in ST:
        nba["lg_" + s] = nba.game_date.map((lg[s] / lg["min"]).where(lg["min"] > 0))
        pv = PREV.get(s, {})
        nba["prev_" + s] = nba.player_id.map(pv)
        nba["anc_" + s] = nba["prev_" + s].fillna(nba["lg_" + s]).fillna(nba["r1_" + s])
    NB = {(r.espn_game_id, r.athlete): r for r in nba.itertuples(index=False)}
    team_of = dict(zip(zip(box.game_id, box.athlete), box.team_id))
    name_of = dict(zip(box.athlete, box.name))
    starters = box[box.starter & ~box.dnp.astype(str).eq("True")].groupby(["game_id", "team_id"]).athlete.apply(lambda x: tuple(sorted(x))).to_dict()
    # índices de stint por jogo
    psd = defaultdict(dict)
    for r in ps.itertuples(index=False):
        psd[(r.game_id, r.period, r.stint)][r.athlete] = r
    stg = dict(tuple(stn.groupby("game_id")))
    # índice por time-temporada
    roster = defaultdict(set)
    for (gid, a), t in team_of.items():
        roster[t].add(a)
    rows, q4rows, roles = [], [], []
    for team in sorted(roster):
        idx = {a: n for n, a in enumerate(sorted(roster[team]))}
        N = len(idx)
        T = {s: np.zeros((N, N, N)) for s in ST + ["sec"]}
        QAB, QA, QT = np.zeros((N, N, N)), np.zeros((N, N, N)), np.zeros((N, N, N))
        AW, AT = np.zeros((N, N)), np.zeros((N, N))
        H1 = {s: np.zeros(N) for s in ST + ["min"]}
        H2 = {s: np.zeros((N, N)) for s in ST + ["min"]}
        H3 = {s: np.zeros((N, N, N)) for s in ST + ["min"]}
        UN = {s: np.zeros(N) for s in ST}; UD = {s: np.zeros(N) for s in ST}
        V = {s: 0.0 for s in ST}; VMIN = 0.0
        TOT = {s: np.zeros(N) for s in ST + ["min", "usg"]}; NG = np.zeros(N)
        FIVE = defaultdict(lambda: {s: np.zeros(N) for s in ST + ["min"]})
        W4 = [{q: [np.zeros((N, N)), np.zeros((N, N)), np.zeros(N), np.zeros(N)] for q in Q4S} for _ in (0, 1)]
        WS = [[np.zeros((N, N)), np.zeros(N)] for _ in (0, 1)]
        hist_played = []; prev_played = None; prev_five = None; ninc = 0
        tg = games[(games.home_id == team) | (games.away_id == team)]
        for gr in tg.itertuples(index=False):
            gid = gr.game_id
            side = "h" if gr.home_id == team else "a"
            osd = "a" if side == "h" else "h"
            tg_ok = tgv.get((gid, team), 0) == 1 and gid not in bad_games
            # box do jogo
            ym = {s: np.zeros(N) for s in ST + ["min"]}
            for a, n in idx.items():
                r = NB.get((gid, a))
                if r is not None and r.min > 0 and team_of.get((gid, a)) == team:
                    for s in ST:
                        ym[s][n] = getattr(r, s)
                    ym["min"][n] = r.min
            played = (ym["min"] > 0).astype(float)
            five = starters.get((gid, team))
            # ---------- previsões (antes de atualizar)
            for a, n in idx.items():
                r = NB.get((gid, a))
                if r is None or not (r.min > 0) or r.elig != 1 or pd.isna(r.e1_min) or team_of.get((gid, a)) != team:
                    continue
                rec = dict(season=sn, date=gr.date, game_id=gid, team=team, athlete=a, player_id=r.player_id,
                           name=name_of.get(a), tg_ok=int(tg_ok), min=r.min, e1_min=r.e1_min, v3_min=r.v3_min, dst=r.dst,
                           st=r.st, prior_min_team=TOT["min"][n], hist_sec=T["sec"][n, n, n])
                for s in ST:
                    rec["y_" + s] = getattr(r, s)
                for s in ("pts", "reb", "ast"):
                    rec["r0_" + s] = getattr(r, "v71_" + s)
                # papéis antes do jogo (perfis)
                okp = (NG >= CK["min_jogos"]) & (TOT["min"] >= CK["min_minutos"])
                for nm_, st_ in (("ast", "ast"), ("usg", "usg"), ("reb", "reb")):
                    v = np.where(okp, TOT[st_], -1)
                    order = np.argsort(-v, kind="stable")
                    rk = int(np.where(order == n)[0][0]) + 1 if okp[n] else 99
                    rec["rank_" + nm_] = rk
                for s in ST:
                    r1 = getattr(r, "r1_" + s)
                    rec["r1rate_" + s] = r1
                    if pd.isna(r1):
                        continue
                    # base de C0: taxa geral nos stints, encolhida para a temporada anterior (ou para R1)
                    prior = getattr(r, "anc_" + s)
                    secm = T["sec"][n, n, n] / 60
                    ri = (T[s][n, n, n] + K * prior) / (secm + K)
                    rec["c0_" + s] = ri
                    # companheiros-chave
                    cand = [(TOT[s][j], j) for a2, j in idx.items() if j != n and NG[j] >= CK["min_jogos"] and TOT["min"][j] >= CK["min_minutos"]]
                    cand.sort(key=lambda x: (-x[0], x[1]))
                    keys = [j for _, j in cand[:CK["n"]]]
                    if s in ("fga", "ast", "reb"):
                        rec[f"keys_{s}"] = "|".join(str(next(a2 for a2, jj in idx.items() if jj == j)) for j in keys)
                        mine = [lp for lp in hist_played if lp[n]][-5:]
                        exp = [sum(lp[j] for lp in mine) >= 3 if len(mine) >= 3 else None for j in keys]
                        rec[f"mudou_{s}"] = int(any(e is not None and bool(played[j]) != e for e, j in zip(exp, keys)))
                        rec[f"nkeys_{s}"] = len(keys)
                    for lay, av in (("R", played), ("P", prev_played)):
                        if av is None:
                            continue
                        c1, c1a, r2, fb = rates(T, QAB, QA, QT, AW, AT, H1, H2, H3, s, n, keys, av, ri, r1)
                        rec[f"c1{lay}_{s}"] = c1; rec[f"c1a{lay}_{s}"] = c1a; rec[f"r2{lay}_{s}"] = r2
                        if lay == "R":
                            rec[f"fb_{s}"] = fb
                            if s in ("fga", "ast", "reb"):
                                rec[f"avail_{s}"] = "".join(str(int(av[j])) for j in keys)
                    # R3: mesmo quinteto inicial
                    for lay, fv in (("R", five), ("P", prev_five)):
                        if fv is None:
                            continue
                        F = FIVE.get(fv)
                        yv, mv = (F[s][n], F["min"][n]) if F is not None else (0.0, 0.0)
                        rec[f"r3{lay}_{s}"] = (yv + K * r1) / (mv + K)
                        if lay == "R" and s == "pts":
                            rec["r3_min_mesmo5"] = mv
                    # R4: fatia × volume por minuto do time
                    rec["r4_" + s] = (UN[s][n] / UD[s][n]) * (V[s] / VMIN) if UD[s][n] > 0 and VMIN > 0 else r1
                rec["prev_ok"] = int(prev_played is not None)
                rows.append(rec)
            # ---------- atualização (depois do jogo)
            # box: R2/R3, totais, histórico de presença
            for s in ST + ["min"]:
                H1[s] += ym[s]
                H2[s] += ym[s][:, None] * played[None, :]
                H3[s] += ym[s][:, None, None] * played[None, :, None] * played[None, None, :]
                TOT[s] += ym[s]
                if five is not None:
                    FIVE[five][s] += ym[s]
            TOT["usg"] += ym["fga"] + 0.44 * ym["fta"]  # tov somado abaixo pelo box (tov não está em ST)
            for a, n in idx.items():
                r = NB.get((gid, a))
                if r is not None and r.min > 0 and team_of.get((gid, a)) == team:
                    TOT["usg"][n] += r.tov
            NG += played
            hist_played.append(played.copy()); prev_played = played.copy(); prev_five = five
            # stints: histórico (C0/C1/R4) e Q4
            S = stg.get(gid)
            if S is None:
                continue
            use_tg = tg_ok or hist == "S5"
            if not use_tg:
                continue
            sel = S[(S.valid == 1)] if hist == "S5" else S
            if hist != "S6":
                sel = sel[~sel.garbage]
            if not len(sel):
                continue
            nt = len(sel)
            o = np.zeros((nt, N)); X = {c: np.zeros((nt, N)) for c in PS}
            dur = sel.dur.to_numpy(float)
            col5 = "home5" if side == "h" else "away5"
            for t_, (per, sti, on) in enumerate(zip(sel.period, sel.stint, sel[col5])):
                for a in str(on).split("-"):
                    if a in idx:
                        o[t_, idx[a]] = 1
                for a, pr in psd.get((gid, per, sti), {}).items():
                    if a in idx:
                        for c in PS:
                            X[c][t_, idx[a]] = getattr(pr, c)
            for c in PS:
                X[c] *= o
            X["reb"] = X["oreb"] + X["dreb"]
            X["sec"] = dur[:, None] * o
            tm = lambda c, sd: sel[f"{c}_{sd}"].to_numpy(float)
            team_s = dict(fga=tm("fga", side) - tm("heave_regra", side), fg3a=tm("fg3a", side) - tm("heave_regra", side),
                          fta=tm("fta", side), pts=tm("ptsv", side), ast=tm("ast", side), oreb=tm("oreb", side), dreb=tm("dreb", side))
            team_s["reb"] = team_s["oreb"] + team_s["dreb"]
            for s in ST + ["sec"]:
                T_g = np.einsum("ti,tj,tk->ijk", X[s], o, o)
                T[s] += T_g
                if s == "sec":
                    P3m = played[:, None, None] * played[None, :, None] * played[None, None, :]
                    D = np.einsum("ijj->ij", T_g); dg = np.einsum("iii->i", T_g)
                    QAB += T_g * P3m; QA += D[:, :, None] * P3m; QT += dg[:, None, None] * P3m
                    AW += D * played[:, None] * played[None, :]; AT += dg[:, None] * played[:, None] * played[None, :]
            for s in ST:
                UN[s] += X[s].sum(0); UD[s] += (team_s[s][:, None] * o).sum(0); V[s] += team_s[s].sum()
            VMIN += dur.sum() / 60
            # Q4 (metades pela paridade dos jogos íntegros do time)
            h = ninc % 2; ninc += 1
            usg_p = X["fga"] + 0.44 * X["fta"] + X["tov"]
            usg_t = team_s["fga"] + 0.44 * team_s["fta"] + tm("tov", side)
            reb_t = sum(tm(c, sd) for c in ("oreb", "dreb", "oreb_team", "dreb_team") for sd in (side, osd))
            for q, xp, tt in (("fga", X["fga"], team_s["fga"]), ("usg", usg_p, usg_t), ("ast", X["ast"], team_s["ast"]), ("reb", X["reb"], reb_t)):
                W4[h][q][0] += xp.T @ o; W4[h][q][1] += (o * tt[:, None]).T @ o; W4[h][q][2] += xp.sum(0); W4[h][q][3] += (o * tt[:, None]).sum(0)
            WS[h][0] += X["sec"].T @ o; WS[h][1] += X["sec"].sum(0)
        # fim da temporada do time: Q4
        inv = {n: a for a, n in idx.items()}
        for n in range(N):
            tot_s = WS[0][1][n] + WS[1][1][n]
            rr = dict(season=sn, team=team, athlete=inv[n], sec=tot_s)
            for q in Q4S:
                d = W4[0][q][3][n] + W4[1][q][3][n]
                rr["share_" + q] = (W4[0][q][2][n] + W4[1][q][2][n]) / d if d > 0 else np.nan
            roles.append(rr)
            for j in range(N):
                if j == n:
                    continue
                for h in (0, 1):
                    sw = WS[h][0][n, j]; so = WS[h][1][n] - sw
                    if sw <= 0 or so <= 0:
                        continue
                    rq = dict(season=sn, team=team, i=inv[n], j=inv[j], half=h, sec_with=sw, sec_without=so)
                    for q in Q4S:
                        nw, dw, nt_, dt_ = W4[h][q][0][n, j], W4[h][q][1][n, j], W4[h][q][2][n], W4[h][q][3][n]
                        rq["d_" + q] = (nw / dw if dw > 0 else np.nan) - ((nt_ - nw) / (dt_ - dw) if dt_ - dw > 0 else np.nan)
                    q4rows.append(rq)
        print(sn, team, N, len(rows), flush=True)
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(out / f"preds_{hist}_{sn}.csv.gz", index=False, float_format="%.6g", compression={"method": "gzip", "mtime": 0})
    if hist == "base":
        pd.DataFrame(q4rows).to_csv(out / f"q4_{sn}.csv.gz", index=False, float_format="%.6g", compression={"method": "gzip", "mtime": 0})
        pd.DataFrame(roles).to_csv(out / f"papeis_{sn}.csv", index=False, float_format="%.6g")
        ex = sorted(bad_games)
        (out / f"exclusoes_{sn}.json").write_text(json.dumps(dict(jogos_placar=ex, times_jogo_invalidos=sorted(f"{g}:{t}" for (g, t), v in tgv.items() if v == 0)), indent=1))


def rates(T, QAB, QA, QT, AW, AT, H1, H2, H3, s, n, keys, av, ri, r1):
    """C1 (células conjuntas), C1 aditivo e R2 (com/sem por jogo) para a disponibilidade `av` dos companheiros-chave."""
    sec = T["sec"]; X = T[s]
    sh = lambda y, m, base: (y + K * base) / (m / 60 + K)      # m em segundos
    shb = lambda y, m, base: (y + K * base) / (m + K)          # m em minutos
    if not keys:
        return ri, ri, r1, "sem_chave"
    if len(keys) == 1:
        a = keys[0]
        rw, ro = sh(X[n, a, a], sec[n, a, a], ri), sh(X[n, n, n] - X[n, a, a], sec[n, n, n] - sec[n, a, a], ri)
        f = AW[n, a] / AT[n, a] if AT[n, a] / 60 >= P3["sobreposicao"]["min_minutos_conjunta"] else (sec[n, a, a] / sec[n, n, n] if sec[n, n, n] > 0 else 0.5)
        c1 = f * rw + (1 - f) * ro if av[a] else ro
        y1, m1 = H2[s][n, a], H2["min"][n, a]
        r2 = shb(y1, m1, r1) if av[a] else shb(H1[s][n] - y1, H1["min"][n] - m1, r1)
        return c1, c1, r2, "uma_chave"
    a, b = keys
    # células de stint (conjuntas)
    c = {"11": (X[n, a, b], sec[n, a, b]), "10": (X[n, a, a] - X[n, a, b], sec[n, a, a] - sec[n, a, b]),
         "01": (X[n, b, b] - X[n, a, b], sec[n, b, b] - sec[n, a, b]),
         "00": (X[n, n, n] - X[n, a, a] - X[n, b, b] + X[n, a, b], sec[n, n, n] - sec[n, a, a] - sec[n, b, b] + sec[n, a, b])}
    r = {k: sh(max(y, 0.0), max(m, 0.0), ri) for k, (y, m) in c.items()}
    mjm = P3["sobreposicao"]["min_minutos_conjunta"]
    fa = AW[n, a] / AT[n, a] if AT[n, a] / 60 >= mjm else (sec[n, a, a] / sec[n, n, n] if sec[n, n, n] > 0 else 0.5)
    fb_ = AW[n, b] / AT[n, b] if AT[n, b] / 60 >= mjm else (sec[n, b, b] / sec[n, n, n] if sec[n, n, n] > 0 else 0.5)
    fb = "ok"
    if av[a] and av[b]:
        if QT[n, a, b] / 60 >= mjm:
            w11 = QAB[n, a, b] / QT[n, a, b]; w1x = QA[n, a, b] / QT[n, a, b]; wx1 = QA[n, b, a] / QT[n, a, b]
        else:
            w1x, wx1 = fa, fb_; w11 = fa * fb_; fb = "produto_marginais"
        w = {"11": w11, "10": w1x - w11, "01": wx1 - w11, "00": 1 - w1x - wx1 + w11}
    elif av[a]:
        w = {"10": fa, "00": 1 - fa}
    elif av[b]:
        w = {"01": fb_, "00": 1 - fb_}
    else:
        w = {"00": 1.0}
    w = {k: max(v, 0.0) for k, v in w.items()}
    sw = sum(w.values()) or 1.0
    c1 = sum(r[k] * v for k, v in w.items()) / sw
    # aditivo: soma dos efeitos marginais
    eff = 0.0
    for x, f in ((a, fa), (b, fb_)):
        rw = sh(X[n, x, x], sec[n, x, x], ri); ro = sh(X[n, n, n] - X[n, x, x], sec[n, n, n] - sec[n, x, x], ri)
        eff += (f * rw + (1 - f) * ro if av[x] else ro) - ri
    c1a = max(ri + eff, 0.0)
    # R2: células de jogo inteiro
    y11, m11 = H3[s][n, a, b], H3["min"][n, a, b]
    ya, ma, yb, mb = H2[s][n, a], H2["min"][n, a], H2[s][n, b], H2["min"][n, b]
    yt, mt = H1[s][n], H1["min"][n]
    cell = {(1, 1): (y11, m11), (1, 0): (ya - y11, ma - m11), (0, 1): (yb - y11, mb - m11), (0, 0): (yt - ya - yb + y11, mt - ma - mb + m11)}
    yv, mv = cell[(int(av[a]), int(av[b]))]
    r2 = shb(max(yv, 0.0), max(mv, 0.0), r1)
    return c1, c1a, r2, fb


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--hist", default="base", choices=["base", "S5", "S6"]); ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--seasons", default="2023-24,2024-25,2025-26,2026-27")
    z = ap.parse_args()
    allsn = ["2023-24", "2024-25", "2025-26", "2026-27"]
    for sn in z.seasons.split(","):
        i = allsn.index(sn)
        PREV.clear()
        if i > 0:
            pv = pd.read_csv(HERE / "data" / f"nba_{allsn[i-1]}.csv.gz", usecols=["player_id", "min"] + [c for c in ST if c != "reb"])
            pv["reb"] = pv.oreb + pv.dreb
            t = pv.groupby("player_id").sum()
            t = t[t["min"] >= 300]
            for s_ in ST:
                PREV[s_] = (t[s_] / t["min"]).to_dict()
        season(sn, z.hist, z.out)
