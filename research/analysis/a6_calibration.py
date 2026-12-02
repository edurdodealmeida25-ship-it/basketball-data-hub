"""Item 6 — qualidade das probabilidades e das projeções do motor (V3 e V7.1 congelados), em TODOS os elegíveis.
Métodos alternativos de distribuição são experimentos independentes: escolhidos só na VALIDAÇÃO, reportados no TESTE."""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).parent)); from common import *
sys.path.insert(0, "/tmp/claude-0/engine")
from challengers import model as md
from sklearn.isotonic import IsotonicRegression
OUT = Path("research/out"); LINES = np.arange(0, 61) + 0.5
B = pd.read_parquet(OUT / "base.parquet")
W = pd.read_parquet(OUT / "windows.parquet")[["game_id", "player_id", "S_pts", "S_reb", "S_ast", "S_fg3m", "L5_pts", "L5_reb", "L5_ast", "L5_fg3m", "S_minutes_numeric",
                                                "P10_pts", "P10_reb", "P10_ast", "P10_fg3m"]]
B = B.drop(columns=[c for c in W.columns if c in B.columns and c not in ("game_id", "player_id")])
B = B.reset_index().merge(W, on=["game_id", "player_id"], how="left").set_index("index").sort_index()
P = {m: np.load(OUT / f"probs_{m}.npy") for m in md.M}
res = dict(point=[], prob=[], cover=[], curve=[], alt=[])
for m in md.M:
    for sp in ["VALID", "TESTE"]:
        msk = (B.split == sp).to_numpy()
        x = B[msk]; y = x[m].to_numpy(float); dts = x.game_date.to_numpy()
        preds = {"V3": x[f"v3_{m}"], "V7.1 média": x[f"v71_mean_{m}"], "V7.1 mediana": x[f"v71_med_{m}"], "Média da temporada": x[f"S_{m}"],
                 "Média L5": x[f"L5_{m}"], "Taxa/min temporada × min V3": x[f"S_{m}"] / x.S_minutes_numeric * x.v3_min}
        for k, v in preds.items():
            e = v.to_numpy(float) - y; ok = np.isfinite(e)
            mae = fast_boot_mean(np.abs(e[ok]), dts[ok]); bias = fast_boot_mean(e[ok], dts[ok])
            res["point"].append(dict(metric=m, split=sp, model=k, mae=mae[0], mae_lo=mae[1], mae_hi=mae[2], rmse=float(np.sqrt(np.mean(e[ok] ** 2))),
                                     bias=bias[0], bias_lo=bias[1], bias_hi=bias[2], n=int(ok.sum())))
        # cobertura do intervalo 10–90 (nominal 80%)
        inside = (y >= x[f"v71_p10_{m}"].to_numpy()) & (y <= x[f"v71_p90_{m}"].to_numpy())
        below = y < x[f"v71_p10_{m}"].to_numpy(); above = y > x[f"v71_p90_{m}"].to_numpy()
        c = fast_boot_mean(inside.astype(float), dts)
        res["cover"].append(dict(metric=m, split=sp, cover=c[0], lo=c[1], hi=c[2], below=below.mean(), above=above.mean(), n=c[3]))
        # probabilidades: linha 'de mercado' = média da temporada arredondada para x,5 (proxy; sem linhas de casas)
        pr = P[m][msk]
        L = np.floor(x[f"S_{m}"].to_numpy(float)) + 0.5
        ok = np.isfinite(L) & np.isfinite(pr[:, 0])
        k = np.clip((L - 0.5).astype(int), 0, 60)
        p_ = pr[np.arange(len(pr)), k]; o = (y > L).astype(float)
        p_ = np.clip(p_, 1e-4, 1 - 1e-4)
        brier = (p_ - o) ** 2; ll = -(o * np.log(p_) + (1 - o) * np.log(1 - p_))
        base_rate = o[ok].mean()
        b0 = (base_rate - o) ** 2
        res["prob"].append(dict(metric=m, split=sp, brier=fast_boot_mean(brier[ok], dts[ok])[0], brier_ci=fast_boot_mean(brier[ok], dts[ok])[1:3],
                                logloss=float(ll[ok].mean()), brier_const=float(b0[ok].mean()), over_rate=float(base_rate), mean_p=float(p_[ok].mean()), n=int(ok.sum())))
        # curva de calibração: todas as linhas com p entre 5% e 95% (Over e Under juntos, pelo lado escolhido = p ≥ 0,5)
        yy = np.repeat(y[:, None], len(LINES), 1) > LINES[None, :]
        pf, of = pr.ravel(), yy.ravel()
        sel = np.isfinite(pf) & (pf > .05) & (pf < .95)
        side_p = np.where(pf >= .5, pf, 1 - pf); side_o = np.where(pf >= .5, of, ~of)
        bins = np.array([.5, .55, .6, .65, .7, .75, .8, .85, .9, .95])
        bi = np.digitize(side_p, bins) - 1
        rid = np.repeat(np.arange(len(y)), len(LINES))
        gd = np.repeat(dts, len(LINES))
        for j in range(len(bins) - 1):
            s2 = sel & (bi == j)
            for sd, sm in (("Over", pf >= .5), ("Under", pf < .5)):
                s3 = s2 & sm
                if s3.sum() < 30: continue
                f = fast_boot_mean(side_o[s3].astype(float), gd[s3], reps=300)
                res["curve"].append(dict(metric=m, split=sp, side=sd, bin=f"{int(bins[j]*100)}–{int(bins[j+1]*100)}%", p_mean=float(side_p[s3].mean()),
                                         freq=f[0], lo=f[1], hi=f[2], n_pairs=int(s3.sum()), n_rows=int(len(np.unique(rid[s3])))))
# ---------------- métodos alternativos (experimento independente) ----------------
def alt_probs(mean_fit, y_fit, mean_tgt, method):
    if method == "empirica":
        u = md.Uncertainty().fit(mean_fit, y_fit)
        return np.stack([u.prob_over(mean_tgt, np.full(len(mean_tgt), L)) for L in LINES], 1)
    if method == "binomial_negativa":
        nb = md.CountNB().fit(mean_fit, y_fit); cdf = nb.cdf(mean_tgt)
        return np.stack([nb.prob_over(mean_tgt, np.full(len(mean_tgt), L), cdf=cdf) for L in LINES], 1)
    if method == "normal":
        from scipy.stats import norm
        u = md.Uncertainty().fit(mean_fit, y_fit)
        sd = np.array([np.std(u.res[i]) for i in u._bin(mean_tgt)])
        return 1 - norm.cdf((LINES[None, :] - mean_tgt[:, None]) / np.maximum(sd[:, None], .3))
    if method == "poisson":
        from scipy.stats import poisson
        return 1 - poisson.cdf(np.floor(LINES)[None, :], np.clip(mean_tgt, .05, None)[:, None])
def scores(pr, y, dts, L_idx, ref=None):
    o = (y > LINES[L_idx]).astype(float); p = np.clip(pr[np.arange(len(y)), L_idx], 1e-4, 1 - 1e-4)
    # avaliação em TODAS as linhas da faixa útil (0,05–0,95) + linha da média da temporada
    ref = pr if ref is None else ref
    yy = (y[:, None] > LINES[None, :]); s = np.isfinite(ref) & (ref > .05) & (ref < .95) & np.isfinite(pr)
    pa = np.clip(pr[s], 1e-4, 1 - 1e-4); oa = yy[s]
    return dict(brier_linha=float(((p - o) ** 2).mean()), ll_linha=float((-(o * np.log(p) + (1 - o) * np.log(1 - p))).mean()),
                brier_todas=float(((pa - oa) ** 2).mean()), ll_todas=float((-(oa * np.log(pa) + (1 - oa) * np.log(1 - pa))).mean()))
for m in md.M:
    for sp, cal_season in (("VALID", "2024-25"), ("TESTE", "2025-26")):
        c = B[B.season_label == cal_season]; t_ = B[B.split == sp]
        mf, yf = c[f"v71_mean_{m}"].to_numpy(float), c[m].to_numpy(float)
        mt, yt = t_[f"v71_mean_{m}"].to_numpy(float), t_[m].to_numpy(float)
        Lidx = np.clip((np.floor(t_[f"S_{m}"].to_numpy(float)) + 0.5 - 0.5).astype(int), 0, 60)
        okL = np.isfinite(t_[f"S_{m}"].to_numpy(float))
        prod = P[m][(B.split == sp).to_numpy()]
        meths = {"produção (V7.1)": prod}
        for meth in ("empirica", "binomial_negativa", "normal", "poisson"):
            meths[meth] = alt_probs(mf, yf, mt, meth)
        # recalibração isotônica da probabilidade de produção, ajustada na temporada de calibração
        cp = P[m][(B.season_label == cal_season).to_numpy()]
        yy = (yf[:, None] > LINES[None, :]); s = np.isfinite(cp) & (cp > .02) & (cp < .98)
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(cp[s], yy[s])
        meths["produção + isotônica"] = iso.predict(prod.ravel()).reshape(prod.shape)
        for k, pr in meths.items():
            r = scores(pr[okL], yt[okL], None, Lidx[okL], ref=prod[okL]); r.update(metric=m, split=sp, method=k, n=int(okL.sum()))
            res["alt"].append(r)
for k, v in res.items():
    pd.DataFrame(v).to_csv(OUT / f"a6_{k}.csv", index=False)
pd.set_option("display.width", 220)
print(pd.DataFrame(res["point"]).round(3).to_string())
print(pd.DataFrame(res["cover"]).round(3).to_string())
print(pd.DataFrame(res["prob"]).round(4).to_string())
print(pd.DataFrame(res["alt"]).round(4).to_string())
