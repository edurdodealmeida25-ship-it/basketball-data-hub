"""BDH V7 experimental — projeção prospectiva SOMBRA dos módulos desafiantes.

Gera, lado a lado, o V3 replicado e os desafiantes para os jogos do calendário informado.
Nenhum ajuste é promovido nem substitui o V3. Só usa jogos de datas anteriores à data-alvo.
Jogos que já tinham começado no momento da execução são marcados e não valem como registro pré-jogo.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from challengers import availability as av, bdh_io, features as ft, model as md   # noqa: E402

M = md.M
ADJ_ALL = ["role", "def", "func", "sim", "h2h", "ctx", "redis"]


def main():
    ap = argparse.ArgumentParser()
    for k in ("players", "teams", "fixtures", "date", "out"):
        ap.add_argument("--" + k, required=True)
    ap.add_argument("--status", help="CSV de status pré-jogo verificado (ver challengers/availability.py)")
    z = ap.parse_args()
    date = pd.Timestamp(z.date).normalize()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=False)
    p = bdh_io.standardize(bdh_io.read_any(z.players), "players")
    t = bdh_io.standardize(bdh_io.read_any(z.teams), "teams")
    p, t = p[p.game_date < date].copy(), t[t.game_date < date].copy()
    fx = bdh_io.validate_fixtures(pd.read_csv(z.fixtures, dtype={"game_id": str}))
    season = f"{date.year if date.month >= 10 else date.year - 1}-{(date.year + 1 if date.month >= 10 else date.year) % 100:02d}"
    cur = p[p.season_label == season].sort_values("game_date")
    if cur.empty:
        raise ValueError("Sem histórico na temporada")
    last_team = cur.groupby("player_id").team_id.last()
    trows, prows = [], []
    for f in fx.itertuples():
        for tid, oid, home in ((f.home_team_id, f.away_team_id, 1.0), (f.away_team_id, f.home_team_id, 0.0)):
            trows.append(dict(game_id=f.game_id, team_id=tid, opp_team_id=oid, game_date=date, season_label=season, home=home))
            recent = t[(t.team_id == tid) & (t.season_label == season)].sort_values("game_date").game_id.tail(10)
            roster = cur[(cur.team_id == tid) & cur.game_id.isin(recent)].player_id.unique()
            for pid in roster:
                if last_team[pid] == tid:
                    prows.append(dict(game_id=f.game_id, player_id=pid, team_id=tid, opp_team_id=oid, game_date=date, season_label=season, home=home, synthetic=True))
    p["synthetic"] = False
    P = pd.concat([p, pd.DataFrame(prows)], ignore_index=True)
    P["synthetic"] = P.synthetic.astype(bool)
    T = pd.concat([t, pd.DataFrame(trows)], ignore_index=True)
    F, R = ft.build(P, T)
    syn_games = set(fx.game_id)
    R["is_target"] = R.game_id.isin(syn_games)
    pplay = ft.pplay_table(R, ~R.is_target)
    status, override = None, None
    if z.status:
        status = av.load_status(z.status, fx)
        outs = set(map(tuple, status[status.status == "out"][["player_id", "team_id"]].to_numpy()))
        is_out = R.is_target & pd.Series([(a, b) in outs for a, b in zip(R.player_id, R.team_id)], index=R.index)
        override = pd.Series(np.where(is_out, 0.0, np.nan), index=R.index)
    key = ["game_id", "team_id", "player_id"]
    F = F.merge(pd.concat([R[key], ft.redistribution(R, pplay, p_override=override)], axis=1), on=key, how="left")
    for c in ("redis_min_or", "rel_tsa_or", "rel_ast_or", "rel_reb_or"):
        F[c] = 0.0
    F = md.prep(F)
    elig = (F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna()
    E = F[elig].reset_index(drop=True)
    tgt = E.synthetic.to_numpy()
    if tgt.sum() == 0:
        raise ValueError("Nenhuma projeção gerada — conferir IDs e calendário")
    seasons = sorted(E.season_label.unique())
    oos = (E.season_label == seasons[-2]).to_numpy() & ~tgt          # última temporada completa: resíduos fora da amostra
    early = E.season_label.isin(seasons[:-2]).to_numpy()
    hist = ~tgt
    res = E.loc[tgt, ["game_id", "player_id", "team_id", "opp_team_id", "prior_games", "c_miss"]].copy()
    res["v3_min"] = E.v3_min[tgt]
    for name, mv, groups in (("core", ["struct"], ["decomp"]), ("full", ["struct", "ctx", "redis"], ["decomp"] + ADJ_ALL)):
        Xm = E[md.min_cols(mv)].to_numpy(float)
        ymin = E.minutes_numeric.to_numpy(float)
        mn_all = np.clip(md.pred_lin(md.fit_lin(Xm[hist], ymin[hist]), Xm), 0, 48)
        mn_early = np.clip(md.pred_lin(md.fit_lin(Xm[early], ymin[early]), Xm), 0, 48)
        res[name + "_min"] = mn_all[tgt]
        for s in M:
            X = md.stat_matrix(E, s, pd.Series(mn_all, index=E.index), groups).to_numpy(float)
            y = E[s].to_numpy(float)
            pr = np.clip(md.pred_lin(md.fit_lin(X[hist], y[hist]), X), 0, None)
            res[f"{name}_{s}"] = pr[tgt]
            Xe = md.stat_matrix(E, s, pd.Series(mn_early, index=E.index), groups).to_numpy(float)
            pe = np.clip(md.pred_lin(md.fit_lin(Xe[early], y[early]), Xe), 0, None)
            u = md.Uncertainty().fit(pe[oos], y[oos])
            res[f"{name}_{s}_p10"], res[f"{name}_{s}_p90"] = np.clip(u.quantile(pr[tgt], 0.1), 0, None), u.quantile(pr[tgt], 0.9)
        res[name + "_pra"] = res[[f"{name}_{s}" for s in ("pts", "reb", "ast")]].sum(axis=1)
    for s in M + ["pra"]:
        res["v3_" + s] = E["v3_" + s][tgt].to_numpy()
    res = av.apply_status(res, status) if status is not None else res.assign(status="unverified", valid_projection=True, conditional=True)
    res = res.merge(fx[["game_id", "start_utc", "started_at_run"]], on="game_id", how="left")
    res["adjustment_applied_to_baseline"] = False
    res["record_type"] = np.where(res.started_at_run, "generated_after_tipoff_not_pregame_record", "prospective_shadow_challenger_not_promoted")
    res.to_csv(out / "shadow_projections.csv", index=False)
    inputs = dict(players=z.players, teams=z.teams, fixtures=z.fixtures)
    if z.status:
        inputs["status"] = z.status
    man = bdh_io.write_manifest(out, "prospective_shadow_challenger", inputs, dict(
        target_date=z.date, history_max_date=str(p.game_date.max().date()), projections=int(len(res)),
        games_started_at_run=int(fx.started_at_run.sum()), status_rows=0 if status is None else int(len(status)),
        probabilities="intervalos empíricos 10–90% (resíduos fora da amostra); sem probabilidade frente a linhas"), require_rows=len(res))
    print(json.dumps({k: man[k] for k in ("run_id", "mode", "target_date", "history_max_date", "projections", "games_started_at_run")}, indent=1))


if __name__ == "__main__":
    main()
