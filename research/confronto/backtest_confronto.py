"""Backtest temporal fora da amostra do motor de confronto (sombra) contra o motor atual.

Desenho (fixado antes de rodar; mesmo corte do V7/V7.1):
- DESENV 2023-24 + 2024-25 · VALID 2025-26 · TESTE 2026-27 (até a última data da base).
- Números da VALID: modelos ajustados só no DESENV. Números do TESTE: reajustados em DESENV + VALID.
- Distribuições ajustadas em resíduos fora da amostra (temporada anterior à avaliada), como no motor.
- Hiperparâmetros do fator (largura do núcleo de perfil h, encolhimento kp) escolhidos SÓ na VALID.
- Régua do projeto para "melhorou": ganho ≥ 0,5% do erro do motor atual com IC 95% < 0 na VALID e
  confirmado no TESTE. Correção de Holm na família (variantes × mercados) do TESTE.
- IC por reamostragem de DATAS (jogos do mesmo dia são correlacionados; mercados do mesmo jogador também).
- Replay histórico NÃO é registro pré-jogo: sem status de lesão, sem escalação, sem linhas de casas.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from challengers import bdh_io, model as md   # noqa: E402
import confronto as cf   # noqa: E402

KEY = ["game_id", "team_id", "player_id"]
GRID = [(None, 80, 0)] + [(h, 80, kp) for h in (0.75, 1.5) for kp in (20, 80)]
KU = 10.0
MARKETS = cf.STATS + cf.EXTRA
REPS = 1000


def boot(a, b, dates, reps=REPS, seed=11):
    """Δ média (a − b) com IC por reamostragem de datas e p bilateral."""
    df = pd.DataFrame(dict(a=a, b=b, d=dates)).groupby("d").agg(a=("a", "sum"), b=("b", "sum"), n=("a", "size"))
    A, B, N = df.a.to_numpy(), df.b.to_numpy(), df.n.to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(A), size=(reps, len(A)))
    dl = A[idx].sum(1) / N[idx].sum(1) - B[idx].sum(1) / N[idx].sum(1)
    d0 = A.sum() / N.sum() - B.sum() / N.sum()
    # p bilateral pela aproximação normal com o desvio da reamostragem (o p empírico tem piso 1/reps, que
    # tornaria a correção de Holm impossível de passar com ~100 testes)
    sd = float(dl.std(ddof=1))
    p = math.erfc(abs(d0) / (sd * math.sqrt(2))) if sd > 0 else 1.0
    return float(d0), float(np.quantile(dl, .025)), float(np.quantile(dl, .975)), float(p)


def holm(pvals):
    p = np.asarray(pvals, float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    run = 0.0
    for i, k in enumerate(order):
        run = max(run, (len(p) - i) * p[k])
        adj[k] = min(run, 1.0)
    return adj


def lines_for(mean0, s):
    step = 2.0 if s in ("pts", "pra", "pr", "pa", "fga") else 1.0
    c = np.floor(mean0) + 0.5
    return [np.clip(c - step, 0.5, None), c, c + step]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--out", required=True); ap.add_argument("--window-start", default="2026-11-29")
    ap.add_argument("--grid", default="full", help="full | small (teste rápido)")
    z = ap.parse_args()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    p = bdh_io.standardize(bdh_io.read_any(z.players), "players")
    t = bdh_io.standardize(bdh_io.read_any(z.teams), "teams")
    F, _ = cf.base_features(p, t)
    seasons = sorted(F.season_label.unique())
    if len(seasons) < 4:
        raise ValueError(f"preciso de 4 temporadas, há {seasons}")
    DEV, VAL, TEST = seasons[:2], seasons[2], seasons[3]
    E = ((F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna() & ~F.synthetic).to_numpy()
    S, pbar = cf.opponent_sums(F)
    sea = F.season_label.to_numpy()
    dates = F.game_date.to_numpy()
    grid = GRID if z.grid == "full" else GRID[:2]

    def run_variant(f, N, U, s, variant, mctx, fit_mask, cal_fit, cal_tgt):
        X = cf.design(F, N, f, U, s, variant, mctx)
        y = F[s].to_numpy(float)
        mean, _ = cf.fit_mean(X, y, fit_mask & E)
        oos, _ = cf.fit_mean(X, y, cal_fit & E)
        dist = cf.Dist(cf.DIST_KIND[s]).fit(oos[cal_tgt & E], y[cal_tgt & E])
        return mean, oos, dist

    masks = {
        VAL: dict(fit=np.isin(sea, DEV), cal_fit=sea == DEV[0], cal_tgt=sea == DEV[1], ev=E & (sea == VAL)),
        TEST: dict(fit=np.isin(sea, DEV + [VAL]), cal_fit=np.isin(sea, DEV), cal_tgt=sea == VAL, ev=E & (sea == TEST)),
    }

    # 1) escolha do fator (h, kp) só na VALID, pela variante de transferência integral
    choice_rows, cache = [], {}
    for h, kt, kp in grid:
        f = cf.factors(S, pbar, h, kt, kp)
        N = cf.neutral_rates(F, f)
        U = cf.additive(S, h, KU)
        cache[(h, kt, kp)] = (f, N, U)
        m = masks[VAL]
        rel = []
        for s in cf.STATS:
            y = F[s].to_numpy(float)
            v0, _, _ = run_variant(f, N, U, s, "V0_motor_atual", None, m["fit"], m["cal_fit"], m["cal_tgt"])
            v3, _, _ = run_variant(f, N, U, s, "V3m_transfer_mult", None, m["fit"], m["cal_fit"], m["cal_tgt"])
            e = m["ev"]
            rel.append(np.abs(v3[e] - y[e]).mean() / np.abs(v0[e] - y[e]).mean() - 1)
            choice_rows.append(dict(h=h, kt=kt, kp=kp, stat=s, rel_mae_v3m_vs_v0=rel[-1]))
        choice_rows.append(dict(h=h, kt=kt, kp=kp, stat="media", rel_mae_v3m_vs_v0=float(np.mean(rel))))
    ch = pd.DataFrame(choice_rows)
    ch.to_csv(out / "escolha_fator_valid.csv", index=False)
    best = ch[(ch.stat == "media") & ch.h.notna()].sort_values("rel_mae_v3m_vs_v0").iloc[0]
    chosen = (float(best.h), int(best.kt), int(best.kp))
    f, N, U = cache[chosen]
    fT = cache[GRID[0]][0]          # defesa inteira (h = None) para a referência V2t
    f = f.assign(**{"fst_" + s: fT["fs_" + s] for s in cf.STAT_COMP})

    # 2) minutos de contexto (ridge), por corte
    ymin = F.minutes_numeric.to_numpy(float)
    Xm = cf.ctx_minutes_matrix(F)
    Xm = np.where(np.isfinite(Xm), Xm, 0.0)
    mctx = {}
    min_rows = []
    for ev_season, m in masks.items():
        mc, _ = cf.fit_mean(Xm, ymin, m["fit"] & E)
        mctx[ev_season] = pd.Series(np.clip(mc, 0, 48), index=F.index)
        e = m["ev"]
        for name, pred in (("V3_minutos", F.v3_min.to_numpy()), ("contexto", mc)):
            min_rows.append(dict(temporada=ev_season, modelo=name, mae=float(np.abs(pred[e] - ymin[e]).mean()),
                                 vies=float((pred[e] - ymin[e]).mean()), n=int(e.sum())))
        d0, lo, hi, pv = boot(np.abs(mc[e] - ymin[e]), np.abs(F.v3_min.to_numpy()[e] - ymin[e]), dates[e])
        min_rows.append(dict(temporada=ev_season, modelo="Δ contexto − V3", mae=d0, ic_lo=lo, ic_hi=hi, p=pv))
    pd.DataFrame(min_rows).to_csv(out / "minutos.csv", index=False)

    # 3) todas as variantes, mercados simples e combinados
    rows, prob_rows, calib_rows, sel_rows, cov_rows, sched_rows = [], [], [], [], [], []
    preds = {}
    for ev_season, m in masks.items():
        e = m["ev"]
        for s in MARKETS:
            y = F[s].to_numpy(float)
            res = {}
            for v in cf.VARIANTS:
                if s in cf.EXTRA and v == "V0_motor_atual":
                    pass   # para mercados novos o "V0" é a mesma decomposição crua (sem motor oficial)
                res[v] = run_variant(f, N, U, s, v, mctx[ev_season], m["fit"], m["cal_fit"], m["cal_tgt"])
            preds[(ev_season, s)] = res
        for s, comp in cf.COMBOS.items():
            y = sum(F[c].to_numpy(float) for c in comp)
            res = {}
            for v in cf.VARIANTS:
                mean = sum(preds[(ev_season, c)][v][0] for c in comp)
                oos = sum(preds[(ev_season, c)][v][1] for c in comp)
                dist = cf.Dist("emp").fit(oos[m["cal_tgt"] & E], y[m["cal_tgt"] & E])
                res[v] = (mean, oos, dist)
            preds[(ev_season, s)] = res
        for s in MARKETS + list(cf.COMBOS):
            y = (F[s].to_numpy(float) if s in F.columns and s not in cf.COMBOS else sum(F[c].to_numpy(float) for c in cf.COMBOS[s]))
            res = preds[(ev_season, s)]
            m0 = res["V0_motor_atual"][0]
            L = lines_for(m0[e], s)
            for v, (mean, _, dist) in res.items():
                err = mean[e] - y[e]
                r = dict(temporada=ev_season, mercado=s, variante=v, n=int(e.sum()), mae=float(np.abs(err).mean()),
                         rmse=float(np.sqrt((err ** 2).mean())), vies=float(err.mean()))
                if v != "V0_motor_atual":
                    d0, lo, hi, pv = boot(np.abs(err), np.abs(m0[e] - y[e]), dates[e])
                    r.update(dmae=d0, dmae_lo=lo, dmae_hi=hi, dmae_rel=d0 / np.abs(m0[e] - y[e]).mean(), p=pv)
                rows.append(r)
                q10, q90 = dist.quantile(mean[e], .1), dist.quantile(mean[e], .9)
                cov_rows.append(dict(temporada=ev_season, mercado=s, variante=v, cobertura_10_90=float(((y[e] >= q10) & (y[e] <= q90)).mean()),
                                     largura_media=float((q90 - q10).mean())))
                briers, lls, P_all, Y_all = [], [], [], []
                for Lk in L:
                    pr_ = np.clip(dist.prob_over(mean[e], Lk), 1e-4, 1 - 1e-4)
                    yy = (y[e] > Lk).astype(float)
                    briers.append((pr_ - yy) ** 2); lls.append(-(yy * np.log(pr_) + (1 - yy) * np.log(1 - pr_)))
                    P_all.append(pr_); Y_all.append(yy)
                B = np.mean(briers, axis=0); LL = np.mean(lls, axis=0)
                preds[(ev_season, s)][v] = (mean, res[v][1], dist, B)
                pr = dict(temporada=ev_season, mercado=s, variante=v, brier=float(B.mean()), logloss=float(LL.mean()))
                if v != "V0_motor_atual":
                    B0 = preds[(ev_season, s)]["V0_motor_atual"][3] if len(preds[(ev_season, s)]["V0_motor_atual"]) > 3 else None
                    if B0 is not None:
                        d0, lo, hi, pv = boot(B, B0, dates[e])
                        pr.update(dbrier=d0, dbrier_lo=lo, dbrier_hi=hi, p=pv)
                prob_rows.append(pr)
                Pc, Yc = np.concatenate(P_all), np.concatenate(Y_all)
                bins = np.clip((Pc * 10).astype(int), 0, 9)
                for b in range(10):
                    k = bins == b
                    if k.sum():
                        calib_rows.append(dict(temporada=ev_season, mercado=s, variante=v, faixa=f"{b/10:.1f}-{(b+1)/10:.1f}",
                                               n=int(k.sum()), prevista=float(Pc[k].mean()), observada=float(Yc[k].mean())))
                # viés de seleção: só as leituras "fortes" do próprio modelo na linha central
                pc = P_all[1]
                strong = np.abs(pc - .5) >= .15
                if strong.sum():
                    side = pc[strong] >= .5
                    pw = np.where(side, pc[strong], 1 - pc[strong]); hit = np.where(side, Y_all[1][strong], 1 - Y_all[1][strong])
                    sel_rows.append(dict(temporada=ev_season, mercado=s, variante=v, n=int(strong.sum()), chance_media=float(pw.mean()),
                                         acerto=float(hit.mean())))
            # sequência facilitada pelo calendário: resíduo por terço da "maciez" dos últimos adversários
            if s in cf.STATS:
                raw = cf.decomp(F, N, F.v3_min, False)[s].to_numpy()
                neu = cf.decomp(F, N, F.v3_min, True)[s].to_numpy()
                soft = raw / np.where(neu > 0, neu, np.nan)
                q = pd.qcut(pd.Series(soft[e]), 3, labels=["adversários fortes", "médios", "adversários fracos"], duplicates="drop")
                for v in ("V0_motor_atual", "V1_normalizacao", "V3m_transfer_mult"):
                    mean = res[v][0]
                    g = pd.DataFrame(dict(q=q.to_numpy(), r=(y[e] - mean[e]))).groupby("q", observed=True).r.agg(["mean", "size"])
                    for lab, row in g.iterrows():
                        sched_rows.append(dict(temporada=ev_season, mercado=s, variante=v, terco=lab, residuo_medio=float(row["mean"]), n=int(row["size"])))
    M = pd.DataFrame(rows)
    T = M[(M.temporada == TEST) & M.p.notna()].copy()
    T["p_holm"] = holm(T.p.to_numpy())
    M = M.merge(T[["temporada", "mercado", "variante", "p_holm"]], how="left")
    M.to_csv(out / "metricas.csv", index=False)
    Pb = pd.DataFrame(prob_rows)
    TP = Pb[(Pb.temporada == TEST) & Pb.p.notna()].copy()
    TP["p_holm"] = holm(TP.p.to_numpy())
    Pb = Pb.merge(TP[["temporada", "mercado", "variante", "p_holm"]], how="left")
    Pb.to_csv(out / "probabilidades.csv", index=False)
    pd.DataFrame(calib_rows).to_csv(out / "calibracao.csv", index=False)
    pd.DataFrame(sel_rows).to_csv(out / "selecao_fortes.csv", index=False)
    pd.DataFrame(cov_rows).to_csv(out / "cobertura.csv", index=False)
    pd.DataFrame(sched_rows).to_csv(out / "calendario_facilitado.csv", index=False)

    # 4) veredito por mercado com a régua do projeto (VALID decide; TESTE confirma)
    ver = []
    for s in MARKETS + list(cf.COMBOS):
        for v in cf.VARIANTS:
            if v == "V0_motor_atual":
                continue
            a = M[(M.mercado == s) & (M.variante == v) & (M.temporada == VAL)].iloc[0]
            b = M[(M.mercado == s) & (M.variante == v) & (M.temporada == TEST)].iloc[0]
            pv = a.dmae_rel <= -0.005 and a.dmae_hi < 0
            pt = b.dmae_hi < 0 and (b.p_holm if pd.notna(b.p_holm) else 1) < 0.05
            pa = Pb[(Pb.mercado == s) & (Pb.variante == v) & (Pb.temporada == VAL)].iloc[0]
            pt_ = Pb[(Pb.mercado == s) & (Pb.variante == v) & (Pb.temporada == TEST)].iloc[0]
            ver.append(dict(mercado=s, variante=v, valid_rel=a.dmae_rel, valid_ic_hi=a.dmae_hi, teste_rel=b.dmae_rel, teste_ic_hi=b.dmae_hi,
                            teste_p_holm=b.p_holm, valid_dbrier=pa.dbrier, teste_dbrier=pt_.dbrier, teste_dbrier_ic_hi=pt_.dbrier_hi,
                            teste_dbrier_p_holm=pt_.p_holm, veredito="melhorou" if pv and pt else ("precisa de mais evidência" if pv else "não agregou")))
    pd.DataFrame(ver).to_csv(out / "veredito.csv", index=False)

    # 5) previsões do TESTE na janela com mercado registrado (para a validação de mercado e a auditoria pós-jogo)
    w = masks[TEST]["ev"] & (F.game_date >= pd.Timestamp(z.window_start)).to_numpy()
    gs = F.groupby(["player_id", "season_label"])
    keep = F.loc[w, KEY + ["game_date", "opp_team_id", "home", "minutes_numeric", "v3_min", "prior_games", "tsa", "fga", "fg3a", "fta",
                           "pts", "reb", "ast", "fg3m", "stl", "blk", "exp_margin", "b2b"]].copy()
    keep["min_ctx"] = mctx[TEST][w].to_numpy()
    for c in [x for x in ("player_name", "team_abbreviation", "matchup") if x in F.columns]:
        keep[c] = F.loc[w, c].to_numpy()
    for c in cf.VOL:                                   # componentes: para a auditoria pós-jogo e o relatório
        keep["r_" + c] = F.loc[w, "r_" + c].to_numpy(); keep["rn_" + c] = N.loc[w, "rn_" + c].to_numpy()
        keep["f_" + c] = f.loc[w, "f_" + c].to_numpy(); keep["ft_" + c] = f.loc[w, "ft_" + c].to_numpy()
    for c, col in (("pps", "eff_pps"), ("fg3p", "eff_fg3")):
        keep["e_" + c] = F.loc[w, col].to_numpy(); keep["en_" + c] = N.loc[w, "en_" + c].to_numpy()
        keep["f_" + c] = f.loc[w, "f_" + c].to_numpy(); keep["ft_" + c] = f.loc[w, "ft_" + c].to_numpy()
    keep["obs_defesa"] = S.loc[w, "N_obs"].to_numpy()
    for h_ in (0.75, 1.5):
        keep[f"obs_perfil{h_}"] = S.loc[w, f"SW{h_}_pts"].to_numpy()
    raw = cf.decomp(F, N, F.v3_min, False); neu = cf.decomp(F, N, F.v3_min, True)
    lad = {}
    for s in MARKETS + list(cf.COMBOS):
        comp = cf.COMBOS.get(s, (s,))
        hab = sum(gs[c].transform(lambda x: x.shift().expanding().mean()) for c in comp)
        l10 = sum(gs[c].transform(lambda x: x.shift().rolling(10, min_periods=3).mean()) for c in comp)
        keep[f"{s}_temporada"] = hab[w].to_numpy(); keep[f"{s}_L10"] = l10[w].to_numpy()
        keep[f"{s}_cru"] = sum(raw[c] for c in comp)[w].to_numpy()
        keep[f"{s}_neutro"] = sum(neu[c] for c in comp)[w].to_numpy()
        if s in cf.STAT_COMP:
            keep[f"{s}_fator"] = f["fs_" + s][w].to_numpy(); keep[f"{s}_fator_defesa"] = f["fst_" + s][w].to_numpy()
            keep[f"{s}_unid_semelhantes"] = U["u_" + s][w].to_numpy(); keep[f"{s}_sup_semelhantes"] = U["ov_" + s][w].to_numpy()
            keep[f"{s}_peso_semelhantes"] = U["nw_" + s][w].to_numpy()
        for v in ("V0_motor_atual", "V1_normalizacao", "V3m_transfer_mult", "V4_contexto", "V5_completo"):
            mean, _, dist = preds[(TEST, s)][v][:3]
            tag = v.split("_")[0]
            keep[f"{s}_{tag}"] = mean[w]
            keep[f"{s}_{tag}_p10"] = dist.quantile(mean[w], .1); keep[f"{s}_{tag}_p90"] = dist.quantile(mean[w], .9)
            hi = 60 if s in ("pts", "pra", "pr", "pa", "fga") else 25
            Ls = np.arange(0.5, hi, 1.0)
            pm = np.column_stack([dist.prob_over(mean[w], np.full(w.sum(), Lk)) for Lk in Ls])
            lad[(s, tag)] = pm.astype(np.float16)
    keep = keep.reset_index(drop=True)
    keep["game_id"] = keep.game_id.astype(str)
    keep.to_csv(out / "previsoes_janela.csv.gz", index=False)
    np.savez_compressed(out / "escadas_janela.npz", **{f"{s}__{tag}": v for (s, tag), v in lad.items()})
    meta = dict(desenv=DEV, valid=VAL, teste=TEST, fator_escolhido=dict(h=chosen[0], kt=chosen[1], kp=chosen[2]), ku=KU,
                base_ultima_data=str(F.game_date.max().date()), linhas=int(len(F)), elegiveis=int(E.sum()),
                janela_inicio=z.window_start, janela_linhas=int(w.sum()), escada="0.5,1.5,... (pts/combos/fga até 59.5; demais até 24.5)",
                pbar=pbar, variantes=cf.VARIANTS)
    (out / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=str))
    print(json.dumps(dict(fator=meta["fator_escolhido"], teste=TEST, janela=int(w.sum())), ensure_ascii=False))
    print(pd.read_csv(out / "veredito.csv").to_string())


if __name__ == "__main__":
    main()
