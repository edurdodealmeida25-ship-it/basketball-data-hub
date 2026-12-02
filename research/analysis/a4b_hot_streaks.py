"""Item 4 — sequências recentes de alta/baixa: quanto o V7.1 (e a média L5) erram nessas situações (todas as leituras elegíveis)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
OUT = Path("research/out")
B = pd.read_parquet(OUT / "base.parquet")
W = pd.read_parquet(OUT / "windows.parquet")
W = W[[c for c in W.columns if c in ("game_id", "player_id") or c.startswith(("S_", "L5_", "P10_"))]]
B = B.drop(columns=[c for c in W.columns if c in B.columns and c not in ("game_id", "player_id")]).merge(W, on=["game_id", "player_id"])
rows = []
thr = {"pts": 2, "reb": 1, "ast": 1, "fg3m": .5}
for m in ["pts", "reb", "ast", "fg3m"]:
    for sp in ["DESENV", "VALID", "TESTE"]:
        x = B[(B.split == sp) & (B.S_minutes_numeric >= 15) & B[f"v71_mean_{m}"].notna()]
        up = (x[f"L5_{m}"] >= 1.15 * x[f"S_{m}"]) & (x[f"L5_{m}"] - x[f"S_{m}"] >= thr[m])
        dn = (x[f"L5_{m}"] <= 0.85 * x[f"S_{m}"]) & (x[f"S_{m}"] - x[f"L5_{m}"] >= thr[m])
        for lab, msk in (("alta recente", up), ("baixa recente", dn), ("sem sequência", ~up & ~dn)):
            v = x[msk]
            if len(v) < 20: continue
            e71 = fast_boot_mean((v[f"v71_mean_{m}"] - v[m]).to_numpy(), v.game_date.to_numpy())
            eL5 = (v[f"L5_{m}"] - v[m]).mean(); eS = (v[f"S_{m}"] - v[m]).mean()
            rows.append(dict(metric=m, split=sp, grupo=lab, n=len(v), vies_v71=e71[0], lo=e71[1], hi=e71[2], vies_L5=eL5, vies_temporada=eS,
                             L5_menos_S=float((v[f"L5_{m}"] - v[f"S_{m}"]).mean()), v71_menos_S=float((v[f"v71_mean_{m}"] - v[f"S_{m}"]).mean()),
                             real_menos_S=float((v[m] - v[f"S_{m}"]).mean())))
R = pd.DataFrame(rows); R.to_csv(OUT / "a4_hot.csv", index=False)
pd.set_option("display.width", 250); print(R.round(3).to_string())
