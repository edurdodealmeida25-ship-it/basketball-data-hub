import numpy as np, pandas as pd
SPLITS = ["DESENV", "VALID", "TESTE"]
def split_of(season, date):
    date = pd.Timestamp(date)
    if season in ("2023-24", "2024-25"): return "DESENV"
    if season == "2025-26": return "VALID"
    return "TESTE" if date < pd.Timestamp("2026-11-29") else "PROSP"
def splits(df):
    return np.array([split_of(s, d) for s, d in zip(df.season_label if "season_label" in df else df.season, df.game_date)])
def cluster_boot(df, stat, cluster="game_date", reps=500, seed=11):
    """IC 95% por reamostragem de clusters (datas: jogos do mesmo dia/jogo são dependentes)."""
    rng = np.random.default_rng(seed)
    groups = [v for _, v in df.groupby(cluster)]
    est = stat(df)
    vals = []
    for _ in range(reps):
        idx = rng.integers(0, len(groups), len(groups))
        vals.append(stat(pd.concat([groups[i] for i in idx])))
    vals = np.array(vals)
    return est, np.nanquantile(vals, .025, axis=0), np.nanquantile(vals, .975, axis=0)
def fast_boot_mean(x, cl, reps=1000, seed=11):
    """IC 95% de uma média com reamostragem de clusters (somas por cluster)."""
    d = pd.DataFrame(dict(x=x, c=cl)).dropna().groupby("c").x.agg(["sum", "size"])
    S, N = d["sum"].to_numpy(), d["size"].to_numpy()
    rng = np.random.default_rng(seed); k = len(S)
    idx = rng.integers(0, k, (reps, k))
    v = S[idx].sum(1) / N[idx].sum(1)
    return float(S.sum() / N.sum()), float(np.quantile(v, .025)), float(np.quantile(v, .975)), int(N.sum())
def wilson(k, n, z=1.96):
    if n == 0: return np.nan, np.nan
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d
def logmean_decomp(yb, yr, fb, fr):
    """partes (minutos, volume, eficiência) da variação yr − yb (decomposição log-média, como ops/matchup.decompose)."""
    yb, yr = np.asarray(yb, float), np.asarray(yr, float)
    ok = (yb > 0) & (yr > 0) & np.all([(a > 0) & (b > 0) for a, b in zip(fb, fr)], axis=0)
    L = np.where(np.abs(yr - yb) > 1e-9, (yr - yb) / np.where(ok, np.log(np.where(ok, yr, 1)) - np.log(np.where(ok, yb, 1)), np.nan), yr)
    parts = [np.where(ok, L * np.log(np.where(ok, a / np.where(b > 0, b, 1), 1)), np.nan) for a, b in zip(fr, fb)]
    return parts
