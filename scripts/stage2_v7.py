"""BDH V7.1 experimental — variantes independentes por métrica, desempenho segmentado,
calibração por métrica e auditoria de participação.

Regras desta etapa:
- V3 preservado; nada é promovido. A redistribuição automática por ausências anteriores está desativada.
- Toda escolha (variante por métrica, método de intervalo) usa SÓ a validação 2025-26.
- O holdout 2026-27 já foi consultado na etapa anterior: aqui aparece apenas como informação,
  nunca como critério. A confirmação passa a ser feita em rodadas prospectivas novas.
- Variantes com sufixo * usam disponibilidade conhecida depois do jogo (cenário de status conhecido):
  servem para dimensionar projeções condicionais, não são teste válido de previsão.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from challengers import audit, bdh_io, features as ft, model as md   # noqa: E402

M = md.M
S0, S1, VALID, HOLD = "2023-24", "2024-25", "2025-26", "2026-27"
VARIANTS = {"DEC": ("v3", ["decomp"]), "DEF": ("v3", ["def"]), "FUNC": ("v3", ["func"]), "CTX": ("v3", ["ctx"]),
            "SIM": ("v3", ["sim"]), "H2H": ("v3", ["h2h"]),
            "DEC+DEF": ("v3", ["decomp", "def"]), "DEC+FUNC": ("v3", ["decomp", "func"]), "DEC+CTX": ("v3", ["decomp", "ctx"]),
            "DEC+SIM": ("v3", ["decomp", "sim"]), "DEC+H2H": ("v3", ["decomp", "h2h"]),
            "DEC+DISP*": ("cond", ["decomp", "redis_oracle"])}
REF = {k: ("DEC" if k.startswith("DEC+") else "V3") for k in VARIANTS}
REL_MIN = 0.005      # relevância prática mínima: 0,5% do erro do V3 por componente (fixado a priori)


def boot(a, b, dates, root=False, reps=400, seed=7):
    df = pd.DataFrame(dict(a=a, b=b, d=dates)).groupby("d").agg(a=("a", "sum"), b=("b", "sum"), n=("a", "size"))
    A, B, N = df.a.to_numpy(), df.b.to_numpy(), df.n.to_numpy()
    if len(A) < 5:
        return float("nan"), float("nan"), float("nan"), float("nan")
    idx = np.random.default_rng(seed).integers(0, len(A), size=(reps, len(A)))
    f = (lambda x, n: np.sqrt(x / n)) if root else (lambda x, n: x / n)
    dl = f(A[idx].sum(1), N[idx].sum(1)) - f(B[idx].sum(1), N[idx].sum(1))
    return float(f(A.sum(), N.sum()) - f(B.sum(), N.sum())), float(np.quantile(dl, .025)), float(np.quantile(dl, .975)), float(dl.std())


def compare(pv, pr, y, dates):
    r = dict(n=int(len(y)), mae_ref=float(np.abs(pr - y).mean()), rmse_ref=float(np.sqrt(((pr - y) ** 2).mean())), bias_ref=float((pr - y).mean()),
             mae=float(np.abs(pv - y).mean()), rmse=float(np.sqrt(((pv - y) ** 2).mean())), bias=float((pv - y).mean()),
             desloc_medio=float(np.abs(pv - pr).mean()))
    r["d_mae"], r["mae_lo"], r["mae_hi"], r["mae_se"] = boot(np.abs(pv - y), np.abs(pr - y), dates)
    r["d_rmse"], r["rmse_lo"], r["rmse_hi"], r["rmse_se"] = boot((pv - y) ** 2, (pr - y) ** 2, dates, root=True)
    return r


def segments(E, tr):
    """Cortes definidos só com informação pré-jogo; limiares numéricos vêm do treino."""
    seg = {}
    for r in [c for c in E.columns if c.startswith("role_")]:
        seg[("funcao", r[5:])] = E[r].to_numpy()
    seg[("funcao", "sem_funcao_estatistica")] = ~E[[c for c in E.columns if c.startswith("role_") and not c.startswith("role_px_")]].any(axis=1).to_numpy()
    seg[("minutos_projetados", "<20")] = (E.v3_min < 20).to_numpy()
    seg[("minutos_projetados", "20-28")] = ((E.v3_min >= 20) & (E.v3_min < 28)).to_numpy()
    seg[("minutos_projetados", "28+")] = (E.v3_min >= 28).to_numpy()
    rk = E.groupby(["game_id", "team_id"]).v3_min.rank(ascending=False, method="first")
    seg[("titularidade_proxy", "top5_minutos_do_time")] = (rk <= 5).to_numpy()
    seg[("titularidade_proxy", "demais")] = (rk > 5).to_numpy()
    chg = (E.regime.abs() >= 5) | (((E.rL5_tsa - E.r_tsa).abs() / E.r_tsa.replace(0, np.nan)) >= 0.25)
    seg[("mudanca_recente_funcao", "mudou")] = chg.fillna(False).to_numpy()
    seg[("mudanca_recente_funcao", "estavel")] = ~chg.fillna(False).to_numpy()
    seg[("volume_uso", "alto(>=25%)")] = (E.usg_e10 >= .25).to_numpy()
    seg[("volume_uso", "medio")] = ((E.usg_e10 >= .18) & (E.usg_e10 < .25)).to_numpy()
    seg[("volume_uso", "baixo(<18%)")] = (E.usg_e10 < .18).to_numpy()
    q = lambda c, p: float(E.loc[tr, c].quantile(p))
    w = E.h2h_w
    seg[("confronto_direto", "sem_jogo_anterior")] = (E.h2h_n == 0).to_numpy()
    seg[("confronto_direto", "1-2_jogos")] = ((E.h2h_n >= 1) & (E.h2h_n <= 2)).to_numpy()
    seg[("confronto_direto", "3+_jogos")] = (E.h2h_n >= 3).to_numpy()
    seg[("confronto_direto", "peso_contextual_alto(q75)")] = (w >= float(E.loc[tr & (w > 0), "h2h_w"].quantile(.75))).to_numpy()
    seg[("similaridade", "peso_alto(q75)")] = (E.sim_w >= q("sim_w", .75)).to_numpy()
    seg[("similaridade", "peso_baixo(q25)")] = (E.sim_w <= q("sim_w", .25)).to_numpy()
    seg[("disponibilidade*", "mudanca_forte(|Δmin|>=2)")] = (E.redis_min_or.abs() >= 2).to_numpy()
    seg[("disponibilidade*", "mudanca_fraca(|Δmin|<0.5)")] = (E.redis_min_or.abs() < .5).to_numpy()
    per_metric = {}
    for s in M:
        d = {}
        t1, t2 = q("dfac_" + s, 1 / 3), q("dfac_" + s, 2 / 3)
        d[("adversario", "cede_pouco")] = (E["dfac_" + s] <= t1).to_numpy()
        d[("adversario", "medio")] = ((E["dfac_" + s] > t1) & (E["dfac_" + s] < t2)).to_numpy()
        d[("adversario", "cede_muito")] = (E["dfac_" + s] >= t2).to_numpy()
        dv = (E["dfac_" + s] - 1).abs()
        d[("sinal_concessao", "forte(|desvio|>=5%)")] = (dv >= .05).to_numpy()
        d[("sinal_concessao", "fraco(<2%)")] = (dv < .02).to_numpy()
        d[("sinal_similaridade", "forte(q90)")] = (E["sim_" + s].abs() >= float(E.loc[tr, "sim_" + s].abs().quantile(.9))).to_numpy()
        d[("sinal_confronto", "forte(q90)")] = (E["h2h_" + s].abs() >= float(E.loc[tr, "h2h_" + s].abs().quantile(.9))).to_numpy()
        per_metric[s] = d
    return seg, per_metric


def interval_eval(lo, hi, y):
    lo, hi = np.ceil(lo - 1e-9), np.floor(hi + 1e-9)       # resultado é inteiro: faixa efetiva
    return float(((y >= lo) & (y <= hi)).mean()), float((hi - lo).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--out", default="runs/v7_stage2"); ap.add_argument("--cache")
    z = ap.parse_args()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    p = bdh_io.standardize(bdh_io.read_any(z.players), "players")
    t = bdh_io.standardize(bdh_io.read_any(z.teams), "teams")
    if z.cache and Path(z.cache + ".F.parquet").exists():
        F, R = pd.read_parquet(z.cache + ".F.parquet"), pd.read_parquet(z.cache + ".R.parquet")
    else:
        F, R = ft.build(p, t)
        if z.cache:
            F.to_parquet(z.cache + ".F.parquet"); R.to_parquet(z.cache + ".R.parquet")
    key = ["game_id", "team_id", "player_id"]
    # só o cenário de status conhecido (quem jogou); o proxy por ausências anteriores NÃO é usado
    F = F.merge(pd.concat([R[key], ft.redistribution(R, None, oracle=True).add_suffix("_or")], axis=1), on=key, how="left")
    for c in ("redis_min", "rel_tsa", "rel_ast", "rel_reb"):
        F[c] = 0.0
    F = md.prep(F)
    elig = (F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna()
    E = F[elig].reset_index(drop=True)
    sl = E.season_label.to_numpy()
    regimes = {"calibracao": (sl == S0, sl == S1), "validacao": (np.isin(sl, [S0, S1]), sl == VALID), "holdout": (sl != HOLD, sl == HOLD)}
    dates = E.game_date.to_numpy()
    P = {}
    ymin = E.minutes_numeric.to_numpy(float)
    for reg, (fit, tgt) in regimes.items():
        Xc = E[["v3_min", "redis_min_or"]].to_numpy(float)
        mins = {"v3": E.v3_min.to_numpy(), "cond": np.clip(md.pred_lin(md.fit_lin(Xc[fit], ymin[fit]), Xc), 0, 48)}
        P[(reg, "min", "V3")], P[(reg, "min", "COND*")] = mins["v3"], mins["cond"]
        for s in M:
            P[(reg, s, "V3")] = E["v3_" + s].to_numpy()
            y = E[s].to_numpy(float)
            for name, (mv, groups) in VARIANTS.items():
                X = md.stat_matrix(E, s, pd.Series(mins[mv], index=E.index), groups).to_numpy(float)
                P[(reg, s, name)] = np.clip(md.pred_lin(md.fit_lin(X[fit], y[fit]), X), 0, None)
    # 1) comparação global por métrica
    rows = []
    for reg in ("validacao", "holdout"):
        tgt = regimes[reg][1]
        for s in M:
            y = E[s].to_numpy(float)[tgt]
            for name in VARIANTS:
                for ref in dict.fromkeys(["V3", REF[name]]):
                    rows.append(dict(alvo=reg, metrica=s, variante=name, ref=ref, **compare(P[(reg, s, name)][tgt], P[(reg, s, ref)][tgt], y, dates[tgt])))
        rows.append(dict(alvo=reg, metrica="minutos", variante="COND*", ref="V3", **compare(P[(reg, "min", "COND*")][tgt], P[(reg, "min", "V3")][tgt], ymin[tgt], dates[tgt])))
    G = pd.DataFrame(rows)
    G["ganho_rel_rmse"] = -G.d_rmse / G.rmse_ref
    G["ganho_rel_mae"] = -G.d_mae / G.mae_ref
    G["n_para_confirmar_rmse"] = (G.n * (1.96 * G.rmse_se / G.d_rmse.abs()) ** 2).round()
    G["n_para_confirmar_mae"] = (G.n * (1.96 * G.mae_se / G.d_mae.abs()) ** 2).round()
    G.to_csv(out / "variants.csv", index=False)
    # 2) escolha por métrica — só validação; componente entra se o ganho é significativo E >= 0,5% do erro do V3
    v = G[G.alvo == "validacao"]
    choice = {}
    for s in M:
        g = lambda name, ref: v[(v.metrica == s) & (v.variante == name) & (v.ref == ref)].iloc[0]
        base = g("DEC", "V3")
        ok = lambda r: bool(r.rmse_hi < 0 and -r.d_rmse / base.rmse_ref >= REL_MIN)
        pick = "DEC" if ok(base) else "V3"
        notes = []
        if pick == "DEC":
            adds = [(n, g(n, "DEC")) for n in ("DEC+DEF", "DEC+FUNC", "DEC+CTX", "DEC+SIM", "DEC+H2H")]
            passed = [(n, r) for n, r in adds if ok(r)]
            if passed:
                pick = min(passed, key=lambda x: x[1].d_rmse)[0]
            notes = [f"{n}: ΔRMSE {r.d_rmse:+.4f} ({-100*r.d_rmse/base.rmse_ref:.2f}% do erro; IC {r.rmse_lo:+.4f} a {r.rmse_hi:+.4f})" for n, r in adds]
        fin = g(pick, "V3") if pick != "V3" else None
        choice[s] = dict(candidata=pick, criterio="ΔRMSE significativo e >= 0,5% do erro do V3 por componente, na validação",
                         mae_piora_significativa=bool(fin is not None and fin.mae_lo > 0), componentes_testados=notes)
    # 3) desempenho segmentado
    tr = np.isin(sl, [S0, S1])
    seg, per_metric = segments(E, pd.Series(tr, index=E.index))
    srows = []
    for reg in ("validacao", "holdout"):
        tgt = regimes[reg][1]
        for s in M:
            y = E[s].to_numpy(float)
            for (corte, nivel), mask in {**seg, **per_metric[s]}.items():
                k = tgt & mask
                if k.sum() < 200:
                    continue
                for name in ("DEC", "DEC+DEF", "DEC+FUNC", "DEC+CTX", "DEC+SIM", "DEC+H2H", "DEC+DISP*"):
                    srows.append(dict(alvo=reg, corte=corte, nivel=nivel, metrica=s, variante=name, ref=REF[name],
                                      **compare(P[(reg, s, name)][k], P[(reg, s, REF[name])][k], y[k], dates[k])))
    Sg = pd.DataFrame(srows)
    Sg.to_csv(out / "segments.csv", index=False)
    # 4) incerteza por métrica: calibrada em 2024-25 (previsões fora da amostra), testada na validação
    crow, mrow = [], []
    for test, calib in (("validacao", "calibracao"), ("holdout", "validacao")):
        ct, tt = regimes[calib][1], regimes[test][1]
        for s in M:
            y_c, y_t = E[s].to_numpy(float)[ct], E[s].to_numpy(float)[tt]
            marg = np.sort(y_c)
            for name in ("V3", "DEC"):
                pc, pt = P[(calib, s, name)][ct], P[(test, s, name)][tt]
                emp = md.Uncertainty().fit(pc, y_c)
                nb = md.CountNB().fit(pc, y_c)
                cdf = nb.cdf(pt)
                for lvl in (.5, .8, .9):
                    a = (1 - lvl) / 2
                    for meth, lo, hi in (("empirico_por_faixa", emp.quantile(pt, a), emp.quantile(pt, 1 - a)),
                                         ("binomial_negativa", nb.quantile(pt, a, cdf), nb.quantile(pt, 1 - a, cdf)),
                                         ("sem_modelo(marginal)", np.full(len(pt), np.quantile(marg, a)), np.full(len(pt), np.quantile(marg, 1 - a)))):
                        cv, wd = interval_eval(lo, hi, y_t)
                        crow.append(dict(teste=test, metrica=s, modelo=name, metodo=meth, nivel=lvl, cobertura=cv, largura=wd, n=len(y_t)))
                for meth, med in (("mediana_empirica", emp.quantile(pt, .5)), ("mediana_binomial_negativa", nb.quantile(pt, .5, cdf))):
                    mrow.append(dict(teste=test, metrica=s, modelo=name, ponto=meth,
                                     **compare(med, P[(test, s, "V3")][tt], y_t, dates[tt])))
                for meth, fn in (("empirico_por_faixa", lambda th: emp.prob_over(pt, th)), ("binomial_negativa", lambda th: nb.prob_over(pt, th, cdf))):
                    pr, hit = [], []
                    for fct in (.8, 1.0, 1.2):
                        th = np.floor(pt * fct) + .5
                        pr.append(fn(th)); hit.append((y_t > th).astype(float))
                    pr, hit = np.concatenate(pr), np.concatenate(hit)
                    b = np.clip((pr * 10).astype(int), 0, 9)
                    ece = sum(abs(pr[b == i].mean() - hit[b == i].mean()) * (b == i).mean() for i in range(10) if (b == i).any())
                    crow.append(dict(teste=test, metrica=s, modelo=name, metodo=meth, nivel=float("nan"), n=len(pr), ece=float(ece),
                                     brier=float(((pr - hit) ** 2).mean()), brier_ref=float(((hit.mean() - hit) ** 2).mean())))
    pd.DataFrame(crow).to_csv(out / "calibration.csv", index=False)
    pd.DataFrame(mrow).to_csv(out / "median_point.csv", index=False)
    # 5) auditoria de participação do V3
    A = audit.v3_projection_set(p, t)
    audit.summarize(A).to_csv(out / "participation.csv", index=False)
    (out / "choice.json").write_text(json.dumps(choice, indent=2, ensure_ascii=False))
    summ = G[(G.ref == "V3") & G.variante.isin(["DEC", "DEC+DEF", "DEC+DISP*"])][["alvo", "metrica", "variante", "n", "mae_ref", "d_mae", "rmse_ref", "d_rmse"]]
    print(summ.round(4).to_string(index=False))
    print(json.dumps({k: c["candidata"] for k, c in choice.items()}))
    man = bdh_io.write_manifest(out, "historical_replay_not_pregame_record", dict(players=z.players, teams=z.teams),
                                dict(selection="somente validação 2025-26", holdout="informativo; confirmação passa a ser prospectiva",
                                     eligible_rows={k: int(m[1].sum()) for k, m in regimes.items()}, history_max_date=str(F.game_date.max().date())), require_rows=len(G))
    print(json.dumps(dict(run_id=man["run_id"], outputs=man["outputs"]), indent=1))


if __name__ == "__main__":
    main()
