"""BDH V7.1 experimental — projeção prospectiva SOMBRA das candidatas congeladas.

Gera, lado a lado, o V3 replicado e as candidatas (média e mediana) para os jogos do calendário.
Nada substitui o V3. Só usa jogos de datas anteriores à data-alvo. Redistribuição por desfalques
só acontece em cenários com status DECLARADO no arquivo de status; nunca por ausências anteriores.
Jogos já iniciados no momento da execução são marcados e não contam como registro pré-jogo.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from challengers import availability as av, bdh_io, candidate as cd, features as ft, model as md   # noqa: E402

M = md.M
KEY = ["game_id", "team_id", "player_id"]


def build_target(p, t, fx, date):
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
            for pid in cur[(cur.team_id == tid) & cur.game_id.isin(recent)].player_id.unique():
                if last_team[pid] == tid:
                    prows.append(dict(game_id=f.game_id, player_id=pid, team_id=tid, opp_team_id=oid, game_date=date, season_label=season, home=home, synthetic=True))
    P = pd.concat([p.assign(synthetic=False), pd.DataFrame(prows)], ignore_index=True)
    P["synthetic"] = P.synthetic.astype(bool)
    return P, pd.concat([t, pd.DataFrame(trows)], ignore_index=True)


def with_redis(F, R, override):
    """Histórico: disponibilidade conhecida depois do fato. Jogos-alvo: só status declarado."""
    hist = ft.redistribution(R, None, oracle=True)
    tgt = ft.redistribution(R, None, p_override=override)
    red = hist.where(~R.is_target, tgt).add_suffix("_or")
    G = F.drop(columns=[c for c in F.columns if c.endswith("_or")], errors="ignore").merge(pd.concat([R[KEY], red], axis=1), on=KEY, how="left")
    for c in ("redis_min", "rel_tsa", "rel_ast", "rel_reb"):
        G[c] = 0.0
    return md.prep(G)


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
    P, T = build_target(p, t, fx, date)
    F0, R = ft.build(P, T)
    R["is_target"] = R.game_id.isin(set(fx.game_id))
    status = av.load_status(z.status, fx) if z.status else None
    st = {} if status is None else {(a, b): c for a, b, c in zip(status.player_id, status.team_id, status.status)}
    pair = list(zip(R.player_id, R.team_id))
    base_override = pd.Series([0.0 if (R.is_target.iat[i] and st.get(k) == "out") else np.nan for i, k in enumerate(pair)], index=R.index)
    elig = lambda F: F[(F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna()].reset_index(drop=True)
    E = elig(with_redis(F0, R, base_override))
    tgt = E.synthetic.to_numpy()
    if tgt.sum() == 0:
        raise ValueError("Nenhuma projeção gerada — conferir IDs e calendário")
    seasons = sorted(E.season_label.unique())
    hist = ~tgt
    calib_tgt = (E.season_label == seasons[-2]).to_numpy() & hist
    calib_fit = E.season_label.isin(seasons[:-2]).to_numpy()
    res = E.loc[tgt, KEY + ["opp_team_id", "prior_games", "c_miss"]].copy()
    res["v3_min"] = E.v3_min[tgt]
    for s in M + ["pra"]:
        res["v3_" + s] = E["v3_" + s][tgt].to_numpy()
    res = pd.concat([res, cd.fit_predict(E, hist, calib_fit, calib_tgt)[tgt]], axis=1)
    res["dec_mean_pra"] = res[["dec_mean_" + s for s in ("pts", "reb", "ast")]].sum(axis=1)
    sc_models = cd.fit_scenario(E, hist)
    base = pd.concat([E.loc[tgt, KEY], cd.predict_scenario(E, sc_models)[tgt]], axis=1)
    res = res.merge(base, on=KEY, how="left")
    res = av.apply_status(res, status) if status is not None else res.assign(status="unverified", valid_projection=True, conditional=True)
    res = res.merge(fx[["game_id", "start_utc", "started_at_run"]], on="game_id", how="left")
    res["spec_version"] = cd.SPEC_VERSION
    res["generated_at_utc"] = pd.Timestamp.now(tz="UTC").isoformat()
    res["target_date"] = z.date
    res["adjustment_applied_to_baseline"] = False
    res["record_type"] = np.where(res.started_at_run, "generated_after_tipoff_not_pregame_record", "prospective_shadow_candidate_not_promoted")
    res.to_csv(out / "shadow_projections.csv", index=False)
    # cenários condicionais: cada jogador em dúvida, fora × joga (demais declarados como no relatório)
    scen = []
    if status is not None:
        doubt = status[status.status.isin(["questionable", "doubtful"])]
        rt = R[R.is_target].set_index(["player_id", "team_id"])
        for d in doubt.itertuples():
            if (d.player_id, d.team_id) not in rt.index or rt.loc[(d.player_id, d.team_id), "m_e3"] < 15:
                continue
            for label, val in (("fora", 0.0), ("joga", 1.0)):
                ov = base_override.copy()
                ov[[R.is_target.iat[i] and k == (d.player_id, d.team_id) for i, k in enumerate(pair)]] = val
                Es = elig(with_redis(F0, R, ov))
                not_out = np.array([st.get(k) != "out" for k in zip(Es.player_id, Es.team_id)])
                k2 = Es.synthetic.to_numpy() & (Es.team_id == d.team_id).to_numpy() & (Es.player_id != d.player_id).to_numpy() & not_out
                s = pd.concat([Es.loc[k2, KEY], cd.predict_scenario(Es, sc_models)[k2]], axis=1)
                s.insert(0, "cenario", f"{d.player_id}:{label}"); s.insert(1, "jogador_em_duvida", d.player_id); s.insert(2, "hipotese", label)
                scen.append(s)
    if scen:
        S = pd.concat(scen, ignore_index=True)
        S["metodo"] = "condicional a status declarado; modelo ajustado com disponibilidade conhecida depois do fato"
        S.to_csv(out / "shadow_scenarios.csv", index=False)
    inputs = dict(players=z.players, teams=z.teams, fixtures=z.fixtures)
    if z.status:
        inputs["status"] = z.status
    man = bdh_io.write_manifest(out, "prospective_shadow_candidate", inputs, dict(
        spec_version=cd.SPEC_VERSION, target_date=z.date, history_max_date=str(p.game_date.max().date()), projections=int(len(res)),
        games_started_at_run=int(fx.started_at_run.sum()), status_rows=0 if status is None else int(len(status)),
        scenarios=int(len(scen) // 2), automatic_redistribution="disabled"), require_rows=len(res))
    print(json.dumps({k: man[k] for k in ("run_id", "mode", "spec_version", "target_date", "history_max_date", "projections", "games_started_at_run", "scenarios")}, indent=1))


if __name__ == "__main__":
    main()
