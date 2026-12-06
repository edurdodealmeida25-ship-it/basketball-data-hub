"""E1 corrigido (pedido do Eduardo, 06/12/2026) — só pesquisa; não altera motor, registros, sombras nem operação.

Classificação dos dados:
- Titularidade histórica = REALIZADA (quem iniciou o jogo, ESPN). É teto do que a escalação "Confirmed" sabe antes do jogo.
- Disponibilidade REALIZADA (quem jogou) = teto; DECLARADA = boletim oficial ≈ 17h ET (OUT → fora), só 2025-26 e 2026-27.
- DESENV 2023-25 ajusta; VALID 2025-26 escolhe; 2026-27 = AMOSTRA EXPLORADA (já consultada em 05/12): não confirma nada.
  A confirmação independente fica para a sombra prospectiva (dados futuros, não consultados).
- Horários (manhã/T-60/T-30/T-15) só existem a partir de 04/12/2026, pelas escalações gravadas na operação.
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
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(HERE)); sys.path.insert(0, str(ROOT / "ops")); sys.path.insert(0, str(HERE / "vendor"))
from challengers import bdh_io, features as ft, model as md  # noqa: E402
import lib as L  # noqa: E402

M = md.M
W = dict(janela=5, minp=3, big=28.0, thr=0.6)
PER = dict(DESENV=["2023-24", "2024-25"], VALID=["2025-26"], EXPLORADA=["2026-27"])
OUT = {}
SMOKE = False


def log(*a):
    print(*a, flush=True)


# ------------------------------------------------------------------ dados
def load_starters(starters, recent, box):
    S = pd.read_parquet(starters)
    S["game_date"] = pd.to_datetime(S.game_date).dt.normalize()
    S = S[["game_date", "team_id", "player_id", "starter"]]
    cov_recent = None
    if recent and Path(recent).exists():
        import e1_sombra as ES
        C = pd.read_csv(recent, dtype={"game_id": str, "athlete": str})
        C = C[pd.to_datetime(C.date) > S.game_date.max()]
        S2, cov_recent = ES.starters_by_pid(C, box)
        S = pd.concat([S, S2.assign(starter=S2.starter.astype(str) == "True")], ignore_index=True)
    return S.drop_duplicates(["game_date", "team_id", "player_id"]), cov_recent


def declared_out(injury, R, t):
    """Redistribuição do motor com OUT declarado (boletim ≈ 17h ET). Dias sem boletim: efeito zero."""
    R = R.merge(t[["game_id", "team_id", "game_date"]], on=["game_id", "team_id"], how="left")
    gd = pd.to_datetime(R.game_date).dt.normalize()
    cover = pd.Series(False, index=R.index)
    ov = pd.Series(np.nan, index=R.index)
    rep = {}
    if injury and Path(injury).exists():
        import injury_ids as I
        inj, share = I.load(injury)
        days = set(inj.date.dt.normalize())
        outs = set(zip(inj[inj.status == "out"].date.dt.normalize(), inj[inj.status == "out"].team_id, inj[inj.status == "out"].player_id))
        ov = pd.Series([0.0 if (d, a, b) in outs else np.nan for d, a, b in zip(gd, R.team_id, R.player_id)], index=R.index)
        cover = gd.isin(days)
        rep = dict(dias_boletim=len(days), nomes_casados=share, outs=len(outs))
    red = ft.redistribution(R, None, p_override=ov)[["redis_min"]].rename(columns={"redis_min": "redis_min_decl"})
    X = pd.concat([R[["game_id", "team_id", "player_id"]], red], axis=1)
    X["decl_out"] = ov.eq(0).to_numpy()
    X["boletim"] = cover.to_numpy()
    return X, rep


def prior_rates(F):
    """Taxas por minuto da temporada antes do jogo (soma acumulada), e uso médio ponderado por minutos."""
    F = F.sort_values(["player_id", "game_date", "game_id"]).copy()
    g = F.groupby(["player_id", "season_label"])
    cm = g.minutes_numeric.transform(lambda x: x.shift().cumsum())
    for c in ("pts", "reb", "ast", "fg3m", "fga", "fg3a", "fta"):
        F["pr_" + c] = g[c].transform(lambda x: x.shift().cumsum()) / cm
    F["pr_usg"] = (F.usg_pct * F.minutes_numeric).groupby([F.player_id, F.season_label]).transform(lambda x: x.shift().cumsum()) / cm
    return F


# ------------------------------------------------------------------ modelos
def fit(X, y, mask):
    return md.fit_lin(X[mask], y[mask])


def prod_models(E, s, mn_train, mn_tgt, fitm, extra=None):
    Xtr = md.stat_matrix(E, s, pd.Series(mn_train, index=E.index), ["decomp"])
    Xtg = md.stat_matrix(E, s, pd.Series(mn_tgt, index=E.index), ["decomp"])
    if extra is not None:
        for k, v in extra.items():
            Xtr[k] = Xtr["decomp"] * v; Xtg[k] = Xtg["decomp"] * v
    y = E[s].to_numpy(float)
    m = md.fit_lin(Xtr.to_numpy(float)[fitm], y[fitm])
    return np.clip(md.pred_lin(m, Xtg.to_numpy(float)), 0, None), Xtr, Xtg


def dist(E, s, mn_train, mn_tgt, fitm, cfit, ctgt):
    """Igual a challengers.candidate.fit_predict, com minutos de treino e de alvo separados."""
    Xtr = md.stat_matrix(E, s, pd.Series(mn_train, index=E.index), ["decomp"]).to_numpy(float)
    Xtg = md.stat_matrix(E, s, pd.Series(mn_tgt, index=E.index), ["decomp"]).to_numpy(float)
    y = E[s].to_numpy(float)
    mean = np.clip(md.pred_lin(md.fit_lin(Xtr[fitm], y[fitm]), Xtg), 0, None)
    oos = np.clip(md.pred_lin(md.fit_lin(Xtr[cfit], y[cfit]), Xtr), 0, None)
    emp = md.Uncertainty().fit(oos[ctgt], y[ctgt])
    if s == "pts":
        med = np.clip(emp.quantile(mean, .5), 0, None); obj = ("emp", emp)
    else:
        nb = md.CountNB().fit(oos[ctgt], y[ctgt]); med = nb.quantile(mean, .5); obj = ("nb", nb)
    return dict(mean=mean, med=med, p10=np.clip(emp.quantile(mean, .1), 0, None), p90=emp.quantile(mean, .9), obj=obj)


def prob_over(D, mask, line):
    kind, o = D["obj"]
    return o.prob_over(D["mean"][mask], line)


# ------------------------------------------------------------------ principal
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--starters", required=True); ap.add_argument("--recent"); ap.add_argument("--injury")
    ap.add_argument("--records"); ap.add_argument("--out", required=True)
    ap.add_argument("--smoke", action="store_true")
    z = ap.parse_args()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    p = bdh_io.standardize(bdh_io.read_any(z.players), "players")
    t = bdh_io.standardize(bdh_io.read_any(z.teams), "teams")
    global SMOKE
    SMOKE = z.smoke
    if z.smoke:
        PER.update(DESENV=["__x"], VALID=["2025-26"], EXPLORADA=["2026-27"])
    log("base", len(p), p.game_date.max())
    F, R = ft.build(p, t)
    key = ["game_id", "team_id", "player_id"]
    F = F.merge(pd.concat([R[key], ft.redistribution(R, None, oracle=True).add_suffix("_or")], axis=1), on=key, how="left")
    D, rep_inj = declared_out(z.injury, R, t)
    F = F.merge(D, on=key, how="left")
    for c in ("redis_min", "rel_tsa", "rel_ast", "rel_reb"):
        F[c] = 0.0
    F = md.prep(F)
    F["redis_min_decl"] = F.redis_min_decl.fillna(0.0)
    F["game_date"] = pd.to_datetime(F.game_date).dt.normalize()
    if "usg_pct" not in F:
        F = F.merge(p[key + ["usg_pct"]], on=key, how="left")
    for c in ("fga", "fg3a", "fta"):
        if c not in F:
            F = F.merge(p[key + [c]], on=key, how="left")
    F = prior_rates(F)
    box = p.copy(); box["team_id"], box["player_id"] = box.team_id.astype("int64"), box.player_id.astype("int64")
    S, cov_recent = load_starters(z.starters, z.recent, box)
    F = F.merge(S, on=["game_date", "team_id", "player_id"], how="left")
    F["st"] = F.starter.map({True: 1.0, False: 0.0})
    F = F.sort_values(["player_id", "game_date", "game_id"]).reset_index(drop=True)
    g = F.groupby(["player_id", "season_label"]).st
    F["st_L5"] = g.transform(lambda x: x.shift().rolling(W["janela"], min_periods=W["minp"]).mean())
    F["st_last"] = g.shift()
    F["st_rec"] = F.st_L5.fillna(F.st_last)
    OUT["dados"] = dict(linhas=int(len(F)), ultima_data=str(F.game_date.max().date()), boletim=rep_inj,
                        cobertura_titular_recente=cov_recent,
                        titular_conhecido=F.groupby("season_label").st.apply(lambda x: float(x.notna().mean())).to_dict())
    elig = (F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna() & (F.minutes_numeric > 0) & F.st.notna()
    E = F[elig].reset_index(drop=True)
    E["st_rec"] = E.st_rec.fillna(E.st)
    E["dst"] = E.st - E.st_rec
    E["big"] = (E.v3_min >= W["big"]).astype(float)
    E["big_dst"], E["sm_dst"] = E.big * E.dst, (1 - E.big) * E.dst
    rng = np.random.default_rng(11)
    E["stp"] = E.groupby(["game_id", "team_id"]).st.transform(lambda x: rng.permutation(x.to_numpy()))
    E["dstp"] = E.stp - E.st_rec
    E["big_dstp"], E["sm_dstp"] = E.big * E.dstp, (1 - E.big) * E.dstp
    E["grupo"] = L.role_group(E.st, E.dst, W["thr"])
    E["prom"] = (E.grupo == "promovido").astype(float); E["dem"] = (E.grupo == "rebaixado").astype(float)
    sl = E.season_label.to_numpy()
    feb = (E.game_date >= "2026-02-01").to_numpy()
    dev, exp_ = np.isin(sl, PER["DESENV"]), np.isin(sl, PER["EXPLORADA"])
    v_all = np.isin(sl, PER["VALID"])
    ajd, val = v_all & ~feb, v_all & feb          # 2025-26: nov–jan ajusta só a disponibilidade declarada; fev–abr valida tudo
    if z.smoke:
        dev = (sl == "2025-26") & (E.game_date < "2026-01-01").to_numpy(); ajd = (sl == "2025-26") & ~dev & ~feb
    regimes = {"VALID": (dev, val, np.isin(sl, ["2023-24"]) if not z.smoke else dev, np.isin(sl, ["2024-25"]) if not z.smoke else dev),
               "EXPLORADA": (dev | v_all, exp_, dev, v_all)}
    OUT["periodos"] = dict(DESENV="2023-24 e 2024-25 (ajuste)", AJUSTE_DECLARADA="2025-26 até 31/01 (só o coeficiente da disponibilidade declarada)",
                           VALID="2025-26 de 01/02 em diante (escolha)", EXPLORADA="2026-27 (já consultada em 05/12; não confirma)",
                           n=dict(DESENV=int(dev.sum()), AJUSTE_DECLARADA=int(ajd.sum()), VALID=int(val.sum()), EXPLORADA=int(exp_.sum())))
    y_min = E.minutes_numeric.to_numpy(float)
    dates = E.game_date.to_numpy()
    log("elegíveis", len(E), "dev", dev.sum(), "val", val.sum(), "exp", exp_.sum())

    # minutos (ajuste só no DESENV)
    MC = {"TIT": ["v3_min", "big_dst", "sm_dst", "dst"], "AUS_R": ["v3_min", "redis_min_or"],
          "TIT+AUS_R": ["v3_min", "big_dst", "sm_dst", "dst", "redis_min_or"], "PLACEBO": ["v3_min", "big_dstp", "sm_dstp", "dstp"]}
    mins = {"V3": E.v3_min.to_numpy(float)}
    mods = {}
    for k, cols in MC.items():
        mods[k] = fit(E[cols].to_numpy(float), y_min, dev)
        mins[k] = np.clip(md.pred_lin(mods[k], E[cols].to_numpy(float)), 0, 48)
    # disponibilidade declarada: só existe boletim a partir de 2025-26 -> coeficiente ajustado em 2025-26 nov–jan
    MC["AUS_D"] = ["v3_min", "redis_min_decl"]; MC["TIT+AUS_D"] = ["v3_min", "big_dst", "sm_dst", "dst", "redis_min_decl"]
    for k in ("AUS_D", "TIT+AUS_D"):
        mods[k] = fit(E[MC[k]].to_numpy(float), y_min, ajd)
        mins[k] = np.clip(md.pred_lin(mods[k], E[MC[k]].to_numpy(float)), 0, 48)
    train_of = {}
    OUT["coef_minutos"] = {k: dict(zip(["intercepto"] + MC[k], [float(mods[k]["b0"])] + [float(b / s) for b, s in zip(mods[k]["b"], mods[k]["sd"])])) for k in mods}

    # produção
    P = {}
    rate_v3 = {s: E["pr_" + s].to_numpy(float) * E.v3_min.to_numpy(float) for s in M}
    for reg, (fitm, tgt, cfit, ctgt) in regimes.items():
        for s in M:
            P[(reg, s, "V3 original")] = E["v3_" + s].to_numpy(float)
            P[(reg, s, "taxa da temporada × min V3")] = rate_v3[s]
            for k in ["V3", "TIT", "AUS_R", "AUS_D", "TIT+AUS_R", "TIT+AUS_D", "PLACEBO"]:
                name = "V7.1 original" if k == "V3" else k
                P[(reg, s, name)] = prod_models(E, s, mins[train_of.get(k, k)], mins[k], fitm)[0]
            P[(reg, s, "TIT+TAXA")] = prod_models(E, s, mins["TIT"], mins["TIT"], fitm, extra=dict(prom=E.prom.to_numpy(), dem=E.dem.to_numpy()))[0]
            P[(reg, s, "TIT+AUS_D+TAXA")] = prod_models(E, s, mins["TIT+AUS_D"], mins["TIT+AUS_D"], fitm,
                                                        extra=dict(prom=E.prom.to_numpy(), dem=E.dem.to_numpy()))[0]
    LABEL = {"V3": "V3 original", "TIT": "Só titularidade", "AUS_R": "Só disponibilidade realizada (teto)", "AUS_D": "Só disponibilidade declarada",
             "TIT+AUS_R": "Titularidade + disponibilidade realizada (teto)", "TIT+AUS_D": "Titularidade + disponibilidade declarada",
             "PLACEBO": "Placebo", "V7.1 original": "V7.1 original", "V3 original": "V3 original",
             "taxa da temporada × min V3": "Taxa da temporada × min V3", "TIT+TAXA": "Titularidade + produção por minuto",
             "TIT+AUS_D+TAXA": "Titularidade + disp. declarada + produção por minuto"}
    segs = {"todos": np.ones(len(E), bool), **{gname: (E.grupo == gname).to_numpy() for gname in L.GROUPS},
            "papel_grande": E.big.to_numpy() == 1, "papel_menor": E.big.to_numpy() == 0,
            "com_boletim": E.boletim.fillna(False).to_numpy(bool)}
    rows = []
    for reg, (fitm, tgt, cfit, ctgt) in regimes.items():
        for sg, mk in segs.items():
            q = tgt & mk
            if q.sum() < 30:
                continue
            for k in ["V3", "TIT", "AUS_R", "AUS_D", "TIT+AUS_R", "TIT+AUS_D", "PLACEBO"]:
                e = np.abs(mins[k][q] - y_min[q]); eb = np.abs(mins["V3"][q] - y_min[q])
                d = L.boot_pct(e, eb, dates[q]) if k != "V3" else (0.0, 0.0, 0.0)
                rows.append(dict(periodo=reg, segmento=sg, metrica="min", modelo=LABEL[k], n=int(q.sum()), mae=float(e.mean()),
                                 vies=float((mins[k][q] - y_min[q]).mean()), pct_vs_V3=d[0], lo_V3=d[1], hi_V3=d[2], pct_vs_V71=np.nan, lo_V71=np.nan, hi_V71=np.nan))
            for s in M:
                y = E[s].to_numpy(float)
                b3 = np.abs(P[(reg, s, "V3 original")][q] - y[q]); b7 = np.abs(P[(reg, s, "V7.1 original")][q] - y[q])
                for name in ["V3 original", "V7.1 original", "taxa da temporada × min V3", "TIT", "AUS_R", "AUS_D", "TIT+AUS_R", "TIT+AUS_D",
                             "PLACEBO", "TIT+TAXA", "TIT+AUS_D+TAXA"]:
                    pr = P[(reg, s, name)][q]
                    e = np.abs(pr - y[q])
                    d3 = L.boot_pct(e, b3, dates[q]) if name != "V3 original" else (0.0, 0.0, 0.0)
                    d7 = L.boot_pct(e, b7, dates[q]) if name != "V7.1 original" else (0.0, 0.0, 0.0)
                    rows.append(dict(periodo=reg, segmento=sg, metrica=s, modelo=LABEL[name], n=int(q.sum()), mae=float(e.mean()), vies=float((pr - y[q]).mean()),
                                     pct_vs_V3=d3[0], lo_V3=d3[1], hi_V3=d3[2], pct_vs_V71=d7[0], lo_V71=d7[1], hi_V71=d7[2]))
    G = pd.DataFrame(rows)
    G.to_csv(out / "comparacao.csv", index=False, float_format="%.4f")
    log("comparação pronta", len(G))

    # calibração (V7.1 × titularidade × titularidade + declarada)
    cal, DIST = [], {}
    for reg, (fitm, tgt, cfit, ctgt) in regimes.items():
        for s in M:
            y = E[s].to_numpy(float)
            for k in ["V3", "TIT", "TIT+AUS_D"]:
                Dd = dist(E, s, mins[train_of.get(k, k)], mins[k], fitm, cfit, ctgt)
                DIST[(reg, s, k)] = Dd
                for sg, mk in [("todos", segs["todos"])] + [(gname, segs[gname]) for gname in L.GROUPS]:
                    q = tgt & mk
                    if q.sum() < 30:
                        continue
                    lo, hi = np.ceil(Dd["p10"][q] - 1e-9), np.floor(Dd["p90"][q] + 1e-9)
                    cal.append(dict(periodo=reg, metrica=s, modelo=LABEL["V7.1 original" if k == "V3" else k], segmento=sg, n=int(q.sum()),
                                    cobertura_10_90=float(((y[q] >= lo) & (y[q] <= hi)).mean()), abaixo_mediana=float((y[q] < Dd["med"][q]).mean()),
                                    acima_mediana=float((y[q] > Dd["med"][q]).mean()), vies_media=float((Dd["mean"][q] - y[q]).mean())))
    pd.DataFrame(cal).to_csv(out / "calibracao.csv", index=False, float_format="%.4f")
    log("calibração pronta")

    # E2: produção por minuto na mudança de função (realizado ÷ taxa da temporada × minutos realizados)
    e2 = []
    for per, mk in (("DESENV", dev), ("VALID", v_all), ("EXPLORADA", exp_)):
        for gname in L.GROUPS:
            q = mk & (E.grupo == gname).to_numpy() & E.pr_pts.notna().to_numpy()
            if q.sum() < 30:
                continue
            for c, lab in (("fga", "FGA"), ("fg3a", "3PA"), ("fta", "FTA"), ("ast", "AST"), ("reb", "REB"), ("pts", "PTS")):
                r = L.boot_ratio(E[c].to_numpy(float)[q], (E["pr_" + c] * E.minutes_numeric).to_numpy(float)[q], dates[q])
                e2.append(dict(periodo=per, grupo=gname, medida=lab, n=int(q.sum()), razao=r[0], lo=r[1], hi=r[2]))
            u = E.usg_pct.to_numpy(float)[q] * E.minutes_numeric.to_numpy(float)[q]
            r = L.boot_ratio(u, (E.pr_usg * E.minutes_numeric).to_numpy(float)[q], dates[q])
            e2.append(dict(periodo=per, grupo=gname, medida="USO", n=int(q.sum()), razao=r[0], lo=r[1], hi=r[2]))
    pd.DataFrame(e2).to_csv(out / "e2_producao_por_minuto.csv", index=False, float_format="%.4f")
    log("E2 pronto")

    # jogadores beneficiados (pontos, titularidade + declarada × V7.1), n >= 10 por período
    from nba_api.stats.static import players as _pl
    NAME = {x["id"]: x["full_name"] for x in _pl.get_players()}
    ben = []
    for reg, (fitm, tgt, cfit, ctgt) in regimes.items():
        y = E.pts.to_numpy(float)
        d = pd.DataFrame(dict(pid=E.player_id[tgt], a=np.abs(P[(reg, "pts", "TIT+AUS_D")][tgt] - y[tgt]), b=np.abs(P[(reg, "pts", "V7.1 original")][tgt] - y[tgt]),
                              mud=(E.grupo[tgt] .isin(["promovido", "rebaixado"])).to_numpy()))
        a = d.groupby("pid").agg(n=("a", "size"), ganho=("b", "sum"), mud=("mud", "sum"))
        a["ganho"] = (d.groupby("pid").b.sum() - d.groupby("pid").a.sum()) / a.n
        a = a[a.n >= 10]
        OUT.setdefault("beneficiados", {})[reg] = dict(jogadores=int(len(a)), melhoram=float((a.ganho > 0.01).mean()), pioram=float((a.ganho < -0.01).mean()),
                                                       top=[dict(nome=NAME.get(int(i), str(i)), n=int(r.n), ganho_pts=float(r.ganho), mudancas=int(r.mud))
                                                            for i, r in a.sort_values("ganho", ascending=False).head(10).iterrows()],
                                                       piores=[dict(nome=NAME.get(int(i), str(i)), n=int(r.n), ganho_pts=float(r.ganho), mudancas=int(r.mud))
                                                               for i, r in a.sort_values("ganho").head(5).iterrows()])

    # coerência coletiva + cobertura (2025-26 e 2026-27)
    coherence_and_coverage(p, F, E, mins, mods, MC, regimes, out, dev, val, exp_, NAME)

    # horários: escalações gravadas pela operação (desde 04/12)
    if z.records:
        timing(z.records, E, mods, MC, out)
        market(z.records, E, DIST, regimes, NAME, out)

    json.dump(OUT, open(out / "e1b_resumo.json", "w"), indent=1, ensure_ascii=False, default=float)
    log(json.dumps({k: v for k, v in OUT.items() if k not in ("beneficiados",)}, indent=1, ensure_ascii=False, default=float)[:4000])


# ------------------------------------------------------------------ coerência e cobertura
def coherence_and_coverage(p, F, E, mins, mods, MC, regimes, out, dev, val, exp_, NAME):
    pb = p[p.minutes_numeric > 0].copy()
    pb["game_date"] = pd.to_datetime(pb.game_date).dt.normalize()
    pb = pb.sort_values(["player_id", "game_date", "game_id"])
    g = pb.groupby(["player_id", "season_label"])
    pb["n_cur"] = g.cumcount()
    pb["cur_min_sum"] = g.minutes_numeric.transform(lambda x: x.shift().cumsum()).fillna(0)
    pb["cur_mean"] = pb.cur_min_sum / pb.n_cur.replace(0, np.nan)
    pb["last_min"] = g.minutes_numeric.shift()
    pb["ewm3"] = g.minutes_numeric.transform(lambda x: x.shift().ewm(halflife=3).mean())
    for s in M:
        pb["cur_" + s] = g[s].transform(lambda x: x.shift().cumsum()).fillna(0)
    # temporada anterior (qualquer time)
    seas = sorted(pb.season_label.unique())
    prev_of = {s: seas[i - 1] for i, s in enumerate(seas) if i > 0}
    ag = pb.groupby(["player_id", "season_label"]).agg(pm=("minutes_numeric", "mean"), pn=("minutes_numeric", "size"),
                                                         pmin=("minutes_numeric", "sum"), **{f"p_{s}": (s, "sum") for s in M}).reset_index()
    ag["season_label"] = ag.season_label.map({v: k for k, v in prev_of.items()})
    ag = ag.dropna(subset=["season_label"])
    pb = pb.merge(ag, on=["player_id", "season_label"], how="left")
    pb.loc[pb.pn < 5, ["pm"]] = np.nan
    for s in M:
        pb["prev_rate_" + s] = np.where(pb.pmin >= 100, pb["p_" + s] / pb.pmin, np.nan)
    # titular realizado para todos
    St = F[["game_id", "team_id", "player_id", "st"]]
    pb = pb.merge(St, on=["game_id", "team_id", "player_id"], how="left")
    Ek = E[["game_id", "team_id", "player_id"]].assign(eleg=True)
    pb = pb.merge(Ek, on=["game_id", "team_id", "player_id"], how="left")
    pb["eleg"] = pb.eleg.fillna(False).astype(bool)
    A = pb[~pb.eleg & pb.st.notna()].copy()
    A["has_cur"] = (A.n_cur > 0).astype(float); A["has_prev"] = A.pm.notna().astype(float)
    A["cur_f"] = A.cur_mean.fillna(A.pm).fillna(12.0); A["prev_f"] = A.pm.fillna(A.cur_f)
    A["last_f"] = A.last_min.fillna(A.cur_f)
    A["nb"] = np.where(A.n_cur == 0, "0 jogos", np.where(A.n_cur <= 3, "1–3", "4–9+"))
    sl = A.season_label.to_numpy()
    dA, vA, xA = np.isin(sl, PER["DESENV"]), np.isin(sl, PER["VALID"]), np.isin(sl, PER["EXPLORADA"])
    if SMOKE:
        dA = (sl == "2025-26") & (A.game_date < "2026-01-01").to_numpy()
    cols0 = ["has_cur", "cur_f", "last_f", "has_prev", "prev_f"]
    y = A.minutes_numeric.to_numpy(float)
    A["aux_sem_tit"] = np.nan; A["aux_com_tit"] = np.nan
    res = {}
    for b in ("0 jogos", "1–3", "4–9+"):
        mb = (A.nb == b).to_numpy()
        for name, cols in (("aux_sem_tit", cols0), ("aux_com_tit", cols0 + ["st"])):
            X = A[cols].to_numpy(float)
            m = md.fit_lin(X[mb & dA], y[mb & dA]) if (mb & dA).sum() > 50 else md.fit_lin(X[dA], y[dA])
            A.loc[mb, name] = np.clip(md.pred_lin(m, X[mb]), 0, 48)
    A["naive"] = A.cur_mean.fillna(A.pm).fillna(float(np.median(y[dA])))
    # produção auxiliar: taxa encolhida × minutos auxiliares
    prior = {s: float(A.loc[dA, s].sum() / A.loc[dA, "minutes_numeric"].sum()) for s in M}
    for s in M:
        r = L.shrink_rate(A["cur_" + s], A.cur_min_sum, A["prev_rate_" + s], prior[s])
        A["aux_" + s] = r * A.aux_com_tit; A["auxs_" + s] = r * A.aux_sem_tit
        A["naive_" + s] = (A["cur_" + s] / A.n_cur.replace(0, np.nan)).fillna(A["p_" + s] / A.pn).fillna(prior[s] * A.naive)
    # intervalos (resíduo do DESENV por faixa de histórico)
    cov = []
    for b in ("0 jogos", "1–3", "4–9+"):
        mb = (A.nb == b).to_numpy()
        for col, lab in (("aux_com_tit", "min"), ("aux_pts", "pts")):
            yy = A.minutes_numeric.to_numpy(float) if lab == "min" else A.pts.to_numpy(float)
            r = yy[mb & dA] - A[col].to_numpy(float)[mb & dA]
            q10, q90 = np.quantile(r, .1), np.quantile(r, .9)
            for per, mk in (("VALID", vA), ("EXPLORADA", xA)):
                q = mb & mk
                if q.sum() < 20:
                    continue
                pr = A[col].to_numpy(float)[q]
                nv = A["naive" if lab == "min" else "naive_pts"].to_numpy(float)[q]
                cov.append(dict(periodo=per, historico=b, metrica=lab, n=int(q.sum()), mae_aux=float(np.abs(pr - yy[q]).mean()),
                                mae_ingenua=float(np.abs(nv - yy[q]).mean()), vies_aux=float((pr - yy[q]).mean()),
                                cobertura_10_90=float(((yy[q] >= pr + q10) & (yy[q] <= pr + q90)).mean()), faixa=[float(q10), float(q90)]))
    for per, mk in (("VALID", vA), ("EXPLORADA", xA)):
        q = mk
        cov.append(dict(periodo=per, historico="todos", metrica="min", n=int(q.sum()), mae_aux=float(np.abs(A.aux_com_tit[q] - y[q]).mean()),
                        mae_aux_sem_tit=float(np.abs(A.aux_sem_tit[q] - y[q]).mean()), mae_ingenua=float(np.abs(A.naive[q] - y[q]).mean())))
    pd.DataFrame(cov).to_csv(out / "cobertura_auxiliar.csv", index=False, float_format="%.4f")
    # participação nos minutos
    share = pb.assign(m=pb.minutes_numeric).groupby(["season_label", pb.game_date.dt.to_period("M").astype(str)]).apply(
        lambda x: float(x.loc[~x.eleg, "m"].sum() / x.m.sum()), include_groups=False).rename("min_sem_projecao").reset_index()
    share.to_csv(out / "cobertura_participacao.csv", index=False)
    OUT["cobertura"] = dict(prior_taxas=prior, linhas_aux=int(len(A)))
    # coerência coletiva PRÉ-JOGO: candidatos = quem jogou pelo time em algum dos 10 jogos anteriores da temporada e segue no time,
    # menos OUT declarado; quem estreia no jogo entra com a referência auxiliar (estreias são vistas no elenco, não no box).
    T = candidates(pb, F, E, mins, mods, MC, A)
    tk = T.game_id.astype(str) + "_" + T.team_id.astype(str)
    coh = []
    T["esp"] = T.proj * T.pplay
    sums = T.groupby(tk).agg(proj=("esp", "sum"), real=("real", "sum"), per=("season_label", "first"), n=("proj", "size"))
    for per in ("VALID", "EXPLORADA"):
        s_ = sums[sums.per.isin(PER[per])]
        if len(s_):
            coh.append(dict(periodo=per, tipo="soma do time antes da escala (candidatos)", n=int(len(s_)), proj_media=float(s_.proj.mean()),
                            real_media=float(s_.real.mean()), erro_abs_medio=float((s_.proj - s_.real).abs().mean()), candidatos_por_time=float(s_.n.mean())))
    best = None
    for lam in (0.0, 0.5, 1.0):
        fac = (240.0 / T.esp.groupby(tk).transform("sum")).clip(0.75, 1.33) ** lam
        T["coh"] = T.proj * fac
        for per in ("VALID", "EXPLORADA"):
            base_q = T.season_label.isin(PER[per]) & ((T.game_date >= "2026-02-01") | ~T.season_label.isin(PER["VALID"]))
            for lab, q in (("elegíveis que jogaram", base_q & T.eleg & (T.real > 0)), ("todos os candidatos, minutos esperados", base_q)):
                if q.sum() == 0:
                    continue
                w = 1.0 if lab.startswith("eleg") else T.pplay[q]
                e = (T.coh[q] * w - T.real[q]).abs(); et = (T.proj[q] * w - T.real[q]).abs(); eb = (T.v3[q] * w - T.real[q]).abs()
                d = L.boot_pct(e.to_numpy(), et.to_numpy(), T.game_date[q].to_numpy())
                coh.append(dict(periodo=per, tipo=f"expoente {lam} · {lab}", n=int(q.sum()), mae=float(e.mean()), mae_V3=float(eb.mean()),
                                mae_sem_escala=float(et.mean()), pct_vs_sem_escala=d[0], lo=d[1], hi=d[2]))
                if per == "VALID" and lab.startswith("eleg") and (best is None or e.mean() < best[1]):
                    best = (lam, float(e.mean()))
    OUT["coerencia_expoente_escolhido_no_VALID"] = best[0] if best else None
    pd.DataFrame(coh).to_csv(out / "coerencia_coletiva.csv", index=False, float_format="%.4f")
    log("coerência e cobertura prontas")


def candidates(pb, F, E, mins, mods, MC, A):
    """Elenco provável por time-jogo (2025-26 e 2026-27), com projeção de minutos pré-jogo para cada um."""
    P = pb[pb.season_label.isin(PER["VALID"] + PER["EXPLORADA"])].copy()
    t = P[["game_id", "team_id", "game_date", "season_label"]].drop_duplicates(["game_id", "team_id"]).sort_values("game_date")
    # estado pós-jogo de cada aparição (para quem não jogar no jogo seguinte): EWMA de minutos e titularidade recente
    P = P.sort_values(["player_id", "game_date"])
    gp = P.groupby(["player_id", "season_label"])
    P["ewm_post"] = gp.minutes_numeric.transform(lambda x: x.ewm(halflife=3).mean())
    P["st_post"] = gp.st.transform(lambda x: x.rolling(W["janela"], min_periods=1).mean())
    played = {k: set(v) for k, v in P.groupby(["game_id", "team_id"]).player_id}
    hist = {pid: (g.game_date.to_numpy(), g.team_id.to_numpy(), g.ewm_post.to_numpy(), g.st_post.to_numpy())
            for pid, g in P.sort_values("game_date").groupby("player_id")}
    rows = []
    Ei = E.set_index(["game_id", "team_id", "player_id"])
    proj_e = pd.Series(mins["TIT+AUS_D"], index=Ei.index); v3_e = pd.Series(mins["V3"], index=Ei.index)
    Ai = A.set_index(["game_id", "team_id", "player_id"])
    decl = set(zip(F.loc[F.decl_out.fillna(False).astype(bool), "game_id"], F.loc[F.decl_out.fillna(False).astype(bool), "team_id"],
                   F.loc[F.decl_out.fillna(False).astype(bool), "player_id"]))
    for (tid, season), tg in t.groupby(["team_id", "season_label"]):
        gids = tg.game_id.tolist(); dts = tg.game_date.tolist()
        for i, (gid, d) in enumerate(zip(gids, dts)):
            win = gids[max(0, i - 10):i]
            prev = set().union(*[played.get((x, tid), set()) for x in win]) if i else set()
            now = played.get((gid, tid), set())
            for pid in prev | now:
                key = (gid, tid, pid)
                streak = 0
                for x in reversed(win):
                    if pid in played.get((x, tid), set()):
                        break
                    streak += 1
                if pid not in now and key in decl:
                    continue
                if pid in now and key in Ei.index:
                    rows.append((gid, tid, pid, season, d, True, float(proj_e[key]), float(v3_e[key]), float(Ei.loc[key, "minutes_numeric"]), streak)); continue
                if pid in now and key in Ai.index:
                    a = Ai.loc[key]
                    rows.append((gid, tid, pid, season, d, False, float(a.aux_com_tit), float(a.aux_com_tit), float(a.minutes_numeric), streak)); continue
                if pid in now:
                    continue                                   # jogou mas sem titular conhecido: fora da conta
                hd, ht, he, hs = hist[pid]
                j = np.searchsorted(hd, np.datetime64(d)) - 1
                if j < 0 or int(ht[j]) != tid:
                    continue
                v3 = float(he[j]); sr = float(hs[j]) if np.isfinite(hs[j]) else 0.0
                big = float(v3 >= W["big"]); dst = 0.0 - sr
                pm = float(np.clip(md.pred_lin(mods["TIT"], np.array([[v3, big * dst, (1 - big) * dst, dst]])), 0, 48)[0])
                rows.append((gid, tid, pid, season, d, False, pm, v3, 0.0, streak))
    T = pd.DataFrame(rows, columns=["game_id", "team_id", "player_id", "season_label", "game_date", "eleg", "proj", "v3", "real", "streak"])
    # chance de jogar pela sequência de jogos perdidos (ajustada em 2025-26 nov–jan, sem quem estreia)
    T["sb"] = T.streak.clip(upper=5)
    aj = T.season_label.isin(PER["VALID"]) & (T.game_date < "2026-02-01")
    if SMOKE:
        aj = T.game_date < "2026-02-01"
    pp = (T[aj].real > 0).groupby(T[aj].sb).mean()
    T["pplay"] = T.sb.map(pp).fillna(0.5)
    OUT["chance_de_jogar_por_jogos_perdidos"] = {int(k): float(v) for k, v in pp.items()}
    return T


# ------------------------------------------------------------------ horários
def esc_files(records):
    fs = sorted(glob.glob(str(Path(records) / "reports" / "*" / "BDH_*_ESCALACAO_*.json")))
    return fs


def timing(records, E, mods, MC, out):
    import disponibilidade as DSP
    fs = esc_files(records)
    rows, agree = [], []
    days = sorted({Path(f).parent.name for f in fs})
    for d in days:
        q = (E.game_date == pd.Timestamp(d)).to_numpy()
        if not q.any():
            continue
        X = E[q].copy()
        for mode in ("PRELIMINAR", "T60", "T30", "T15"):
            ff = sorted(f for f in fs if Path(f).parent.name == d and f"_{mode}_ESCALACAO_" in f)
            if not ff:
                continue
            esc = {}                                   # por time: a última coleta deste horário com o jogo ainda não iniciado
            for f1 in ff:
                for tid, tt in DSP.times_escalacao(json.loads(Path(f1).read_text(encoding="utf-8"))).items():
                    if str(tt.get("game_status")) == "1" and tt["titulares"]:
                        esc[tid] = tt
            stm, status = [], []
            for tid, pid in zip(X.team_id, X.player_id):
                tt = esc.get(int(tid))
                if not tt or not tt["titulares"]:
                    stm.append(np.nan); status.append("sem escalação"); continue
                stm.append(1.0 if int(pid) in tt["titulares"] else 0.0); status.append(tt["status"] or "?")
            X["stm"], X["status_m"] = stm, status
            k = X.stm.notna()
            Y = X[k].copy()
            Y["dst"] = Y.stm - Y.st_rec
            Y["big_dst"], Y["sm_dst"] = Y.big * Y.dst, (1 - Y.big) * Y.dst
            pm = np.clip(md.pred_lin(mods["TIT"], Y[MC["TIT"]].to_numpy(float)), 0, 48)
            Yr = Y.copy(); Yr["dst"] = Yr.st - Yr.st_rec; Yr["big_dst"], Yr["sm_dst"] = Yr.big * Yr.dst, (1 - Yr.big) * Yr.dst
            pr = np.clip(md.pred_lin(mods["TIT"], Yr[MC["TIT"]].to_numpy(float)), 0, 48)
            yv = Y.minutes_numeric.to_numpy(float)
            rows.append(dict(data=d, horario=mode, n=int(k.sum()), confirmados=float((Y.status_m == "Confirmed").mean()),
                             mae_V3=float(np.abs(Y.v3_min - yv).mean()), mae_tit_horario=float(np.abs(pm - yv).mean()),
                             mae_tit_realizada=float(np.abs(pr - yv).mean()),
                             titular_horario_igual_realizado=float((Y.stm == Y.st).mean()),
                             mudancas_previstas=int((Y.dst.abs() >= W["thr"]).sum()), mudancas_realizadas=int(((Y.st - Y.st_rec).abs() >= W["thr"]).sum())))
            for stt in ("Expected", "Confirmed"):
                Z = Y[Y.status_m == stt]
                if len(Z):
                    agree.append(dict(data=d, horario=mode, status=stt, n=int(len(Z)), titulares_previstos=int((Z.stm == 1).sum()),
                                      titulares_errados=int(((Z.stm == 1) & (Z.st == 0)).sum()), concordancia=float((Z.stm == Z.st).mean())))
    pd.DataFrame(rows).to_csv(out / "horarios.csv", index=False, float_format="%.4f")
    pd.DataFrame(agree).to_csv(out / "horarios_concordancia.csv", index=False, float_format="%.4f")
    if rows:
        R = pd.DataFrame(rows)
        OUT["horarios"] = R.groupby("horario").apply(lambda x: dict(n=int(x.n.sum()), mae_V3=float((x.mae_V3 * x.n).sum() / x.n.sum()),
                                                                     mae_tit=float((x.mae_tit_horario * x.n).sum() / x.n.sum()),
                                                                     mae_tit_realizada=float((x.mae_tit_realizada * x.n).sum() / x.n.sum()),
                                                                     igual_realizado=float((x.titular_horario_igual_realizado * x.n).sum() / x.n.sum())),
                                                     include_groups=False).to_dict()
    log("horários prontos", len(rows))


# ------------------------------------------------------------------ mercado
def market(records, E, DIST, regimes, NAME, out):
    import book_audit as BA
    from odds_compare import name_key
    days = sorted({Path(f).parent.name for f in glob.glob(str(Path(records) / "reports" / "*" / "BDH_*_ODDS_RAW_*.json"))})
    fitm, tgt, _, _ = regimes["EXPLORADA"]
    rows = []
    E = E.assign(key=[name_key(NAME.get(int(i), "")) for i in E.player_id], idx=np.arange(len(E)))
    for d in days:
        mk = BA.load_market(Path(records) / "reports" / d)
        if mk.empty:
            continue
        X = E[(E.game_date == pd.Timestamp(d)).to_numpy() & tgt]
        if X.empty:
            continue
        J = X.merge(mk, on="key")
        for r in J.itertuples():
            rows.append(dict(data=d, idx=r.idx, metric=r.metric, line=r.line, odd_over=r.odd_over, odd_under=r.odd_under, grupo=r.grupo))
    if not rows:
        log("mercado: sem casamentos"); return
    Mk = pd.DataFrame(rows).dropna(subset=["line", "odd_over", "odd_under"])
    res = []
    out_rows = []
    for s in M:
        Q = Mk[Mk.metric == s]
        if Q.empty:
            continue
        idx = Q.idx.to_numpy()
        y = E[s].to_numpy(float)[idx]
        keep = y != Q.line.to_numpy()
        Q, idx, y = Q[keep], idx[keep], y[keep]
        yb = (y > Q.line.to_numpy()).astype(float)
        pb = np.array([BA.no_vig(o, u) for o, u in zip(Q.odd_over, Q.odd_under)], float)
        mask = np.zeros(len(E), bool); mask[idx] = True
        P = {}
        for k in ("V3", "TIT", "TIT+AUS_D"):
            Dd = DIST[("EXPLORADA", s, k)]
            kind, o = Dd["obj"]
            P[k] = o.prob_over(Dd["mean"][idx], Q.line.to_numpy())
        for lab, pp in (("Casa (sem margem)", pb), ("V7.1 original", P["V3"]), ("Titularidade (realizada)", P["TIT"]),
                        ("Titularidade + declarada", P["TIT+AUS_D"])):
            ok = np.isfinite(pp)
            br, ll = L.prob_metrics(pp[ok], yb[ok])
            res.append(dict(metrica=s, fonte=lab, n=int(ok.sum()), brier=br, logloss=ll, prob_media=float(pp[ok].mean()), taxa_over=float(yb[ok].mean())))
        for lab, pp in (("V7.1 original", P["V3"]), ("Titularidade + declarada", P["TIT+AUS_D"])):
            side_over = pp - pb >= 0.05; side_under = pb - pp >= 0.05
            for side, sm, odd, hit in (("over", side_over, Q.odd_over.to_numpy(), yb == 1), ("under", side_under, Q.odd_under.to_numpy(), yb == 0)):
                if sm.sum():
                    res.append(dict(metrica=s, fonte=f"{lab}: lado {side} com vantagem ≥ 5 p.p.", n=int(sm.sum()), acerto=float(hit[sm].mean()),
                                    esperado_casa=float((pb if side == 'over' else 1 - pb)[sm].mean()), retorno=float((np.where(hit[sm], odd[sm] - 1, -1)).mean())))
        out_rows.append(pd.DataFrame(dict(metrica=s, data=Q.data.to_numpy(), grupo=Q.grupo.to_numpy(), linha=Q.line.to_numpy(), real=y, p_casa=pb,
                                          p_v71=P["V3"], p_tit=P["TIT"], p_tit_decl=P["TIT+AUS_D"])))
    pd.DataFrame(res).to_csv(out / "mercado.csv", index=False, float_format="%.4f")
    if out_rows:
        C = pd.concat(out_rows)
        C.to_csv(out / "mercado_casos.csv", index=False, float_format="%.4f")
        C["y"] = (C.real > C.linha).astype(float)
        bg = []
        for gname, g in C.groupby("grupo"):
            bg.append(dict(grupo=gname, n=len(g), over_real=float(g.y.mean()), **{f"brier_{k}": float(((g[k] - g.y) ** 2).mean()) for k in ("p_casa", "p_v71", "p_tit", "p_tit_decl")}))
        pd.DataFrame(bg).to_csv(out / "mercado_por_grupo.csv", index=False, float_format="%.4f")
    OUT["mercado_dias"] = days
    log("mercado pronto", len(res))


if __name__ == "__main__":
    main()
