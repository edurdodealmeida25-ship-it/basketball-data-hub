"""BDH — validação cronológica do potencial coletivo (refinamentos do Eduardo, 01/12: itens 1, 2, 3 e 8).

Para cada jogo de um período, recalcula o esperado SÓ com jogos anteriores à data (igual à produção) e compara com o
realizado. Mede MAE, RMSE, viés e correlação, com intervalos de confiança por reamostragem de JOGOS (as duas equipes do
mesmo jogo saem juntas: dependência dentro do jogo respeitada). Compara com baselines simples:
  * liga            = média da liga até a véspera;
  * própria         = média da própria equipe na temporada (produção);
  * própria+adv.    = média entre a produção da equipe e a concessão do adversário na temporada.
Pesos das janelas (temporada, L20, L10, L5): escolhidos SÓ no período de calibração e avaliados depois, em períodos
posteriores (holdout cronológico). As janelas se sobrepõem: o L5 também está no L10, no L20 e na temporada.

Saídas: tabela por indicador e esquema (CSV), e `ops/potential_calibration.json` com a classe de previsibilidade de
cada indicador e os quantis dos resíduos (intervalos de previsão), estimados só na calibração.

Uso: python ops/potential_validation.py --teams <teams.parquet> --calib 2025-12-01:2026-02-28 \
        --holdout 2026-03-01:2026-04-12 --holdout 2026-11-01:2026-11-30 --out <pasta>
"""
import argparse
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

import potential as PT

METRICS = ["poss", "pace", "fga", "fgm", "miss", "fg_pct", "fg3a", "fg3m", "fg3_pct", "reb_avail", "oreb", "ast", "fta", "tov", "pts"]
PRIORITY = ["fg3a", "ast", "poss", "fga", "pts"]          # foco pedido (item 1): três, assistências, ritmo e volume ofensivo
WINDOWS = ["season", "l20", "l10", "l5"]
NAMED = {"temporada": dict(season=1), "L20": dict(l20=1), "L10": dict(l10=1), "L5": dict(l5=1),
         "atual 50/30/20": dict(season=0.5, l10=0.3, l5=0.2)}
PCT = {"fg_pct", "fg3_pct"}


def _swap(rows):
    """Linhas de uma equipe vistas pelo lado da concessão (o que os adversários fizeram contra ela)."""
    base = [c[3:] for c in rows.columns if c.startswith("al_")]
    r = rows.copy()
    for c in base:
        r[c], r["al_" + c] = rows["al_" + c], rows[c]
    return r


def collect(g, start, end, step=1):
    """Uma linha por equipe-jogo: taxas de cada janela, baselines e realizado."""
    dates = sorted(g[(g.game_date >= start) & (g.game_date <= end)].game_date.unique())[::step]
    out = []
    for d in dates:
        pre = g[g.game_date < d]
        if pre.game_id.nunique() < 60:
            continue
        lg, lgt = PT.League(pre), PT.league_team_table(pre, d)
        cur = pre.season_label.max()
        for r in g[(g.game_date == d) & (g.home == 1)].itertuples():
            h, a = int(r.team_id), int(r.opp_team_id)
            try:
                ex = {h: PT.expected_team(pre, lg, h, a, True, d, lgt), a: PT.expected_team(pre, lg, a, h, False, d, lgt)}
            except Exception:   # noqa: BLE001
                continue
            if min(ex[h]["n_a"], ex[h]["n_b"]) < PT.MIN_GAMES:
                continue
            real = g[g.game_id == r.game_id]
            for tid, oid in ((h, a), (a, h)):
                R = PT.realized_table(real[real.team_id == tid])
                A = pre[(pre.team_id == tid) & (pre.season_label == cur)]
                B = pre[(pre.team_id == oid) & (pre.season_label == cur)]
                own = {k: float(np.nanmean(v)) for k, v in PT.realized_table(A).items()}
                allowed = {k: float(np.nanmean(v)) for k, v in PT.realized_table(_swap(B)).items()}
                out.append(dict(date=d, game_id=r.game_id, team_id=tid, opp_id=oid, season=cur,
                                wins={w: x["rate"] for w, x in ex[tid]["wins"].items()},
                                wins_opp={w: x["rate"] for w, x in ex[oid]["wins"].items()},
                                real={k: float(R[k][0]) for k in METRICS}, league={k: lg.mean[k] for k in METRICS},
                                own={k: own[k] for k in METRICS}, own_opp={k: (own[k] + allowed[k]) / 2 for k in METRICS}))
    return out


def predict(rows, weights):
    """Valores esperados para um esquema de pesos (posses do jogo = média das duas equipes, como na produção)."""
    P = np.full((len(rows), len(METRICS)), np.nan)
    for i, r in enumerate(rows):
        ra = PT.combine_rates({w: dict(rate=v) for w, v in r["wins"].items()}, weights)
        rb = PT.combine_rates({w: dict(rate=v) for w, v in r["wins_opp"].items()}, weights)
        poss = (ra["poss"] + rb["poss"]) / 2
        v = PT.derive(ra, poss=poss)
        v["pace"] = (ra["pace"] + rb["pace"]) / 2
        P[i] = [v[k] for k in METRICS]
    return P


def matrix(rows, key):
    return np.array([[r[key][k] for k in METRICS] for r in rows], dtype=float)


def scores(pred, real, groups, base=None, B=600, seed=11):
    """MAE, RMSE, viés, r e IC 90% (bootstrap por jogo) do MAE e da diferença de MAE para `base`."""
    rng = np.random.default_rng(seed)
    ug, inv = np.unique(groups, return_inverse=True)
    err = pred - real
    out = {}
    for j, k in enumerate(METRICS):
        e = err[:, j]
        ok = np.isfinite(e)
        ae = np.abs(e)
        res = dict(n=int(ok.sum()), mae=float(np.nanmean(ae)), rmse=float(np.sqrt(np.nanmean(e ** 2))), bias=float(np.nanmean(e)),
                   r=float(np.corrcoef(pred[ok, j], real[ok, j])[0, 1]) if ok.sum() > 3 else np.nan)
        # bootstrap por jogo
        sums = np.bincount(inv, weights=np.where(ok, ae, 0), minlength=len(ug))
        cnt = np.bincount(inv, weights=ok.astype(float), minlength=len(ug))
        dsum = None
        if base is not None:
            db = np.abs(base[:, j] - real[:, j])
            okb = ok & np.isfinite(db)
            dsum = np.bincount(inv, weights=np.where(okb, ae - db, 0), minlength=len(ug))
            dcnt = np.bincount(inv, weights=okb.astype(float), minlength=len(ug))
        idx = rng.integers(0, len(ug), size=(B, len(ug)))
        bm = sums[idx].sum(1) / cnt[idx].sum(1)
        res["mae_lo"], res["mae_hi"] = np.percentile(bm, [5, 95])
        if dsum is not None:
            bd = dsum[idx].sum(1) / dcnt[idx].sum(1)
            res["dmae"] = float(dsum.sum() / dcnt.sum())
            res["dmae_lo"], res["dmae_hi"] = np.percentile(bd, [5, 95])
        out[k] = res
    return out


def grid(step=0.25):
    vals = np.arange(0, 1 + 1e-9, step)
    for c in itertools.product(vals, repeat=len(WINDOWS)):
        if abs(sum(c) - 1) < 1e-9:
            yield {w: float(x) for w, x in zip(WINDOWS, c) if x > 0}


def wname(w):
    return " ".join(f"{k}{int(round(100 * v))}" for k, v in w.items())


def run(teams, calib, holdouts, out, step_days=1):
    _, t = PT.load(pd.DataFrame(columns=["game_id", "game_date", "team_id", "opp_team_id", "player_id", "min"]), teams)
    g = PT.team_games(t)
    C = collect(g, *calib, step=step_days)
    Hs = [collect(g, *h, step=step_days) for h in holdouts]
    H = [r for hh in Hs for r in hh]
    realC, realH = matrix(C, "real"), matrix(H, "real")
    gC, gH = np.array([r["game_id"] for r in C]), np.array([r["game_id"] for r in H])
    # 1) escolha dos pesos SÓ na calibração: menor MAE relativo à liga, média dos indicadores prioritários
    lgC = matrix(C, "league")
    rel = {}
    for w in list(grid()) + list(NAMED.values()):
        P = predict(C, w)
        m = np.nanmean(np.abs(P - realC), axis=0) / np.nanmean(np.abs(lgC - realC), axis=0)
        rel[wname(w)] = (float(np.mean([m[METRICS.index(k)] for k in PRIORITY])), w)
    best_name, (best_score, best_w) = min(rel.items(), key=lambda kv: kv[1][0])
    schemes = dict(NAMED)
    schemes[f"escolhido na calibração ({best_name})"] = best_w
    rows = []
    for period, R_, real, grp in (("calibração", C, realC, gC), ("holdout", H, realH, gH)):
        base_lg, base_own, base_oo = matrix(R_, "league"), matrix(R_, "own"), matrix(R_, "own_opp")
        for name, P in [("liga", base_lg), ("própria", base_own), ("própria+adv.", base_oo)] + [(n, predict(R_, w)) for n, w in schemes.items()]:
            sc = scores(P, real, grp, base=base_oo)
            for k, v in sc.items():
                rows.append(dict(period=period, scheme=name, metric=k, **v))
    T = pd.DataFrame(rows)
    # 2) previsibilidade (holdout, esquema atual): ganho sobre o MELHOR baseline simples com IC 90% abaixo de zero
    cur = "atual 50/30/20"
    tiers, intervals = {}, {}
    Pc = predict(C, NAMED[cur])
    for j, k in enumerate(METRICS):
        h = T[(T.period == "holdout") & (T.metric == k)].set_index("scheme")
        best_base = min(("liga", "própria", "própria+adv."), key=lambda b: h.loc[b, "mae"])
        bb = {"liga": matrix(H, "league"), "própria": matrix(H, "own"), "própria+adv.": matrix(H, "own_opp")}[best_base]
        sc = scores(predict(H, NAMED[cur]), realH, gH, base=bb)[k]
        gain = -sc["dmae"] / h.loc[best_base, "mae"]
        predictive = sc["dmae_hi"] < 0 and gain >= 0.03
        tiers[k] = dict(tier="preditivo" if predictive else "contextual", best_baseline=best_base, mae=sc["mae"], mae_base=float(h.loc[best_base, "mae"]),
                        gain=float(gain), dmae_lo=float(sc["dmae_lo"]), dmae_hi=float(sc["dmae_hi"]), r=sc["r"], n=sc["n"])
        res = realC[:, j] - Pc[:, j]
        res = res[np.isfinite(res)]
        q10, q90 = np.percentile(res, [10, 90])
        # cobertura no holdout do intervalo estimado na calibração
        Ph = predict(H, NAMED[cur])[:, j]
        okh = np.isfinite(Ph) & np.isfinite(realH[:, j])
        cov = float(np.mean((realH[okh, j] >= Ph[okh] + q10) & (realH[okh, j] <= Ph[okh] + q90)))
        intervals[k] = dict(q10=float(q10), q90=float(q90), sd=float(np.std(res, ddof=1)), coverage_holdout=cov)
    cal = dict(generated_from=dict(calib=calib, holdouts=holdouts, n_calib=len(C), n_holdout=len(H)), weights_current=NAMED[cur],
               weights_best_calib=best_w, best_calib_score=best_score, tiers=tiers, intervals=intervals,
               rule="preditivo = no holdout cronológico, MAE do esquema atual menor que o do melhor baseline simples, com IC 90% (bootstrap por jogo) "
                    "da diferença abaixo de zero e ganho ≥ 3%; caso contrário, contextual (baixa previsibilidade).")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    T.to_csv(out / "potential_validation.csv", index=False)
    (out / "potential_calibration.json").write_text(json.dumps(cal, ensure_ascii=False, indent=1, default=lambda o: str(o.date()) if hasattr(o, "date") else float(o)))
    return T, cal


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teams", required=True)
    ap.add_argument("--calib", required=True)
    ap.add_argument("--holdout", action="append", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--step-days", type=int, default=1)
    z = ap.parse_args()
    sp = lambda s: tuple(pd.Timestamp(x) for x in s.split(":"))   # noqa: E731
    T, cal = run(z.teams, sp(z.calib), [sp(h) for h in z.holdout], z.out, z.step_days)
    print(json.dumps({k: v["tier"] for k, v in cal["tiers"].items()}, ensure_ascii=False))
    print("pesos escolhidos na calibração:", cal["weights_best_calib"])


if __name__ == "__main__":
    main()
