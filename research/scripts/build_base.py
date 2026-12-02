"""Pesquisa BDH — base histórica ponto-no-tempo com V3 e V7.1 CONGELADOS (código do motor importado sem alteração).

Partição cronológica (fixada antes de qualquer análise):
  DESENV  = 2023-24 (aquecimento) + 2024-25
  VALID   = 2025-26
  TESTE   = 2026-27 até 2026-11-28 (antes das rodadas auditadas)
  PROSP   = 2026-11-29 em diante (rodadas já auditadas — fora de qualquer teste)
V7.1 reproduz o regime da produção: média ajustada nas temporadas anteriores; distribuição (empírica p/ pontos, binomial
negativa p/ REB/AST/3PM) calibrada em resíduos fora da amostra da temporada imediatamente anterior.
Saída: research/out/base.parquet + research/out/probs_<metric>.npy (P(X > k+0,5), k = 0..60)."""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
ENGINE = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/claude-0/engine").resolve()
sys.path.insert(0, str(ENGINE)); sys.path.insert(0, str(ENGINE / "scripts"))
from challengers import bdh_io, features as ft, model as md, candidate as cd   # noqa
import project_v7 as pv   # noqa
DATA = Path("research/data"); OUT = Path("research/out"); OUT.mkdir(parents=True, exist_ok=True)
LINES = np.arange(0, 61) + 0.5
M = md.M

def split_of(season, date):
    if season in ("2023-24", "2024-25"): return "DESENV"
    if season == "2025-26": return "VALID"
    return "TESTE" if date < pd.Timestamp("2026-11-29") else "PROSP"

def main():
    p = bdh_io.standardize(pd.read_parquet(DATA / "players.parquet"), "players")
    t = bdh_io.standardize(pd.read_parquet(DATA / "teams.parquet"), "teams")
    F0, R = ft.build(p, t)
    R["is_target"] = False
    F = pv.with_redis(F0, R, pd.Series(np.nan, index=R.index))
    E = F[(F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna()].reset_index(drop=True)
    E["split"] = [split_of(s, d) for s, d in zip(E.season_label, E.game_date)]
    S = E.season_label.to_numpy()
    regimes = {  # alvo: (máscara de ajuste da média, ajuste da calibração, alvo da calibração)
        "2024-25": (S == "2023-24", S == "2023-24", S == "2023-24"),           # desenvolvimento: calibração dentro da amostra (marcado)
        "2025-26": (np.isin(S, ["2023-24", "2024-25"]), S == "2023-24", S == "2024-25"),
        "2026-27": (np.isin(S, ["2023-24", "2024-25", "2025-26"]), np.isin(S, ["2023-24", "2024-25"]), S == "2025-26"),
    }
    E["v71_regime"] = np.where(S == "2024-25", "desenv_calib_na_amostra", np.where(S == "2023-24", "sem_v71", "fora_da_amostra"))
    mn = pd.Series(E.v3_min.to_numpy(), index=E.index)
    probs = {s: np.full((len(E), len(LINES)), np.nan, dtype=np.float32) for s in M}
    for s in M:
        for c in ("mean", "med", "p10", "p90"):
            E[f"v71_{c}_{s}"] = np.nan
        X = md.stat_matrix(E, s, mn, ["decomp"]).to_numpy(float)
        y = E[s].to_numpy(float)
        for season, (fit, cfit, ctgt) in regimes.items():
            tgt = S == season
            mean = np.clip(md.pred_lin(md.fit_lin(X[fit], y[fit]), X), 0, None)
            oos = np.clip(md.pred_lin(md.fit_lin(X[cfit], y[cfit]), X), 0, None)
            emp = md.Uncertainty().fit(oos[ctgt], y[ctgt])
            mu = mean[tgt]
            if cd.MEDIAN_METHOD[s] == "nb":
                nb = md.CountNB().fit(oos[ctgt], y[ctgt])
                cdf = nb.cdf(mu)
                med = nb.quantile(mu, .5, cdf=cdf)
                pr = np.stack([nb.prob_over(mu, np.full(len(mu), L), cdf=cdf) for L in LINES], 1)
            else:
                med = np.clip(emp.quantile(mu, .5), 0, None)
                pr = np.stack([emp.prob_over(mu, np.full(len(mu), L)) for L in LINES], 1)
            E.loc[tgt, f"v71_mean_{s}"] = mu
            E.loc[tgt, f"v71_med_{s}"] = med
            E.loc[tgt, f"v71_p10_{s}"] = np.clip(emp.quantile(mu, .1), 0, None)
            E.loc[tgt, f"v71_p90_{s}"] = emp.quantile(mu, .9)
            probs[s][tgt] = pr
        np.save(OUT / f"probs_{s}.npy", probs[s])
    keep = [c for c in E.columns if not c.startswith(("func", "sim_", "h2h", "rL5_", "rel_", "redis"))]
    E[keep].to_parquet(OUT / "base.parquet", index=False)
    print(E.groupby("split").size().to_dict(), len(keep))

if __name__ == "__main__":
    main()
