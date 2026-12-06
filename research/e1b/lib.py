"""E1 corrigido (06/12/2026) — funções puras, testadas em test_e1b.py."""
import numpy as np
import pandas as pd

GROUPS = ("promovido", "rebaixado", "titular_estavel", "reserva_estavel")


def role_group(st, dst, thr=0.6):
    st, dst = np.asarray(st, float), np.asarray(dst, float)
    g = np.where(dst >= thr, "promovido", np.where(dst <= -thr, "rebaixado", np.where(st == 1, "titular_estavel", "reserva_estavel")))
    return g


def boot_pct(a, b, dates, reps=1000, seed=7):
    """Variação % do erro somado (a contra b), IC 95% por reamostragem de datas."""
    df = pd.DataFrame(dict(a=a, b=b, d=dates)).groupby("d").agg(a=("a", "sum"), b=("b", "sum"))
    A, B = df.a.to_numpy(), df.b.to_numpy()
    pt = 100 * (A.sum() - B.sum()) / B.sum() if B.sum() > 0 else np.nan
    if len(A) < 3:
        return float(pt), np.nan, np.nan
    idx = np.random.default_rng(seed).integers(0, len(A), size=(reps, len(A)))
    v = 100 * (A[idx].sum(1) - B[idx].sum(1)) / B[idx].sum(1)
    return float(pt), float(np.quantile(v, .025)), float(np.quantile(v, .975))


def boot_ratio(num, den, dates, reps=1000, seed=7):
    """Razão de somas (realizado ÷ esperado), IC 95% por datas."""
    df = pd.DataFrame(dict(a=num, b=den, d=dates)).groupby("d").agg(a=("a", "sum"), b=("b", "sum"))
    A, B = df.a.to_numpy(), df.b.to_numpy()
    pt = A.sum() / B.sum() if B.sum() > 0 else np.nan
    if len(A) < 3:
        return float(pt), np.nan, np.nan
    idx = np.random.default_rng(seed).integers(0, len(A), size=(reps, len(A)))
    v = A[idx].sum(1) / B[idx].sum(1)
    return float(pt), float(np.quantile(v, .025)), float(np.quantile(v, .975))


def team_scale(proj, key, total=240.0, lam=1.0, lo=0.75, hi=1.33):
    """Coerência coletiva: escala os minutos projetados do time para somar `total` (parcialmente, expoente lam)."""
    proj = pd.Series(np.asarray(proj, float))
    s = (total / proj.groupby(np.asarray(key)).transform("sum")).clip(lo, hi)
    return (proj * s ** lam).to_numpy()


def shrink_rate(cur_sum, cur_min, prev_rate, prior_rate, k_prev=100.0, k_prior=60.0):
    """Taxa por minuto com pouco histórico: soma atual + pseudo-minutos da temporada anterior (ou da média da liga)."""
    cur_sum, cur_min = np.asarray(cur_sum, float), np.asarray(cur_min, float)
    prev = np.asarray(prev_rate, float)
    has = np.isfinite(prev)
    base = np.where(has, prev, prior_rate)
    k = np.where(has, k_prev, k_prior)
    return (np.nan_to_num(cur_sum) + k * base) / (np.nan_to_num(cur_min) + k)


def prob_metrics(p, y):
    """Brier e log-loss de probabilidades p para eventos binários y."""
    p, y = np.clip(np.asarray(p, float), 1e-4, 1 - 1e-4), np.asarray(y, float)
    return float(((p - y) ** 2).mean()), float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())
