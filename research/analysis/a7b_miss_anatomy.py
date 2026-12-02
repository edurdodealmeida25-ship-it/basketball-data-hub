"""Item 7/2 — anatomia histórica dos erros: em seleções que não bateram, qual componente (em unidades) mais pesou contra?
Serve de referência para ler '12 de 18 erros por volume/participação'."""
import sys, math, itertools
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
OUT = Path("research/out")
S = pd.read_parquet(OUT / "a12_selected.parquet")
B = pd.read_parquet(OUT / "base_full.parquet", columns=["game_id", "player_id", "v3_min", "minutes_numeric", "r_tsa", "r_fg3a", "fga", "fta", "fg3a", "fg3m", "pts", "reb", "ast"])
X = S.merge(B, on=["game_id", "player_id"], how="left", suffixes=("", "_b"))
def shap3(a, b):
    out = np.zeros(3)
    for i in range(3):
        oth = [j for j in range(3) if j != i]
        for k in range(3):
            for comb in itertools.combinations(oth, k):
                w = math.factorial(k) * math.factorial(2 - k) / 6
                v = lambda s_: np.prod([b[j] if j in s_ else a[j] for j in range(3)])
                out[i] += w * (v(set(comb) | {i}) - v(set(comb)))
    return out
rows = []
for r in X.itertuples():
    m = r.metric; mean = r.v71_mean; mp, ma = r.v3_min, r.minutes_numeric
    if ma <= 0 or not np.isfinite(mean): continue
    act = getattr(r, m if m != "pts" else "pts_b") if False else r.actual
    if m == "pts":
        vp, va = r.r_tsa, (r.fga + .44 * r.fta) / ma; ep, ea = mean / max(mp * vp, 1e-9), r.actual / max(r.fga + .44 * r.fta, 1e-9)
    elif m == "fg3m":
        vp, va = r.r_fg3a, r.fg3a / ma; ep, ea = mean / max(mp * vp, 1e-9), r.actual / max(r.fg3a, 1e-9)
    else:
        vp, va = mean / max(mp, 1e-9), r.actual / ma; ep = ea = 1.0
    c = shap3((mp, vp, ep), (ma, va, ea)); sgn = 1 if r.side == "Over" else -1
    ag = [(lab, v) for lab, v in zip(["minutos", "volume/taxa", "eficiência"], c) if v * sgn < 0]
    rows.append(dict(split=r.split, side=r.side, metric=m, hit=r.hit, main=max(ag, key=lambda t: abs(t[1]))[0] if ag else "nenhum", c_min=c[0], c_vol=c[1], c_eff=c[2]))
A = pd.DataFrame(rows)
miss = A[A.hit == 0]
T = miss.groupby("split").main.value_counts(normalize=True).unstack().round(3)
T["n_erros"] = miss.groupby("split").size()
T.to_csv(OUT / "a7b_miss_anatomy.csv")
print(T)
# volume/taxa + eficiência (rebote/assistência não têm eficiência separável)
print(miss.assign(vp=miss.main.isin(["volume/taxa"])).groupby("split").vp.mean().round(3))
