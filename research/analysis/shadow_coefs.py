"""Congela os coeficientes dos experimentos em sombra (A e B) usando só DESENV/VALID — o TESTE e as rodadas prospectivas
não entram em nenhum ajuste. Saída: research/out/shadow_coefs.json (copiado para ops/shadow_experiments.json)."""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
sys.path.insert(0, "/tmp/claude-0/engine")
from challengers import model as md
OUT = Path("research/out")
C = pd.read_parquet(OUT / "chain.parquet")
RD = pd.read_parquet(OUT / "redis_declared.parquet").drop(columns=["season_label", "played"])
X = C.merge(RD, on=["game_id", "team_id", "player_id"], how="left")
B = {}
for m in ["pts"]:
    d = X[(X.metric == m) & (X.split == "VALID") & X.v71_mean.notna()].reset_index(drop=True)
    v = d.v71_mean; rel = {"ast": "rel_ast", "reb": "rel_reb"}.get(m, "rel_tsa")
    Z = pd.DataFrame({"min": d.redis_min_decl.fillna(0) * v / d.v3_min.clip(lower=1), "rel": d[rel + "_decl"].fillna(0) * v}).astype(float).to_numpy()
    r = (d.actual - d.v71_mean).to_numpy(float)
    mdl = md.fit_lin(Z, r, alpha=10.0)
    B[m] = dict(features=["redis_min_decl*v71/v3_min", rel + "_decl*v71"], mu=np.asarray(mdl["mu"]).tolist(), sd=np.asarray(mdl["sd"]).tolist(), b=np.asarray(mdl["b"]).tolist(),
                formula="v71 + ((Z - mu) / sd) @ b, recortado em 0 (idêntico ao experimento do relatório)",
                n_ajuste=int(len(d)), ajuste="VALID 2025-26 completa (ridge alpha=10 sobre o resíduo do V7.1)", rel_col=rel)
R = pd.read_csv(OUT / "a3_returns.csv")
R = R[R.split.isin(["DESENV", "VALID"])]
A = {m: float(np.average(g.residuo, weights=g.n)) for m, g in R.groupby("metric")}
json.dump(dict(A_offsets=A, A_fonte="a3_returns.csv: DESENV+VALID, média ponderada por leituras; companheiros nos 5 jogos após retorno",
               B=B), open(OUT / "shadow_coefs.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(json.load(open(OUT / "shadow_coefs.json")), indent=1, ensure_ascii=False))
