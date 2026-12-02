"""Item 3 — cenário de minutos coerente com 240 (só a rotação: presença ≥ 6 dos últimos 10 jogos e não OUT no boletim).
Parcela da rotação nos 240 calibrada na VALID 1ª metade; avaliado na VALID 2ª metade e no TESTE. Motores intactos."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
OUT = Path("research/out")
M = pd.read_parquet(OUT / "a3_240.parquet")
M["game_date"] = pd.to_datetime(M.game_date)
R = M[M.rot]
g = R.groupby(["game_id", "team_id"]).agg(act_rot=("act", "sum"), tot=("tot_rot", "first"), date=("game_date", "first"), split=("split", "first"))
cal = g[(g.split == "VALID") & (g.date < "2026-02-01")]
share = float((cal.act_rot / 240).median())
print("parcela da rotação (mediana, calibração):", round(share, 3), "| soma V3 da rotação (média):", round(cal.tot.mean(), 1))
R = R.assign(cen=R.v3 * (240 * share) / R.tot_rot)
rows = []
for lab, msk in (("VALID 2ª metade", (R.split == "VALID") & (R.game_date >= "2026-02-01")), ("TESTE", R.split == "TESTE")):
    for grp, gm in (("rotação que jogou", R.played), ("…em jogos com OUT ≥ 20 min", R.played & (R.out_min >= 20)), ("…sem OUT relevante", R.played & (R.out_min < 5))):
        x = R[msk & gm]
        d = fast_boot_mean((np.abs(x.cen - x.act) - np.abs(x.v3 - x.act)).to_numpy(), x.game_date.to_numpy())
        rows.append(dict(periodo=lab, grupo=grp, n=len(x), mae_v3=float(np.abs(x.v3 - x.act).mean()), mae_cenario=float(np.abs(x.cen - x.act).mean()),
                         d=d[0], lo=d[1], hi=d[2], vies_v3=float((x.v3 - x.act).mean()), vies_cen=float((x.cen - x.act).mean())))
T = pd.DataFrame(rows); T.to_csv(OUT / "a3_240_eval.csv", index=False)
pd.set_option("display.width", 220); print(T.round(3).to_string())
