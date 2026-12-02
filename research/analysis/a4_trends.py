"""Item 4 — sustentabilidade das tendências (janelas não sobrepostas: P10 → L5 → F5)."""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
OUT = Path("research/out")
W = pd.read_parquet(OUT / "windows.parquet")
W["split"] = splits(W)
W = W[(W.i >= 15) & W.F5_ok & (W.S_minutes_numeric >= 15)].copy()
res = {}
rows = []
for m in ["pts", "reb", "ast", "fg3m"]:
    att = {"pts": None, "fg3m": "fg3a"}.get(m)
    mb, mr = W.P10_minutes_numeric, W.L5_minutes_numeric
    if m == "pts":
        tb, tr = W.P10_fga + .44 * W.P10_fta, W.L5_fga + .44 * W.L5_fta
        fb = [mb, tb / mb, W.P10_pts / tb]; fr = [mr, tr / mr, W.L5_pts / tr]
    elif m == "fg3m":
        fb = [mb, W.P10_fg3a / mb, W.P10_fg3m / W.P10_fg3a]; fr = [mr, W.L5_fg3a / mr, W.L5_fg3m / W.L5_fg3a]
    else:
        fb = [mb, W[f"P10_{m}"] / mb, np.ones(len(W))]; fr = [mr, W[f"L5_{m}"] / mr, np.ones(len(W))]
    pm, pv, pe = logmean_decomp(W[f"P10_{m}"], W[f"L5_{m}"], fb, fr)
    d = pd.DataFrame(dict(split=W.split, date=W.game_date, pid=W.player_id, P10=W[f"P10_{m}"], L5=W[f"L5_{m}"], S=W[f"S_{m}"], F5=W[f"F5_{m}"], F1=W[f"F1_{m}"],
                          pm=pm, pv=pv, pe=pe, fmin=W.F5_minutes_numeric, lmin=mr, pmin=mb))
    d = d.dropna(subset=["pm", "pv", "pe"])
    d["dL5"] = d.L5 - d.P10; d["dF5"] = d.F5 - d.P10
    for sp in SPLITS:
        x = d[d.split == sp]
        X = np.column_stack([np.ones(len(x)), x.pm, x.pv] + ([x.pe] if m in ("pts", "fg3m") else []))
        b = np.linalg.lstsq(X, x.dF5.to_numpy(), rcond=None)[0]
        # IC por bootstrap de datas
        gs = [v.index for _, v in x.groupby("date")]
        rng = np.random.default_rng(3); bs = []
        xi = x.reset_index(drop=True); gs = [v.index.to_numpy() for _, v in xi.groupby("date")]
        Xi = np.column_stack([np.ones(len(xi)), xi.pm, xi.pv] + ([xi.pe] if m in ("pts", "fg3m") else [])); yi = xi.dF5.to_numpy()
        for _ in range(300):
            ii = np.concatenate([gs[k] for k in rng.integers(0, len(gs), len(gs))])
            bs.append(np.linalg.lstsq(Xi[ii], yi[ii], rcond=None)[0])
        bs = np.array(bs)
        names = ["intercepto", "minutos", "volume", "eficiencia"][:X.shape[1]]
        for j, nm in enumerate(names):
            rows.append(dict(metric=m, split=sp, comp=nm, coef=b[j], lo=np.quantile(bs[:, j], .025), hi=np.quantile(bs[:, j], .975), n=len(x)))
    # sequências de alta: L5 >= 15% acima da temporada e da janela anterior
    for sp in SPLITS:
        x = d[d.split == sp]
        up = x[(x.L5 >= 1.15 * x.S) & (x.L5 - x.S >= {"pts": 2, "reb": 1, "ast": 1, "fg3m": .5}[m])]
        dn = x[(x.L5 <= 0.85 * x.S) & (x.S - x.L5 >= {"pts": 2, "reb": 1, "ast": 1, "fg3m": .5}[m])]
        for lab, v in (("alta", up), ("baixa", dn)):
            gap = (v.L5 - v.S)
            kept = ((v.F5 - v.S) / gap).clip(-3, 3)
            rows.append(dict(metric=m, split=sp, comp=f"seq_{lab}", coef=float((v.F5 - v.S).sum() / gap.sum()) if len(v) else np.nan,
                             lo=np.nan, hi=np.nan, n=len(v), F1_minus_S=float((v.F1 - v.S).mean()), L5_minus_S=float(gap.mean())))
R = pd.DataFrame(rows)
R.to_csv(OUT / "a4_persistence.csv", index=False)
pd.set_option("display.width", 200)
print(R[R.comp.isin(["minutos", "volume", "eficiencia"])].pivot_table(index=["metric", "comp"], columns="split", values="coef").round(2))
print(R[R.comp.str.startswith("seq")][["metric", "split", "comp", "coef", "n", "F1_minus_S", "L5_minus_S"]].round(2).to_string())
