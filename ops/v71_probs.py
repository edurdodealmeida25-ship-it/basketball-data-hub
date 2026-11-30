"""BDH — probabilidades experimentais pelo MÉTODO CONGELADO do V7.1 (só leitura; nada é gravado no registro prospectivo).

O registro guarda só média, mediana e quantis 10/90. Para que a probabilidade exibida use o mesmo método homologado,
este script refaz — com o código congelado do motor (challengers/*, scripts/project_v7.py no ENGINE_SHA) e os mesmos dados
da execução — as distribuições preditivas de cada jogador-alvo:
  - pontos: distribuição EMPÍRICA do resíduo por faixa de projeção (md.Uncertainty), centrada na média do V7.1;
  - rebotes, assistências, cestas de 3: BINOMIAL NEGATIVA com média do V7.1 e dispersão por faixa (md.CountNB).
Antes de exportar, confere que a média e a mediana refeitas batem com as registradas; jogador que não bate fica sem
probabilidade (nunca outro método no lugar).

Uso (na raiz do checkout do motor): python ops_src/ops/v71_probs.py --players P --teams T --rec-dir <registro> --out dist.csv
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

LINES = np.arange(0, 61) + 0.5
METHOD = dict(pts="empirica_por_faixa", reb="binomial_negativa", ast="binomial_negativa", fg3m="binomial_negativa")


def load_engine(root):
    sys.path.insert(0, str(root))
    from challengers import availability as av, bdh_io, candidate as cd, features as ft, model as md  # noqa: E402
    spec = importlib.util.spec_from_file_location("project_v7", root / "scripts" / "project_v7.py")
    pv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pv)
    return av, bdh_io, cd, ft, md, pv


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--teams", required=True)
    ap.add_argument("--rec-dir", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--engine-root", default=".")
    z = ap.parse_args()
    root = Path(z.engine_root).resolve()
    av, bdh_io, cd, ft, md, pv = load_engine(root)
    rec = Path(z.rec_dir)
    meta = json.loads((rec / "manifest.json").read_text())
    date = pd.Timestamp(meta["target_date"]).normalize()
    p = bdh_io.standardize(bdh_io.read_any(z.players), "players")
    t = bdh_io.standardize(bdh_io.read_any(z.teams), "teams")
    p, t = p[p.game_date < date].copy(), t[t.game_date < date].copy()
    fx = bdh_io.validate_fixtures(pd.read_csv(rec / "fixtures.csv", dtype={"game_id": str}))
    P, T = pv.build_target(p, t, fx, date)
    F0, R = ft.build(P, T)
    R["is_target"] = R.game_id.isin(set(fx.game_id))
    sp = rec / "status_pre_jogo.csv"
    status = av.load_status(str(sp), fx) if sp.exists() else None
    st = {} if status is None else {(a, b): c for a, b, c in zip(status.player_id, status.team_id, status.status)}
    pair = list(zip(R.player_id, R.team_id))
    override = pd.Series([0.0 if (R.is_target.iat[i] and st.get(k) == "out") else np.nan for i, k in enumerate(pair)], index=R.index)
    F = pv.with_redis(F0, R, override)
    E = F[(F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna()].reset_index(drop=True)
    tgt = E.synthetic.to_numpy()
    seasons = sorted(E.season_label.unique())
    hist = ~tgt
    calib_tgt = (E.season_label == seasons[-2]).to_numpy() & hist
    calib_fit = E.season_label.isin(seasons[:-2]).to_numpy()
    reg = pd.read_csv(rec / "shadow_projections.csv", dtype={"game_id": str}).set_index(pv.KEY)
    keys = E.loc[tgt, pv.KEY].reset_index(drop=True)
    rows, bad = [], 0
    mn = pd.Series(E.v3_min.to_numpy(), index=E.index)
    for s in md.M:
        X = md.stat_matrix(E, s, mn, ["decomp"]).to_numpy(float)
        y = E[s].to_numpy(float)
        mean = np.clip(md.pred_lin(md.fit_lin(X[hist], y[hist]), X), 0, None)[tgt]
        oos = np.clip(md.pred_lin(md.fit_lin(X[calib_fit], y[calib_fit]), X), 0, None)
        if cd.MEDIAN_METHOD[s] == "nb":
            dist = md.CountNB().fit(oos[calib_tgt], y[calib_tgt])
            med = dist.quantile(mean, .5)
            cdf = dist.cdf(mean)
            probs = np.stack([dist.prob_over(mean, np.full(len(mean), L), cdf=cdf) for L in LINES], axis=1)
        else:
            dist = md.Uncertainty().fit(oos[calib_tgt], y[calib_tgt])
            med = np.clip(dist.quantile(mean, .5), 0, None)
            probs = np.stack([dist.prob_over(mean, np.full(len(mean), L)) for L in LINES], axis=1)
        for i, k in enumerate(keys.itertuples(index=False)):
            r = reg.loc[tuple(k)] if tuple(k) in reg.index else None
            ok = r is not None and np.isclose(float(r["dec_mean_" + s]), mean[i], atol=1e-6) and np.isclose(float(r["dec_med_" + s]), med[i], atol=1e-6)
            bad += int(not ok)
            rows.append(dict(game_id=k.game_id, team_id=int(k.team_id), player_id=int(k.player_id), metric=s, method=METHOD[s], mean=round(float(mean[i]), 4),
                             median=float(med[i]), matches_record=bool(ok), p_over=json.dumps([round(float(x), 5) for x in probs[i]]) if ok else ""))
    out = pd.DataFrame(rows)
    out["lines"] = json.dumps(LINES.tolist())
    out["engine_spec"] = cd.SPEC_VERSION
    out["projection_run_id"] = meta.get("run_id")
    out.to_csv(z.out, index=False)
    print(json.dumps(dict(rows=len(out), mismatched=bad, spec=cd.SPEC_VERSION)))


if __name__ == "__main__":
    main()
