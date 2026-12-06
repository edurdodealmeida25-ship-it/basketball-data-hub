"""E1c (pedido do Eduardo, 06/12/2026, depois do E1 corrigido) — só pesquisa; não toca na sombra, nos motores nem na operação.

A. Auditoria do cruzamento com o mercado: casamento por nome + time + data, duplicidades, identificadores individuais,
   devoluções (push), IC das diferenças de Brier e log-loss com reamostragem por jogador, por partida e por rodada.
B. V7.1 reconstruído no retrospectivo × V7.1 originalmente registrado (ledger da operação).
C. Amostra mínima específica para promovidos (erro de pontos e Brier contra a casa).
D. E3 — perfil de rotação condicionado à titularidade: minutos habituais como titular e como reserva, frequência,
   continuidade, vagas no quinteto. Só históricos anteriores ao jogo. Benefício incremental sobre o E1 (titularidade).
E. Exemplo real para o painel experimental (dia com escalação gravada e caixa disponível).

Períodos: DESENV 2023-25 ajusta; VALID = 2025-26 de 01/02 em diante; EXPLORADA = 2026-27 (já consultada).
"""
import argparse
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for q in (ROOT, HERE, HERE.parent / "e1b", ROOT / "ops", HERE.parent / "e1b" / "vendor"):
    sys.path.insert(0, str(q))
from challengers import bdh_io, features as ft, model as md  # noqa: E402
import lib as L  # noqa: E402
import e1b as B  # noqa: E402

M = md.M
W = B.W
OUT = {}
TEAM_FIX = {"LOS_ANGELES_CLIPPERS_NBA": "LA_CLIPPERS_NBA"}


def log(*a):
    print(*a, flush=True)


def build(z):
    p = bdh_io.standardize(bdh_io.read_any(z.players), "players")
    t = bdh_io.standardize(bdh_io.read_any(z.teams), "teams")
    F, R = ft.build(p, t)
    key = ["game_id", "team_id", "player_id"]
    F = F.merge(pd.concat([R[key], ft.redistribution(R, None, oracle=True).add_suffix("_or")], axis=1), on=key, how="left")
    D, _ = B.declared_out(z.injury, R, t)
    F = F.merge(D, on=key, how="left")
    for c in ("redis_min", "rel_tsa", "rel_ast", "rel_reb"):
        F[c] = 0.0
    F = md.prep(F)
    F["redis_min_decl"] = F.redis_min_decl.fillna(0.0)
    F["game_date"] = pd.to_datetime(F.game_date).dt.normalize()
    box = p.copy(); box["team_id"], box["player_id"] = box.team_id.astype("int64"), box.player_id.astype("int64")
    S, _ = B.load_starters(z.starters, z.recent, box)
    F = F.merge(S, on=["game_date", "team_id", "player_id"], how="left")
    F["st"] = F.starter.map({True: 1.0, False: 0.0})
    F = F.sort_values(["player_id", "game_date", "game_id"]).reset_index(drop=True)
    g = F.groupby(["player_id", "season_label"])
    F["st_L5"] = g.st.transform(lambda x: x.shift().rolling(W["janela"], min_periods=W["minp"]).mean())
    F["st_last"] = g.st.shift()
    F["st_rec"] = F.st_L5.fillna(F.st_last)
    # E3: histórico por papel, só jogos anteriores da temporada
    mn = F.minutes_numeric
    for nm, mask in (("st", F.st == 1), ("bn", F.st == 0)):
        F["_m"] = mn.where(mask, 0.0); F["_n"] = mask.astype(float)
        gg = F.groupby(["player_id", "season_label"])
        F["sum_" + nm] = gg._m.transform(lambda x: x.shift().cumsum()).fillna(0)
        F["n_" + nm] = gg._n.transform(lambda x: x.shift().cumsum()).fillna(0)
    F["freq_st"] = F.n_st / (F.n_st + F.n_bn).replace(0, np.nan)
    # sequência de titularidades seguidas antes do jogo
    def streak(x):
        out, c = [], 0
        for v in x.shift().fillna(0).to_numpy():
            c = c + 1 if v == 1 else 0
            out.append(c)
        return pd.Series(out, index=x.index)
    F["seq_st"] = g.st.transform(streak)
    # temporada anterior: média de minutos como titular e como reserva
    ag = F.assign(a=(F.st == 1), b=(F.st == 0)).groupby(["player_id", "season_label"]).apply(
        lambda x: pd.Series(dict(pm_st=x.loc[x.a, "minutes_numeric"].mean() if x.a.sum() >= 5 else np.nan,
                                 pm_bn=x.loc[x.b, "minutes_numeric"].mean() if x.b.sum() >= 5 else np.nan)), include_groups=False).reset_index()
    seas = sorted(F.season_label.unique())
    nxt = {s: seas[i + 1] for i, s in enumerate(seas[:-1])}
    ag["season_label"] = ag.season_label.map(nxt)
    F = F.merge(ag.dropna(subset=["season_label"]), on=["player_id", "season_label"], how="left")
    # vagas no quinteto: titulares habituais do time (st_rec >= 0,6) que não começam hoje (ausentes ou no banco)
    us = F[F.st_rec >= 0.6].groupby(["game_id", "team_id"]).agg(us_play=("st", "size"), us_start=("st", "sum")).reset_index()
    F = F.merge(us, on=["game_id", "team_id"], how="left")
    F["novos_no_quinteto"] = (5 - F.us_start.fillna(5)).clip(0, 5)      # titulares de hoje que não eram habituais
    elig = (F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna() & (F.minutes_numeric > 0) & F.st.notna()
    E = F[elig].reset_index(drop=True)
    E["st_rec"] = E.st_rec.fillna(E.st)
    E["dst"] = E.st - E.st_rec
    E["big"] = (E.v3_min >= W["big"]).astype(float)
    E["big_dst"], E["sm_dst"] = E.big * E.dst, (1 - E.big) * E.dst
    E["grupo"] = L.role_group(E.st, E.dst, W["thr"])
    E["prom"] = (E.grupo == "promovido").astype(float); E["dem"] = (E.grupo == "rebaixado").astype(float)
    return p, F, E


def masks(E):
    sl = E.season_label.to_numpy()
    feb = (E.game_date >= "2026-02-01").to_numpy()
    dev, exp_ = np.isin(sl, ["2023-24", "2024-25"]), sl == "2026-27"
    v_all = sl == "2025-26"
    return dev, v_all & ~feb, v_all & feb, exp_, v_all


# ------------------------------------------------------------------ D. perfil de rotação
def e3(E, out):
    dev, ajd, val, exp_, v_all = masks(E)
    y = E.minutes_numeric.to_numpy(float)
    dates = E.game_date.to_numpy()
    k = 2.0
    role_sum = np.where(E.st == 1, E.sum_st, E.sum_bn); role_n = np.where(E.st == 1, E.n_st, E.n_bn)
    role_mean = role_sum / np.where(role_n > 0, role_n, np.nan)
    E["gap_role"] = np.nan_to_num((role_n / (role_n + k)) * (role_mean - E.v3_min.to_numpy()))
    prev = np.where(E.st == 1, E.pm_st, E.pm_bn)
    E["gap_prev"] = np.nan_to_num(prev - E.v3_min.to_numpy()) * (role_n < 5)
    E["has_prev"] = (np.isfinite(prev) & (role_n < 5)).astype(float)
    E["prom_freq"] = E.prom * E.freq_st.fillna(0)
    E["prom_vagas"] = E.prom * E.novos_no_quinteto
    E["prom_seq0"] = E.prom * (E.seq_st == 0)
    E["dem_freq"] = E.dem * E.freq_st.fillna(0)
    E["sexto"] = ((E.st == 0) & (E.v3_min >= 26)).astype(float)
    TIT = ["v3_min", "big_dst", "sm_dst", "dst"]
    SPEC = {"E1 (titularidade)": TIT,
            "E3a: + minutos habituais no papel de hoje": TIT + ["gap_role"],
            "E3b: + temporada anterior no papel": TIT + ["gap_role", "gap_prev", "has_prev"],
            "E3c: + frequência, continuidade e vagas": TIT + ["gap_role", "gap_prev", "has_prev", "prom_freq", "prom_vagas", "prom_seq0", "dem_freq", "sexto"],
            "Só minutos habituais no papel (sem dst)": ["v3_min", "gap_role"]}
    mins = {"V3": E.v3_min.to_numpy(float)}
    coefs = {}
    for name, cols in SPEC.items():
        m = md.fit_lin(E[cols].to_numpy(float)[dev], y[dev])
        mins[name] = np.clip(md.pred_lin(m, E[cols].to_numpy(float)), 0, 48)
        coefs[name] = dict(zip(cols, [float(b / s) for b, s in zip(m["b"], m["sd"])]))
    OUT["e3_coef"] = coefs
    # referência simples: média regularizada no papel de hoje, sem modelo
    mins["Simples: média regularizada no papel"] = np.clip(E.v3_min.to_numpy() + E.gap_role.to_numpy(), 0, 48)
    rows = []
    regimes = {"VALID": (dev, val), "EXPLORADA": (dev | v_all, exp_)}
    prod = {}
    for reg, (fitm, tgt) in regimes.items():
        for nm in ("V3", "E1 (titularidade)", "E3a: + minutos habituais no papel de hoje", "E3c: + frequência, continuidade e vagas"):
            prod[(reg, nm)] = B.prod_models(E, "pts", mins[nm], mins[nm], fitm)[0]
    segs = {"todos": np.ones(len(E), bool), **{g: (E.grupo == g).to_numpy() for g in L.GROUPS},
            "promovido com histórico de titular (≥3 jogos)": ((E.grupo == "promovido") & (E.n_st >= 3)).to_numpy(),
            "promovido sem histórico de titular": ((E.grupo == "promovido") & (E.n_st < 3)).to_numpy()}
    yp = E.pts.to_numpy(float)
    for reg, (fitm, tgt) in regimes.items():
        for sg, mk in segs.items():
            q = tgt & mk
            if q.sum() < 30:
                continue
            e1 = np.abs(mins["E1 (titularidade)"][q] - y[q]); e0 = np.abs(mins["V3"][q] - y[q])
            for name in mins:
                e = np.abs(mins[name][q] - y[q])
                d3 = L.boot_pct(e, e0, dates[q]) if name != "V3" else (0.0, 0.0, 0.0)
                d1 = L.boot_pct(e, e1, dates[q]) if name != "E1 (titularidade)" else (0.0, 0.0, 0.0)
                r = dict(periodo=reg, segmento=sg, metrica="min", modelo=name, n=int(q.sum()), mae=float(e.mean()), vies=float((mins[name][q] - y[q]).mean()),
                         pct_vs_V3=d3[0], lo_V3=d3[1], hi_V3=d3[2], pct_vs_E1=d1[0], lo_E1=d1[1], hi_E1=d1[2])
                rows.append(r)
            p1 = np.abs(prod[(reg, "E1 (titularidade)")][q] - yp[q]); p0 = np.abs(prod[(reg, "V3")][q] - yp[q])
            for nm in ("E1 (titularidade)", "E3a: + minutos habituais no papel de hoje", "E3c: + frequência, continuidade e vagas"):
                e = np.abs(prod[(reg, nm)][q] - yp[q])
                d3 = L.boot_pct(e, p0, dates[q]); d1 = L.boot_pct(e, p1, dates[q]) if nm != "E1 (titularidade)" else (0.0, 0.0, 0.0)
                rows.append(dict(periodo=reg, segmento=sg, metrica="pts", modelo=nm, n=int(q.sum()), mae=float(e.mean()), vies=float((prod[(reg, nm)][q] - yp[q]).mean()),
                                 pct_vs_V3=d3[0], lo_V3=d3[1], hi_V3=d3[2], pct_vs_E1=d1[0], lo_E1=d1[1], hi_E1=d1[2]))
    pd.DataFrame(rows).to_csv(out / "e3_rotacao.csv", index=False, float_format="%.4f")
    # perfis descritivos (todas as janelas fora do ajuste juntas e DESENV separado)
    prof = {
        "Reserva promovido, com vaga aberta no quinteto": (E.grupo == "promovido") & (E.novos_no_quinteto >= 1) & (E.us_play.fillna(5) < 5),
        "Reserva promovido, sem titular habitual ausente": (E.grupo == "promovido") & (E.us_play.fillna(5) >= 5),
        "Promovido que nunca foi titular na temporada": (E.grupo == "promovido") & (E.n_st == 0),
        "Promovido com 3+ jogos como titular na temporada": (E.grupo == "promovido") & (E.n_st >= 3),
        "Titular nominal (titular estável, V3 < 24 min)": (E.grupo == "titular_estavel") & (E.v3_min < 24),
        "Titular com minutos altos (titular estável, V3 ≥ 30)": (E.grupo == "titular_estavel") & (E.v3_min >= 30),
        "Sexto homem (reserva estável, V3 ≥ 26 min)": (E.grupo == "reserva_estavel") & (E.v3_min >= 26),
        "Rebaixado ao banco": (E.grupo == "rebaixado"),
    }
    pr = []
    for per, mk in (("DESENV", dev), ("VALID", val), ("EXPLORADA", exp_)):
        for lab, c in prof.items():
            q = mk & c.to_numpy()
            if q.sum() < 20:
                continue
            pr.append(dict(periodo=per, perfil=lab, n=int(q.sum()), v3_min=float(E.v3_min[q].mean()), real_min=float(y[q].mean()),
                           vies_V3=float((mins["V3"][q] - y[q]).mean()), vies_E1=float((mins["E1 (titularidade)"][q] - y[q]).mean()),
                           vies_E3c=float((mins["E3c: + frequência, continuidade e vagas"][q] - y[q]).mean()),
                           mae_V3=float(np.abs(mins["V3"][q] - y[q]).mean()), mae_E1=float(np.abs(mins["E1 (titularidade)"][q] - y[q]).mean()),
                           mae_E3c=float(np.abs(mins["E3c: + frequência, continuidade e vagas"][q] - y[q]).mean())))
    pd.DataFrame(pr).to_csv(out / "e3_perfis.csv", index=False, float_format="%.3f")
    log("E3 pronto")
    return mins


# ------------------------------------------------------------------ A. mercado auditado
def team_map():
    import injury_ids as I
    return {k.upper().replace(" ", "_") + "_NBA": v for k, v in I.TEAMS.items()}


def cluster_ci(d, clusters, reps=2000, seed=7):
    """IC 95% da média de d reamostrando grupos inteiros."""
    df = pd.DataFrame(dict(d=d, c=clusters)).groupby("c").d.agg(["sum", "size"])
    s, n = df["sum"].to_numpy(), df["size"].to_numpy()
    if len(s) < 3:
        return float("nan"), float("nan")
    idx = np.random.default_rng(seed).integers(0, len(s), size=(reps, len(s)))
    v = s[idx].sum(1) / n[idx].sum(1)
    return float(np.quantile(v, .025)), float(np.quantile(v, .975))


def market(records, E, out, NAME):
    import book_audit as BA
    from odds_compare import name_key
    import disponibilidade as DSP
    dev, ajd, val, exp_, v_all = masks(E)
    fitm, cfit, ctgt = dev | v_all, dev, v_all
    TM = team_map()
    E = E.assign(key=[name_key(NAME.get(int(i), "")) for i in E.player_id], idx=np.arange(len(E)))
    days = sorted({Path(f).parent.name for f in glob.glob(str(Path(records) / "reports" / "*" / "BDH_*_ODDS_RAW_*.json"))})
    rep = dict(dias=days, mercados=0, casados=0, sem_jogador_na_base=0, time_diferente=0, nome_duplicado_no_dia=0, mercado_duplicado=0,
               linha_inteira=0, sem_odd_dos_dois_lados=0, devolucoes=0)
    rows = []
    for d in days:
        mk = BA.load_market(Path(records) / "reports" / d)
        if mk.empty:
            continue
        mk["team_id_sgo"] = mk.team_sgo.map(lambda x: TM.get(TEAM_FIX.get(x, x)))
        rep["mercados"] += len(mk)
        rep["mercado_duplicado"] += int(mk.duplicated(["key", "metric", "team_sgo"]).sum())
        X = E[(E.game_date == pd.Timestamp(d)).to_numpy() & exp_]
        rep["nome_duplicado_no_dia"] += int(X.key.duplicated().sum())
        X = X[~X.key.duplicated(keep=False)]
        J = mk.merge(X[["key", "idx", "team_id", "game_id", "player_id", "grupo"]], on="key", how="left")
        rep["sem_jogador_na_base"] += int(J.idx.isna().sum())
        J = J.dropna(subset=["idx"])
        bad = J.team_id_sgo.notna() & (J.team_id_sgo != J.team_id)
        rep["time_diferente"] += int(bad.sum())
        J = J[~bad]
        # escalação: horário em que a NBA publicou o quinteto confirmado do time (quando há gravação)
        ts = {}
        for f in sorted(glob.glob(str(Path(records) / "reports" / d / "BDH_*_ESCALACAO_*.json"))):
            for tid, tt in DSP.times_escalacao(json.loads(Path(f).read_text(encoding="utf-8"))).items():
                if tt["status"] == "Confirmed" and tid not in ts:
                    ts[tid] = Path(f).stem.rsplit("_", 1)[-1]      # primeira coleta do BDH com "Confirmed"
        J["confirmado_visto_utc"] = J.team_id.map(lambda x: ts.get(int(x)))
        J["data"] = d
        rows.append(J)
    if not rows:
        return
    Mk = pd.concat(rows, ignore_index=True)
    rep["sem_odd_dos_dois_lados"] = int((Mk.odd_over.isna() | Mk.odd_under.isna() | Mk.line.isna()).sum())
    Mk = Mk.dropna(subset=["line", "odd_over", "odd_under"])
    Mk["idx"] = Mk.idx.astype(int)
    rep["linha_inteira"] = int((Mk.line % 1 == 0).sum())
    # probabilidades (V7.1 reconstruído, titularidade realizada)
    mins = {"V3": E.v3_min.to_numpy(float)}
    m = md.fit_lin(E[["v3_min", "big_dst", "sm_dst", "dst"]].to_numpy(float)[dev], E.minutes_numeric.to_numpy(float)[dev])
    mins["TIT"] = np.clip(md.pred_lin(m, E[["v3_min", "big_dst", "sm_dst", "dst"]].to_numpy(float)), 0, 48)
    parts = []
    for s in M:
        Q = Mk[Mk.metric == s].copy()
        if Q.empty:
            continue
        idx = Q.idx.to_numpy(); ln = Q.line.to_numpy(float)
        yv = E[s].to_numpy(float)[idx]
        for k, col in (("V3", "p_v71"), ("TIT", "p_tit")):
            Dd = B.dist(E, s, mins[k], mins[k], fitm, cfit, ctgt)
            kind, o = Dd["obj"]
            integer = ln % 1 == 0
            po = o.prob_over(Dd["mean"][idx], np.where(integer, ln + 0.5, ln))
            pge = o.prob_over(Dd["mean"][idx], np.where(integer, ln - 0.5, ln))
            pu = 1 - pge
            Q[col] = np.where(integer, po / np.clip(po + pu, 1e-9, None), po)      # linha inteira: condicional a não devolver
        Q["p_casa"] = [BA.no_vig(a, b) for a, b in zip(Q.odd_over, Q.odd_under)]
        Q["real"] = yv
        Q["devolucao"] = yv == ln
        Q["over"] = (yv > ln).astype(float)
        parts.append(Q)
    C = pd.concat(parts, ignore_index=True)
    rep["devolucoes"] = int(C.devolucao.sum())
    C["nome"] = C.player_id.map(lambda i: NAME.get(int(i), str(i)))
    C["coleta_depois_da_confirmacao"] = [bool(pd.notna(c) and pd.Timestamp(f) >= pd.Timestamp(c)) for f, c in
                                         zip(C.fetched, pd.to_datetime(C.confirmado_visto_utc, format="%Y%m%dT%H%M%SZ", utc=True, errors="coerce"))]
    rep["casados"] = int(len(C))
    C[["data", "game_id", "team_id", "player_id", "nome", "grupo", "metric", "line", "odd_over", "odd_under", "fetched", "raw_file", "event",
       "confirmado_visto_utc", "coleta_depois_da_confirmacao", "p_casa", "p_v71", "p_tit", "real", "devolucao", "over"]].to_csv(
        out / "mercado_casos_auditado.csv", index=False, float_format="%.4f")
    V = C[~C.devolucao].copy()
    V["pg"] = V.player_id.astype(str) + "_" + V.data
    res = []
    def block(lab, g):
        if len(g) < 20:
            return
        y = g.over.to_numpy()
        br = {k: (np.clip(g[k].to_numpy(float), 1e-4, 1 - 1e-4) - y) ** 2 for k in ("p_casa", "p_v71", "p_tit")}
        ll = {k: -(y * np.log(np.clip(g[k], 1e-4, 1 - 1e-4)) + (1 - y) * np.log(1 - np.clip(g[k], 1e-4, 1 - 1e-4))).to_numpy() for k in br}
        for a, b_, nm in (("p_tit", "p_casa", "titularidade − casa"), ("p_v71", "p_casa", "V7.1 − casa"), ("p_tit", "p_v71", "titularidade − V7.1")):
            r = dict(recorte=lab, comparacao=nm, mercados=int(len(g)), jogadores=int(g.player_id.nunique()), jogador_jogos=int(g.pg.nunique()),
                     partidas=int(g.game_id.nunique()), rodadas=int(g.data.nunique()), brier_a=float(br[a].mean()), brier_b=float(br[b_].mean()),
                     d_brier=float((br[a] - br[b_]).mean()), d_logloss=float((ll[a] - ll[b_]).mean()))
            for cl, col in (("jogador", g.player_id), ("partida", g.game_id), ("rodada", g.data)):
                lo, hi = cluster_ci(br[a] - br[b_], col.to_numpy()); r[f"brier_ic_{cl}"] = f"{lo:+.4f} a {hi:+.4f}"
                lo2, hi2 = cluster_ci(ll[a] - ll[b_], col.to_numpy()); r[f"logloss_ic_{cl}"] = f"{lo2:+.4f} a {hi2:+.4f}"
                r[f"brier_hi_{cl}"] = hi
            res.append(r)
    block("todos", V)
    for gname in L.GROUPS:
        block(gname, V[V.grupo == gname])
    for s in M:
        block("promovido · " + s, V[(V.grupo == "promovido") & (V.metric == s)])
        block("todos · " + s, V[V.metric == s])
    pd.DataFrame(res).to_csv(out / "mercado_auditado.csv", index=False, float_format="%.4f")
    pm = V[V.grupo == "promovido"]
    rep["promovidos"] = dict(mercados=int(len(pm)), jogadores=int(pm.player_id.nunique()), jogador_jogos=int(pm.pg.nunique()), rodadas=int(pm.data.nunique()),
                             over_real=float(pm.over.mean()) if len(pm) else None, p_casa=float(pm.p_casa.mean()) if len(pm) else None,
                             com_coleta_depois_da_confirmacao=int(pm.coleta_depois_da_confirmacao.sum()),
                             por_metrica=pm.groupby("metric").size().to_dict(), por_rodada=pm.groupby("data").size().to_dict())
    OUT["mercado_auditoria"] = rep
    # amostra mínima (Brier, promovidos): desvio da diferença por jogador-jogo
    if len(pm) >= 20:
        y = pm.over.to_numpy()
        d = (pm.p_tit.to_numpy() - y) ** 2 - (pm.p_casa.to_numpy() - y) ** 2
        cl = pd.Series(d).groupby(pm.pg.to_numpy()).mean()
        sd, mu = float(cl.std(ddof=1)), float(cl.mean())
        need = lambda eff: int(np.ceil(((1.96 + 0.84) * sd / abs(eff)) ** 2)) if eff else None
        OUT["amostra_minima_brier_promovidos"] = dict(efeito_retro=mu, desvio_por_jogador_jogo=sd, jogador_jogos_obs=int(len(cl)),
                                                      mercados_por_jogador_jogo=float(len(pm) / len(cl)),
                                                      jogador_jogos_para_efeito_inteiro=need(mu), jogador_jogos_para_metade_do_efeito=need(mu / 2))
    log("mercado auditado pronto", rep)
    return C


# ------------------------------------------------------------------ B. V7.1 reconstruído × registrado
def recon(records, E, out):
    dev, ajd, val, exp_, v_all = masks(E)
    fs = sorted(glob.glob(str(Path(records) / "ledger" / "*.csv")))
    if not fs:
        return
    Lg = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in fs], ignore_index=True)
    Lg = Lg[Lg.real_min.fillna(0) > 0].copy()
    Lg["game_date"] = pd.to_datetime(Lg.target_date)
    Lg = Lg.sort_values("generated_at_utc").drop_duplicates(["game_date", "player_id"], keep="last")
    rec = {}
    X = E[exp_].copy()
    for s in M:
        X["rec_" + s] = B.prod_models(E, s, E.v3_min.to_numpy(float), E.v3_min.to_numpy(float), dev | v_all)[0][exp_]
    J = X.merge(Lg[["game_date", "player_id", "v3_min"] + [f"dec_mean_{s}" for s in M] + [f"real_{s}" for s in M]].rename(columns={"v3_min": "v3_min_reg"}),
                on=["game_date", "player_id"], how="inner")
    rec["jogador_jogos_comparados"] = int(len(J)); rec["dias"] = int(J.game_date.nunique())
    rec["no_ledger_fora_da_base_retro"] = int(len(Lg) - len(J))
    rec["v3_min_max_dif_abs"] = float((J.v3_min - J.v3_min_reg).abs().max()); rec["v3_min_dif_media_abs"] = float((J.v3_min - J.v3_min_reg).abs().mean())
    for s in M:
        d = J["rec_" + s] - J["dec_mean_" + s]
        rec[s] = dict(dif_media=float(d.mean()), dif_abs_media=float(d.abs().mean()), dif_abs_p95=float(d.abs().quantile(.95)), correlacao=float(np.corrcoef(J["rec_" + s], J["dec_mean_" + s])[0, 1]),
                      mae_registrado=float((J["dec_mean_" + s] - J["real_" + s]).abs().mean()), mae_reconstruido=float((J["rec_" + s] - J["real_" + s]).abs().mean()))
    OUT["v71_reconstruido_x_registrado"] = rec
    log("reconstrução", rec)


# ------------------------------------------------------------------ C. amostra mínima (erro de pontos, promovidos)
def power(E, mins_tit):
    dev, ajd, val, exp_, v_all = masks(E)
    r = {}
    for per, fitm, tgt in (("VALID", dev, val),):
        q = tgt & (E.grupo == "promovido").to_numpy()
        y = E.pts.to_numpy(float)
        a = np.abs(B.prod_models(E, "pts", mins_tit, mins_tit, fitm)[0][q] - y[q]); b = np.abs(B.prod_models(E, "pts", E.v3_min.to_numpy(float), E.v3_min.to_numpy(float), fitm)[0][q] - y[q])
        d = a - b
        dd = pd.Series(d).groupby(E.game_date[q].to_numpy()).agg(["sum", "size"])
        mu, sd = float(d.mean()), float(d.std(ddof=1))
        # efeito de desenho por rodada
        k = dd["size"].mean()
        var_cl = float((dd["sum"] / dd["size"]).var(ddof=1)); deff = max(1.0, var_cl * k / sd ** 2)
        need = lambda eff: int(np.ceil(deff * ((1.96 + 0.84) * sd / abs(eff)) ** 2))
        r = dict(efeito_retro_pts=mu, desvio=sd, efeito_de_desenho=deff, promovidos_por_rodada_valid=float(k), base_mae=float(b.mean()),
                 n_para_efeito_inteiro=need(mu), n_para_metade_do_efeito=need(mu / 2), n_para_um_terco=need(mu / 3))
    q2 = exp_ & (E.grupo == "promovido").to_numpy()
    r["promovidos_por_rodada_2026_27"] = float(q2.sum() / max(1, E.game_date[exp_].nunique()))
    r["rodadas_2026_27"] = int(E.game_date[exp_].nunique())
    OUT["amostra_minima_pontos_promovidos"] = r
    log("amostra", r)


# ------------------------------------------------------------------ E. exemplo para o painel
def panel(records, E, C, mins_tit, out, NAME):
    import disponibilidade as DSP
    dev, ajd, val, exp_, v_all = masks(E)
    fitm = dev | v_all
    days = sorted({Path(f).parent.name for f in glob.glob(str(Path(records) / "reports" / "*" / "BDH_*_ESCALACAO_*.json"))})
    days = [d for d in days if (E.game_date == pd.Timestamp(d)).any()]
    if not days:
        return
    pr = {s: (B.prod_models(E, s, E.v3_min.to_numpy(float), E.v3_min.to_numpy(float), fitm)[0], B.prod_models(E, s, mins_tit, mins_tit, fitm)[0]) for s in M}
    cards = []
    for d in days:
        esc = {}
        for f in sorted(glob.glob(str(Path(records) / "reports" / d / "BDH_*_ESCALACAO_*.json"))):
            mode = Path(f).name.split("_")[2]
            for tid, tt in DSP.times_escalacao(json.loads(Path(f).read_text(encoding="utf-8"))).items():
                if str(tt.get("game_status")) == "1" and tt["titulares"]:
                    esc.setdefault(tid, []).append((mode, Path(f).stem.rsplit("_", 1)[-1], tt["status"], set(tt["titulares"])))
        X = E[(E.game_date == pd.Timestamp(d)).to_numpy()]
        for i, r in X.iterrows():
            hist = esc.get(int(r.team_id), [])
            first = next(((m_, ts_, st_) for m_, ts_, st_, tit in hist if int(r.player_id) in tit and (1.0 - r.st_rec) >= W["thr"]), None)
            if r.grupo not in ("promovido", "rebaixado") and not first:
                continue
            mk = C[(C.player_id == r.player_id) & (C.data == d)] if C is not None else pd.DataFrame()
            cards.append(dict(data=d, jogador=NAME.get(int(r.player_id), str(r.player_id)), team_id=int(r.team_id), opp_team_id=int(r.opp_team_id),
                              grupo_realizado=r.grupo, titular_ult5=float(r.st_rec), jogos_titular_temporada=int(r.n_st), jogos_reserva_temporada=int(r.n_bn),
                              visto_como_titular=dict(horario=first[0], coleta_utc=first[1], status=first[2]) if first else None,
                              escalacoes=[dict(horario=m_, coleta_utc=ts_, status=st_, titular=int(r.player_id) in tit) for m_, ts_, st_, tit in hist],
                              v3_min=float(r.v3_min), e1_min=float(mins_tit[i]), real_min=float(r.minutes_numeric),
                              producao={s: dict(v71=float(pr[s][0][i]), e1=float(pr[s][1][i]), real=float(r[s])) for s in M},
                              mercado=[dict(metrica=x.metric, linha=float(x.line), odd_over=float(x.odd_over), odd_under=float(x.odd_under), coleta_utc=str(x.fetched),
                                            depois_da_confirmacao=bool(x.coleta_depois_da_confirmacao), p_casa=float(x.p_casa), p_v71=float(x.p_v71), p_e1=float(x.p_tit)) for x in mk.itertuples()]))
    json.dump(cards, open(out / "painel_exemplo.json", "w"), indent=1, ensure_ascii=False)
    OUT["painel_exemplo"] = dict(dias=days, cartoes=len(cards))
    log("painel", len(cards))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--starters", required=True); ap.add_argument("--recent"); ap.add_argument("--injury")
    ap.add_argument("--records"); ap.add_argument("--out", required=True)
    z = ap.parse_args()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    p, F, E = build(z)
    log("elegíveis", len(E))
    from nba_api.stats.static import players as _pl
    NAME = {x["id"]: x["full_name"] for x in _pl.get_players()}
    mins = e3(E, out)
    import traceback
    def safe(nm, fn, *a):
        try:
            return fn(*a)
        except Exception:      # noqa: BLE001 — cada bloco é independente; a falha fica registrada no resumo
            OUT.setdefault("falhas", {})[nm] = traceback.format_exc()[-1500:]
            log("FALHA", nm, traceback.format_exc())
    safe("amostra", power, E, mins["E1 (titularidade)"])
    C = None
    if z.records:
        C = safe("mercado", market, z.records, E, out, NAME)
        safe("reconstrucao", recon, z.records, E, out)
        safe("painel", panel, z.records, E, C, mins["E1 (titularidade)"], out, NAME)
    json.dump(OUT, open(out / "e1c_resumo.json", "w"), indent=1, ensure_ascii=False, default=float)


if __name__ == "__main__":
    main()
