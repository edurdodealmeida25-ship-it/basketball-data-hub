"""E1 retrospectivo — minutos pela escalação confirmada. Só pesquisa: não altera motor, registros ou operação.

Regra congelada em research/e1/e1_params.json e PREREGISTRO_E1.md. A titularidade do jogo é conhecida
no T-30 (escalação confirmada da NBA); o histórico usa o flag de titular da ESPN como substituto.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from challengers import bdh_io, features as ft, model as md  # noqa: E402

M = md.M
HERE = Path(__file__).resolve().parent


def boot(a, b, dates, reps, seed):
    df = pd.DataFrame(dict(a=a, b=b, d=dates)).groupby("d").agg(a=("a", "sum"), b=("b", "sum"), n=("a", "size"))
    A, B, N = df.a.to_numpy(), df.b.to_numpy(), df.n.to_numpy()
    idx = np.random.default_rng(seed).integers(0, len(A), size=(reps, len(A)))
    pct = 100 * (A[idx].sum(1) - B[idx].sum(1)) / B[idx].sum(1)
    return float(100 * (A.sum() - B.sum()) / B.sum()), float(np.quantile(pct, .025)), float(np.quantile(pct, .975))


def cmp(pv, pr, y, dates, P):
    ea, eb = np.abs(pv - y), np.abs(pr - y)
    d, lo, hi = boot(ea, eb, dates, P["bootstrap"]["reps"], P["bootstrap"]["seed"])
    return dict(n=int(len(y)), mae_ref=float(eb.mean()), mae=float(ea.mean()), pct=d, lo=lo, hi=hi)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--starters", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--smoke", action="store_true", help="teste local com 2 temporadas (não vale como resultado)")
    z = ap.parse_args()
    P = json.load(open(HERE / "e1_params.json"))
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    p = bdh_io.standardize(bdh_io.read_any(z.players), "players")
    t = bdh_io.standardize(bdh_io.read_any(z.teams), "teams")
    F, R = ft.build(p, t)
    key = ["game_id", "team_id", "player_id"]
    F = F.merge(pd.concat([R[key], ft.redistribution(R, None, oracle=True).add_suffix("_or")], axis=1), on=key, how="left")
    for c in ("redis_min", "rel_tsa", "rel_ast", "rel_reb"):
        F[c] = 0.0
    F = md.prep(F)
    F["game_date"] = pd.to_datetime(F.game_date).dt.normalize()

    # titularidade em todas as aparições (antes do filtro de elegibilidade), para a janela recente
    S = pd.read_parquet(z.starters)
    S["game_date"] = pd.to_datetime(S.game_date).dt.normalize()
    S = S.drop_duplicates(["game_date", "team_id", "player_id"])
    F = F.merge(S[["game_date", "team_id", "player_id", "starter"]], on=["game_date", "team_id", "player_id"], how="left")
    F["st"] = F.starter.map({True: 1.0, False: 0.0})
    W = P["titularidade"]
    F = F.sort_values(["player_id", "game_date", "game_id"]).reset_index(drop=True)
    g = F.groupby(["player_id", "season_label"]).st
    F["st_L5"] = g.transform(lambda x: x.shift().rolling(W["janela_recente"], min_periods=W["min_periods"]).mean())
    F["st_last"] = g.shift()
    elig = (F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna() & (F.minutes_numeric > 0)
    E = F[elig].reset_index(drop=True)
    cov_elig = float(E.st.notna().mean())
    E = E[E.st.notna()].reset_index(drop=True)
    E["st_rec"] = E.st_L5.fillna(E.st_last).fillna(E.st)
    E["dst"] = E.st - E.st_rec
    E["big"] = (E.v3_min >= W["papel_grande_v3_min"]).astype(float)
    E["big_dst"], E["sm_dst"] = E.big * E.dst, (1 - E.big) * E.dst
    # placebo: titularidade embaralhada dentro do time-jogo (mesmos 5 titulares por time, atribuídos ao acaso)
    rng = np.random.default_rng(11)
    E["stp"] = E.groupby(["game_id", "team_id"]).st.transform(lambda x: rng.permutation(x.to_numpy()))
    E["dstp"] = E.stp - E.st_rec
    E["big_dstp"], E["sm_dstp"] = E.big * E.dstp, (1 - E.big) * E.dstp
    E["prom"] = (E.dst >= W["mudou_abs_dst"]).astype(float)
    # taxa da temporada × minutos (referência simples)
    E = E.sort_values(["player_id", "game_date", "game_id"]).reset_index(drop=True)
    Fs = F.sort_values(["player_id", "game_date", "game_id"])
    gg = Fs.groupby(["player_id", "season_label"])
    Fs = Fs.assign(pts_rate=gg.pts.transform(lambda x: x.shift().cumsum()) / gg.minutes_numeric.transform(lambda x: x.shift().cumsum()))
    E = E.merge(Fs[key + ["pts_rate"]], on=key, how="left")

    per = P["periodos"]
    sl = E.season_label.to_numpy()
    if z.smoke:
        dev = (sl == "2025-26") & (E.game_date < "2026-02-01").to_numpy()
        val = (sl == "2025-26") & ~dev
        tst = sl == "2026-27"
    else:
        dev, val = np.isin(sl, per["DESENV"]), np.isin(sl, per["VALID"])
        tst = np.isin(sl, per["TESTE"]) & (E.game_date <= per["TESTE_ate"]).to_numpy()
    regimes = {"VALID": (dev, val), "TESTE": (dev | val, tst)}
    y_min = E.minutes_numeric.to_numpy(float)
    dates = E.game_date.to_numpy()

    # minutos: ajustados só no DESENV
    mins, coefs = {}, {}
    for name, cols in P["variantes_minutos"].items():
        X = E[cols].to_numpy(float)
        if name == "BASE":
            mins[name] = E.v3_min.to_numpy(float)
            continue
        m = md.fit_lin(X[dev], y_min[dev])
        mins[name] = np.clip(md.pred_lin(m, X), 0, 48)
        coefs[name] = dict(b0=float(m["b0"]), **{c: float(b / s) for c, b, s in zip(cols, m["b"], m["sd"])})
    # modelos congelados para a sombra prospectiva (mesmos ajustes do regime TESTE; não mudam o resultado acima)
    ser = lambda m: dict(mu=[float(x) for x in m["mu"]], sd=[float(x) for x in m["sd"]], b=[float(x) for x in m["b"]], b0=float(m["b0"]))
    frozen = dict(minutos={}, producao={})
    for name in ("TIT",):
        cols = P["variantes_minutos"][name]
        frozen["minutos"][name] = dict(cols=cols, **ser(md.fit_lin(E[cols].to_numpy(float)[dev], y_min[dev])))
    fz = dev | val
    for name in ("BASE", "TIT"):
        for s in M:
            Xd = md.stat_matrix(E, s, pd.Series(mins[name], index=E.index), ["decomp"])
            frozen["producao"][f"{name}_{s}"] = dict(cols=list(Xd.columns), **ser(md.fit_lin(Xd.to_numpy(float)[fz], E[s].to_numpy(float)[fz])))
    frozen["ajuste"] = dict(minutos="DESENV", producao="DESENV+VALID", n_desenv=int(dev.sum()), n_desenv_valid=int(fz.sum()))
    json.dump(frozen, open(out / "e1_congelado.json", "w"), indent=1)
    # produção: V7.1 média (v3 + decomp) com os minutos de cada variante
    prod = {}
    for reg, (fit, tgt) in regimes.items():
        for s in M:
            y = E[s].to_numpy(float)
            for name in list(mins) + ["TIT+TAXA"]:
                mv = mins["TIT" if name == "TIT+TAXA" else name]
                Xd = md.stat_matrix(E, s, pd.Series(mv, index=E.index), ["decomp"])
                if name == "TIT+TAXA":
                    Xd = Xd.assign(prom_decomp=Xd["decomp"] * E.prom)
                X = Xd.to_numpy(float)
                prod[(reg, s, name)] = np.clip(md.pred_lin(md.fit_lin(X[fit], y[fit]), X), 0, None)
    # avaliação
    rows = []
    seg = {"todos": np.ones(len(E), bool), "mudou_titularidade": (E.dst.abs() >= W["mudou_abs_dst"]).to_numpy(),
           "manteve": (E.dst.abs() < W["mudou_abs_dst"]).to_numpy(), "papel_grande": E.big.to_numpy() == 1,
           "papel_menor": E.big.to_numpy() == 0}
    for reg, (fit, tgt) in regimes.items():
        for sg, mk in seg.items():
            q = tgt & mk
            if q.sum() < 50:
                continue
            for name in mins:
                if name == "BASE":
                    continue
                rows.append(dict(periodo=reg, segmento=sg, metrica="min", variante=name, ref="V3",
                                 **cmp(mins[name][q], mins["BASE"][q], y_min[q], dates[q], P)))
            for s in M:
                y = E[s].to_numpy(float)
                for name in [n for n in list(mins) + ["TIT+TAXA"] if n != "BASE"]:
                    rows.append(dict(periodo=reg, segmento=sg, metrica=s, variante=name, ref="V7.1",
                                     **cmp(prod[(reg, s, name)][q], prod[(reg, s, "BASE")][q], y[q], dates[q], P)))
            # referência simples: taxa da temporada × minutos
            ok = q & E.pts_rate.notna().to_numpy()
            y = E.pts.to_numpy(float)
            r = E.pts_rate.to_numpy(float)
            for name in ("TIT", "TIT+AUS"):
                rows.append(dict(periodo=reg, segmento=sg, metrica="pts", variante=f"taxa×min {name}", ref="taxa×min V3",
                                 **cmp(r[ok] * mins[name][ok], r[ok] * mins["BASE"][ok], y[ok], dates[ok], P)))
    G = pd.DataFrame(rows)
    G.to_csv(out / "e1_resultados.csv", index=False, float_format="%.4f")

    def get(reg, met, var, sg="todos"):
        r = G[(G.periodo == reg) & (G.metrica == met) & (G.variante == var) & (G.segmento == sg)]
        return r.iloc[0].to_dict() if len(r) else None

    C = P["criterios_sucesso"]
    # escolha só no VALID
    cands = ["TIT", "TIT+AUS", "TIT+TAXA"]
    choice = min(cands, key=lambda v: get("VALID", "pts", v)["pct"])
    min_var = "TIT+AUS" if choice == "TIT+AUS" else "TIT"
    verdict = {}
    for reg in ("VALID", "TESTE"):
        mn, pt = get(reg, "min", min_var), get(reg, "pts", choice)
        aus = get(reg, "min", "AUS")
        # ganho além da ausência: TIT+AUS contra AUS (sempre medido assim)
        beyond = get(reg, "min", "TIT+AUS")["pct"] - aus["pct"]
        plc = get(reg, "min", "PLACEBO")
        verdict[reg] = dict(
            minutos=dict(pct=mn["pct"], ic=[mn["lo"], mn["hi"]], passa=bool(mn["pct"] <= C["minutos_pct_max"] and mn["hi"] < 0)),
            pontos=dict(pct=pt["pct"], ic=[pt["lo"], pt["hi"]], passa=bool(pt["pct"] <= C["pts_pct_max"] and pt["hi"] < 0)),
            alem_ausencia_pp=dict(valor=-beyond, passa=bool(-beyond >= C["ganho_alem_ausencia_pp_min"])),
            placebo=dict(pct=plc["pct"], fracao_do_ganho=float(plc["pct"] / mn["pct"]) if mn["pct"] < 0 else None,
                         passa=bool(mn["pct"] < 0 and plc["pct"] / mn["pct"] < 0.5)),
            n=mn["n"])
    tit_valid = get("VALID", "min", "TIT")
    rejeicoes = {
        "ic_minutos_teste_cruza_zero": bool(verdict["TESTE"]["minutos"]["ic"][1] >= 0),
        "so_com_ausencia": bool(not (tit_valid["pct"] <= C["minutos_pct_max"] and tit_valid["hi"] < 0)),
        "placebo_ge_50pct": bool(not (verdict["VALID"]["placebo"]["passa"] and verdict["TESTE"]["placebo"]["passa"])),
    }
    cj = Path(z.starters).with_name("starters_cobertura.json")
    cobert = json.load(open(cj)) if cj.exists() else {}
    seas_used = ["2025-26", "2026-27"] if z.smoke else per["DESENV"] + per["VALID"] + per["TESTE"]
    rejeicoes["cobertura_casamento_lt_99pct"] = bool(any(cobert.get(x, {}).get("cobertura", 0) < 0.99 for x in seas_used))
    sucesso = all(verdict[r][k]["passa"] for r in verdict for k in ("minutos", "pontos", "alem_ausencia_pp")) and not any(rejeicoes.values())
    res = dict(smoke=z.smoke, escolha_valid=choice, minutos_da_escolha=min_var, veredito=verdict, rejeicoes=rejeicoes,
               sucesso_retrospectivo=sucesso, cobertura_titularidade_elegiveis=cov_elig, cobertura_casamento=cobert,
               n=dict(DESENV=int(dev.sum()), VALID=int(val.sum()), TESTE=int(tst.sum())),
               taxa_mudanca_titularidade={reg: float((np.abs(E.dst.to_numpy()[tgt]) >= W["mudou_abs_dst"]).mean()) for reg, (_, tgt) in regimes.items()},
               coeficientes_minutos=coefs)
    json.dump(res, open(out / "e1_resultado.json", "w"), indent=1, ensure_ascii=False)
    print(json.dumps(res, indent=1, ensure_ascii=False))
    show = G[(G.segmento == "todos")][["periodo", "metrica", "variante", "n", "mae_ref", "mae", "pct", "lo", "hi"]]
    print(show.round(3).to_string(index=False))
    with open(out / "RESULTADO.md", "w") as f:
        f.write(f"# E1 retrospectivo — resultado{' (SMOKE, não vale)' if z.smoke else ''}\n\n")
        f.write(f"Escolha no VALID: **{choice}** (minutos de {min_var}). Sucesso retrospectivo: **{'SIM' if sucesso else 'NÃO'}**.\n\n")
        f.write("Rejeições: " + ", ".join(f"{k}={v}" for k, v in rejeicoes.items()) + "\n\n")
        f.write(f"Cobertura da titularidade nos elegíveis: {cov_elig:.4f}\n\n")
        f.write("```\n" + show.round(3).to_string(index=False) + "\n```")
        f.write("\n")


if __name__ == "__main__":
    main()
