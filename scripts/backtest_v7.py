"""BDH V7 experimental — backtest retrospectivo com ablação, na mesma amostra do V3.

Treino: 2023-24 + 2024-25 · Validação: 2025-26 · Holdout: 2026-27.
Números de validação: modelo ajustado só no treino. Números de holdout: modelo reajustado em
treino + validação, com a mesma especificação (nada é escolhido olhando o holdout).
Replay histórico: NÃO é registro pré-jogo. Sem status de lesão arquivado; sem linhas de casas.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from challengers import bdh_io, features as ft, model as md   # noqa: E402

M = md.M
TRAIN, VALID, HOLD = ("2023-24", "2024-25"), ("2025-26",), ("2026-27",)
MINV = dict(struct=["struct"], struct_ctx=["struct", "ctx"], struct_redis=["struct", "redis"],
            struct_redis_or=["struct", "redis_oracle"], full=["struct", "ctx", "redis"])
ADJ = ["role", "def", "func", "sim", "h2h", "ctx", "redis"]
CFG = {"V3_recal": ("v3", []), "decomp_v3min": ("v3", ["decomp"]), "CORE": ("struct", ["decomp"]),
       "+role": ("struct", ["decomp", "role"]), "+def": ("struct", ["decomp", "def"]), "+func": ("struct", ["decomp", "func"]),
       "+sim": ("struct", ["decomp", "sim"]), "+h2h": ("struct", ["decomp", "h2h"]), "+h2h_naive": ("struct", ["decomp", "h2hn"]),
       "+ctx": ("struct_ctx", ["decomp", "ctx"]), "+redis": ("struct_redis", ["decomp", "redis"]),
       "+redis_ORACLE": ("struct_redis_or", ["decomp", "redis_oracle"]),
       "FULL": ("full", ["decomp"] + ADJ)}
for g in ADJ:
    mv = "full" if g not in ("ctx", "redis") else ("struct_redis" if g == "ctx" else "struct_ctx")
    CFG["FULL-" + g] = (mv, ["decomp"] + [a for a in ADJ if a != g])
FUNC_VARIANTS = {"+func_k0": 0, "+func_k10": 10, "+func_k160": 160}


def metrics(pred, y):
    e = pred - y
    return dict(mae=float(np.abs(e).mean()), rmse=float(np.sqrt((e ** 2).mean())), bias=float(e.mean()), n=int(len(e)))


def boot_delta(abs_a, abs_b, dates, reps=400, seed=7, root=False):
    """Δ erro (a − b) com reamostragem por data de jogo (observações do mesmo dia são correlacionadas).
    root=False: ΔMAE a partir de erros absolutos. root=True: ΔRMSE a partir de erros ao quadrado."""
    df = pd.DataFrame(dict(a=abs_a, b=abs_b, d=dates)).groupby("d").agg(a=("a", "sum"), b=("b", "sum"), n=("a", "size"))
    A, B, N = df.a.to_numpy(), df.b.to_numpy(), df.n.to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(A), size=(reps, len(A)))
    f = (lambda x, n: np.sqrt(x / n)) if root else (lambda x, n: x / n)
    dl = f(A[idx].sum(1), N[idx].sum(1)) - f(B[idx].sum(1), N[idx].sum(1))
    return float(f(A.sum(), N.sum()) - f(B.sum(), N.sum())), float(np.quantile(dl, 0.025)), float(np.quantile(dl, 0.975))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True); ap.add_argument("--out", default="runs/v7_backtest")
    z = ap.parse_args()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    p = bdh_io.standardize(bdh_io.read_any(z.players), "players")
    t = bdh_io.standardize(bdh_io.read_any(z.teams), "teams")
    F, R = ft.build(p, t)
    R = R.merge(t[["game_id", "team_id", "season_label"]], on=["game_id", "team_id"])
    pplay = ft.pplay_table(R, R.season_label.isin(TRAIN))
    key = ["game_id", "team_id", "player_id"]
    F = F.merge(pd.concat([R[key], ft.redistribution(R, pplay)], axis=1), on=key, how="left")
    F = F.merge(pd.concat([R[key], ft.redistribution(R, pplay, oracle=True).add_suffix("_or")], axis=1), on=key, how="left")
    F = md.prep(F)
    elig = (F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna()
    E = F[elig].reset_index(drop=True)
    E["pra"] = E.pts + E.reb + E.ast
    split = np.where(E.season_label.isin(TRAIN), "treino", np.where(E.season_label.isin(VALID), "validacao", "holdout"))
    regimes = {"validacao": split == "treino", "holdout": split != "holdout"}
    rows, abl, coefs, minrows = [], [], [], []
    preds = {}   # (alvo, modelo, métrica) -> vetor de previsões nas linhas do alvo
    for target, fitmask in regimes.items():
        tm = split == target
        y_min = E.minutes_numeric.to_numpy()
        mins = {"v3": E.v3_min.to_numpy()}
        for name, groups in MINV.items():
            X = E[md.min_cols(groups)].to_numpy(float)
            m = md.fit_lin(X[fitmask], y_min[fitmask])
            mins[name] = np.clip(md.pred_lin(m, X), 0, 48)
            for c, b in zip(md.min_cols(groups), m["b"] / m["sd"]):
                coefs.append(dict(alvo=target, estagio="minutos", modelo=name, variavel=c, coef=float(b)))
        for name, v in mins.items():
            minrows.append(dict(alvo=target, modelo=name, **metrics(v[tm], y_min[tm])))
        P = {"V3": {s: E["v3_" + s].to_numpy() for s in M}}
        P["V3"]["pra"] = E.v3_pra.to_numpy()
        P["V3_soma"] = {s: P["V3"][s] for s in M}

        def run(name, mv, groups, func_k=40):
            P[name] = {}
            for s in M:
                X = md.stat_matrix(E, s, pd.Series(mins[mv], index=E.index), groups, func_k)
                m = md.fit_lin(X.to_numpy(float)[fitmask], E[s].to_numpy(float)[fitmask])
                P[name][s] = np.clip(md.pred_lin(m, X.to_numpy(float)), 0, None)
                for c, b in zip(X.columns, m["b"] / m["sd"]):
                    coefs.append(dict(alvo=target, estagio=s, modelo=name, variavel=c, coef=float(b)))
        for name, (mv, groups) in CFG.items():
            run(name, mv, groups)
        for name, k in FUNC_VARIANTS.items():
            run(name, "struct", ["decomp", "func"], k)
        # soma de correções ajustadas separadamente (para medir dupla contagem frente ao ajuste conjunto)
        P["SOMA_SEPARADA"] = {s: np.clip(P["CORE"][s] + sum(P[g][s] - P["CORE"][s] for g in ["+role", "+def", "+func", "+sim", "+h2h", "+ctx", "+redis"]), 0, None) for s in M}
        for name in P:
            if "pra" not in P[name]:
                P[name]["pra"] = P[name]["pts"] + P[name]["reb"] + P[name]["ast"]
        dates = E.game_date.to_numpy()[tm]
        for name, d in P.items():
            for s in M + ["pra"]:
                y = E[s].to_numpy(float)[tm]
                r = dict(alvo=target, modelo=name, metrica=s, **metrics(d[s][tm], y))
                for refname in ("V3", "CORE", "FULL"):
                    if name == refname:
                        continue
                    dl, lo, hi = boot_delta(np.abs(d[s][tm] - y), np.abs(P[refname][s][tm] - y), dates)
                    r.update({f"d_mae_vs_{refname}": dl, f"lo_{refname}": lo, f"hi_{refname}": hi})
                if name != "V3":
                    dl, lo, hi = boot_delta((d[s][tm] - y) ** 2, (P["V3"][s][tm] - y) ** 2, dates, root=True)
                    r.update(d_rmse_vs_V3=dl, lo_rmse_V3=lo, hi_rmse_V3=hi)
                rows.append(r)
                preds[(target, name, s)] = d[s][tm]
        if target == "holdout":
            keep = E.loc[tm, ["game_id", "game_date", "player_id", "team_id", "opp_team_id", "minutes_numeric"] + M + ["pra"]].copy()
            for name in ("V3", "CORE", "FULL"):
                for s in M + ["pra"]:
                    keep[f"{name}_{s}"] = P[name][s][tm]
            keep["min_v3"], keep["min_full"] = mins["v3"][tm], mins["full"][tm]
            keep.to_csv(out / "holdout_predictions.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
            # correlação entre variáveis de ajuste (diagnóstico de dupla contagem)
            X = md.stat_matrix(E[tm], "pts", pd.Series(mins["full"][tm], index=E.index[tm]), ["decomp"] + ADJ)
            X.corr().round(3).to_csv(out / "feature_corr_pts.csv")
    pd.DataFrame(rows).to_csv(out / "metrics.csv", index=False)
    pd.DataFrame(minrows).to_csv(out / "minutes.csv", index=False)
    pd.DataFrame(coefs).to_csv(out / "coefs.csv", index=False)
    # incerteza e calibração: distribuição ajustada na validação (resíduos fora da amostra), testada no holdout
    cov, cal = [], []
    yv, yh = E[split == "validacao"], E[split == "holdout"]
    for name in ("V3", "FULL"):
        for s in M + ["pra"]:
            u = md.Uncertainty().fit(preds[("validacao", name, s)], yv[s].to_numpy(float))
            ph, y = preds[("holdout", name, s)], yh[s].to_numpy(float)
            for lvl in (0.5, 0.8, 0.9):
                lo, hi = u.quantile(ph, (1 - lvl) / 2), u.quantile(ph, 1 - (1 - lvl) / 2)
                cov.append(dict(modelo=name, metrica=s, nivel=lvl, cobertura=float(((y >= lo) & (y <= hi)).mean()), largura_media=float((hi - lo).mean()), n=len(y)))
            pr, hit = [], []
            for f in (0.8, 1.0, 1.2):   # limiares sintéticos derivados da própria projeção (não são linhas de casas)
                thr = np.floor(ph * f) + 0.5
                pr.append(u.prob_over(ph, thr)); hit.append((y > thr).astype(float))
            pr, hit = np.concatenate(pr), np.concatenate(hit)
            bins = np.clip((pr * 10).astype(int), 0, 9)
            for b in range(10):
                k = bins == b
                if k.sum():
                    cal.append(dict(modelo=name, metrica=s, faixa=f"{b*10}-{b*10+10}%", prob_media=float(pr[k].mean()), freq_obs=float(hit[k].mean()), n=int(k.sum())))
            ece = sum(abs(pr[bins == b].mean() - hit[bins == b].mean()) * (bins == b).mean() for b in range(10) if (bins == b).any())
            cal.append(dict(modelo=name, metrica=s, faixa="TOTAL", prob_media=float(pr.mean()), freq_obs=float(hit.mean()), n=len(pr),
                            brier=float(((pr - hit) ** 2).mean()), brier_ref=float(((hit.mean() - hit) ** 2).mean()), ece=float(ece)))
    pd.DataFrame(cov).to_csv(out / "coverage.csv", index=False)
    pd.DataFrame(cal).to_csv(out / "calibration.csv", index=False)
    # disponibilidade: proxy por jogos consecutivos perdidos (ajustado no treino, conferido fora da amostra)
    R["alvo"] = np.where(R.season_label.isin(TRAIN), "treino", np.where(R.season_label.isin(VALID), "validacao", "holdout"))
    R["bucket"] = R.c_miss.clip(upper=4)
    R["p_play"] = R.bucket.map(pplay)
    av = R.groupby(["alvo", "bucket"]).agg(n=("played", "size"), jogou=("played", "mean"), p_proxy=("p_play", "mean")).reset_index()
    v3 = R[R.n_prev >= 10]
    extra = v3.groupby("alvo").agg(candidatos_v3=("played", "size"), jogaram=("played", "mean"),
                                   jogaram_sem_filtro_c0=("played", lambda x: float("nan"))).reset_index()
    extra["jogaram_se_c0"] = v3[v3.c_miss == 0].groupby("alvo").played.mean().reindex(extra.alvo).to_numpy()
    extra["excluidos_pelo_filtro"] = (v3.c_miss >= 1).groupby(v3.alvo).mean().reindex(extra.alvo).to_numpy()
    extra["jogaram_entre_excluidos"] = v3[v3.c_miss >= 1].groupby("alvo").played.mean().reindex(extra.alvo).to_numpy()
    av.to_csv(out / "availability_proxy.csv", index=False)
    extra.drop(columns="jogaram_sem_filtro_c0").to_csv(out / "availability_v3_coverage.csv", index=False)
    man = bdh_io.write_manifest(out, "historical_replay_not_pregame_record", dict(players=z.players, teams=z.teams),
                                dict(train=TRAIN, validation=VALID, holdout=HOLD, eligible_rows={k: int((split == k).sum()) for k in ("treino", "validacao", "holdout")},
                                     history_max_date=str(F.game_date.max().date()),
                                     limitations=["sem status de lesão arquivado: disponibilidade testada só por proxy", "amostra condicionada a quem jogou",
                                                  "posição oficial indisponível na base", "holdout 2026-27 curto", "não é teste de retorno de aposta"]),
                                require_rows=len(rows))
    print(json.dumps(man, indent=1, default=str)[:600])


if __name__ == "__main__":
    main()
