"""BDH V7.1 — candidatas CONGELADAS para confirmação prospectiva (ver prospective/PREREGISTRO_V7_1.json).

Não é versão promovida. Especificação escolhida só com a validação 2025-26:
- média (valor esperado): V3 + decomposição minutos × volume × eficiência regularizada, minutos do V3;
- mediana (ponto que minimiza erro absoluto): mediana da distribuição preditiva —
  empírica por faixa para pontos; binomial negativa para rebotes, assistências e cestas de três;
- intervalos 10–90%: resíduo empírico por faixa de projeção;
- cenário de disponibilidade: só com status DECLARADO (nunca por ausências anteriores).
"""
import numpy as np
import pandas as pd

from . import model as md

M = md.M
MEDIAN_METHOD = dict(pts="empirico", reb="nb", ast="nb", fg3m="nb")
SPEC_VERSION = "V7.1-candidatas-2026-11-29"


def fit_predict(E, fit, calib_fit, calib_tgt):
    """E: linhas elegíveis com variáveis. fit: máscara de ajuste final. calib_fit/calib_tgt: máscaras
    para gerar resíduos fora da amostra (ajusta em calib_fit, mede em calib_tgt)."""
    out = pd.DataFrame(index=E.index)
    mn = pd.Series(E.v3_min.to_numpy(), index=E.index)
    for s in M:
        X = md.stat_matrix(E, s, mn, ["decomp"]).to_numpy(float)
        y = E[s].to_numpy(float)
        mean = np.clip(md.pred_lin(md.fit_lin(X[fit], y[fit]), X), 0, None)
        oos = np.clip(md.pred_lin(md.fit_lin(X[calib_fit], y[calib_fit]), X), 0, None)
        emp = md.Uncertainty().fit(oos[calib_tgt], y[calib_tgt])
        out["dec_mean_" + s] = mean
        if MEDIAN_METHOD[s] == "nb":
            nb = md.CountNB().fit(oos[calib_tgt], y[calib_tgt])
            out["dec_med_" + s] = nb.quantile(mean, .5)
        else:
            out["dec_med_" + s] = np.clip(emp.quantile(mean, .5), 0, None)
        out["p10_" + s], out["p90_" + s] = np.clip(emp.quantile(mean, .1), 0, None), emp.quantile(mean, .9)
    return out


def fit_scenario(E, fit):
    """Modelo condicional (minutos e métricas) dado status conhecido. Ajustado no histórico, onde
    a disponibilidade de cada jogo é conhecida depois do fato."""
    ymin = E.minutes_numeric.to_numpy(float)
    Xm = E[["v3_min", "redis_min_or"]].to_numpy(float)
    mm = md.fit_lin(Xm[fit], ymin[fit])
    mn = pd.Series(np.clip(md.pred_lin(mm, Xm), 0, 48), index=E.index)
    ms = {}
    for s in M:
        X = md.stat_matrix(E, s, mn, ["decomp", "redis_oracle"]).to_numpy(float)
        ms[s] = md.fit_lin(X[fit], E[s].to_numpy(float)[fit])
    return mm, ms


def predict_scenario(E, models):
    mm, ms = models
    mn = pd.Series(np.clip(md.pred_lin(mm, E[["v3_min", "redis_min_or"]].to_numpy(float)), 0, 48), index=E.index)
    out = pd.DataFrame({"cond_min": mn})
    for s in M:
        out["cond_" + s] = np.clip(md.pred_lin(ms[s], md.stat_matrix(E, s, mn, ["decomp", "redis_oracle"]).to_numpy(float)), 0, None)
    return out
