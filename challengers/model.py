"""BDH V7 experimental — modelo em dois estágios (minutos → métricas) e incerteza empírica.

Estágio 1: minutos = combinação linear de sinais de minutos (estrutura, contexto, redistribuição).
Estágio 2: cada métrica = combinação linear CONJUNTA do V3, da decomposição minutos × volume ×
eficiência e dos ajustes contextuais. O ajuste conjunto (e não a soma de correções separadas)
é o controle de dupla contagem. PRA = pontos + rebotes + assistências, por construção.
"""
import numpy as np
import pandas as pd

M = ["pts", "reb", "ast", "fg3m"]
MIN_GROUPS = dict(
    struct=["v3_min", "min_e10", "min_seas", "min_L5", "min_last", "regime", "returning", "miss_clip"],
    ctx=["x_b2b", "x_margin", "home_c"],
    redis=["redis_min"],
    redis_oracle=["redis_min_or"],
)
STAT_GROUPS = ("decomp", "role", "def", "func", "sim", "h2h", "h2hn", "ctx", "redis", "redis_oracle")


def fit_lin(X, y, alpha=1.0):
    mu, sd = X.mean(0), X.std(0)
    sd = np.where(sd > 0, sd, 1.0)
    Z = (X - mu) / sd
    b = np.linalg.solve(Z.T @ Z + alpha * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return dict(mu=mu, sd=sd, b=b, b0=y.mean())


def pred_lin(m, X):
    return m["b0"] + ((X - m["mu"]) / m["sd"]) @ m["b"]


def prep(F):
    """Variáveis derivadas que não dependem de ajuste."""
    F = F.copy()
    F["x_b2b"] = F.b2b.fillna(0) * F.min_e10
    F["x_margin"] = F.exp_margin.abs().fillna(0) * F.min_e10 / 10.0
    for c in MIN_GROUPS["struct"]:
        fb = "v3_min" if c.startswith("min_") else None
        F[c] = F[c].fillna(F[fb]) if fb else F[c].fillna(0)
    for c in ("redis_min", "redis_min_or", "rel_tsa", "rel_ast", "rel_reb", "rel_tsa_or", "rel_ast_or", "rel_reb_or"):
        F[c] = F[c].fillna(0)
    return F


def min_cols(groups):
    return [c for g in groups for c in MIN_GROUPS[g]]


def decomp(F, mn):
    """Minutos × volume por minuto × eficiência regularizada."""
    d = pd.DataFrame(index=F.index)
    d["pts"] = mn * F.r_tsa * F.eff_pps
    d["fg3m"] = mn * F.r_fg3a * F.eff_fg3
    d["reb"] = mn * F.r_reb
    d["ast"] = mn * F.r_ast
    for s in M:
        d[s] = d[s].fillna(F["v3_" + s])
    return d


def stat_matrix(F, s, mn, groups, func_k=40):
    # sem "decomp" nos grupos, os ajustes são escalados pelo próprio V3 (variante independente)
    d = decomp(F, mn)[s] if "decomp" in groups else F["v3_" + s]
    cols = {"v3": F["v3_" + s]}
    if "decomp" in groups:
        cols["decomp"] = d
    if "role" in groups:
        rate = {"pts": "tsa", "fg3m": "fg3a"}.get(s, s)
        eff = {"pts": F.eff_pps, "fg3m": F.eff_fg3}.get(s, 1.0)
        cols["role_delta"] = (mn * (F["rL5_" + rate] - F["r_" + rate]) * eff).fillna(0)
    if "def" in groups:
        cols["def_conc"] = (d * (F["dfac_" + s] - 1)).fillna(0)
        cols["pace"] = (d * (F.pace_fac - 1)).fillna(0)
    if "func" in groups:
        cols["func_conc"] = (d * F[f"func{func_k}_{s}"]).fillna(0)
    if "sim" in groups:
        cols["sim_opp"] = F["sim_" + s].fillna(0)
    if "h2h" in groups:
        cols["h2h_ctx"] = F["h2h_" + s].fillna(0)
    if "h2hn" in groups:
        cols["h2h_naive"] = F["h2hn_" + s].fillna(0)
    if "ctx" in groups:
        cols["home"] = d * F.home_c
        cols["b2b"] = d * F.b2b.fillna(0)
        cols["opp_b2b"] = d * F.opp_b2b.fillna(0)
    for g, suf in (("redis", ""), ("redis_oracle", "_or")):
        if g in groups:
            rel = {"ast": "rel_ast", "reb": "rel_reb"}.get(s, "rel_tsa") + suf
            cols["redis_usage" + suf] = d * F[rel]
    X = pd.DataFrame(cols)
    return X


class Uncertainty:
    """Distribuição empírica do resíduo, condicionada à faixa da projeção. Ajustada em resíduos
    fora da amostra (temporada de validação) e avaliada em outra temporada."""

    def __init__(self, nbins=10):
        self.nbins = nbins

    def fit(self, pred, actual):
        self.edges = np.unique(np.quantile(pred, np.linspace(0, 1, self.nbins + 1)[1:-1]))
        b = np.searchsorted(self.edges, pred)
        self.res = [np.sort((actual - pred)[b == i]) for i in range(len(self.edges) + 1)]
        return self

    def _bin(self, pred):
        return np.searchsorted(self.edges, pred)

    def quantile(self, pred, q):
        b = self._bin(pred)
        return pred + np.array([np.quantile(self.res[i], q) for i in b])

    def prob_over(self, pred, thr):
        b = self._bin(pred)
        return np.array([1.0 - np.searchsorted(self.res[i], t - p, side="right") / len(self.res[i]) for i, p, t in zip(b, pred, thr)])


def _gammaln(x):
    try:
        from scipy.special import gammaln
        return gammaln(x)
    except Exception:
        import math
        return np.vectorize(math.lgamma, otypes=[float])(x)


class CountNB:
    """Distribuição de contagem (binomial negativa) com média = projeção e dispersão estimada
    por faixa de projeção em resíduos fora da amostra. Indicada para métricas de contagem baixa."""

    def __init__(self, nbins=10, kmax=90):
        self.nbins, self.kmax = nbins, kmax

    def fit(self, pred, actual):
        pred = np.clip(pred, 0.05, None)
        self.edges = np.unique(np.quantile(pred, np.linspace(0, 1, self.nbins + 1)[1:-1]))
        b = np.searchsorted(self.edges, pred)
        self.r = []
        for i in range(len(self.edges) + 1):
            mu, var = pred[b == i].mean(), ((actual - pred)[b == i] ** 2).mean()
            self.r.append(mu ** 2 / (var - mu) if var > mu * 1.02 else 1e6)
        self.r = np.array(self.r)
        return self

    def cdf(self, pred):
        mu = np.clip(pred, 0.05, None)[:, None]
        r = self.r[np.searchsorted(self.edges, pred)][:, None]
        k = np.arange(self.kmax + 1)[None, :]
        logp = _gammaln(k + r) - _gammaln(r) - _gammaln(k + 1.0) + r * np.log(r / (r + mu)) + k * np.log(mu / (r + mu))
        return np.cumsum(np.exp(logp), axis=1)

    def quantile(self, pred, q, cdf=None):
        c = self.cdf(pred) if cdf is None else cdf
        return (c < q).sum(1).astype(float)

    def prob_over(self, pred, thr, cdf=None):
        c = self.cdf(pred) if cdf is None else cdf
        k = np.clip(np.floor(thr).astype(int), 0, self.kmax)
        return 1.0 - c[np.arange(len(k)), k]
