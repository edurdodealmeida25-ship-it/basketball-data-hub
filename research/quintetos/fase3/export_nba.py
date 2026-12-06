"""Fase 3 — exporta, por jogador-jogo, o box oficial da NBA, a elegibilidade do E1/V7.1, os minutos do V3 e do E1
congelado (TIT) e o V7.1 reconstruído (v3 + decomp), casados ao atleta/jogo da ESPN. Só leitura; roda no Actions.

Reproduz a construção do E1 (research/e1/e1_retro.py, branch claude/project-thread-ulpfyc) sem reajustar nada:
os minutos do E1 usam os coeficientes congelados em research/e1/out/e1_congelado.json.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from challengers import bdh_io, features as ft, model as md  # noqa: E402

Q = Path(__file__).resolve().parents[1]
P3 = json.loads((Path(__file__).with_name("params_fase3.json")).read_text())
IDS = dict(ATL=1610612737, BOS=1610612738, BKN=1610612751, CHA=1610612766, CHI=1610612741, CLE=1610612739,
           DAL=1610612742, DEN=1610612743, DET=1610612765, GS=1610612744, HOU=1610612745, IND=1610612754,
           LAC=1610612746, LAL=1610612747, MEM=1610612763, MIA=1610612748, MIL=1610612749, MIN=1610612750,
           NO=1610612740, NY=1610612752, OKC=1610612760, ORL=1610612753, PHI=1610612755, PHX=1610612756,
           POR=1610612757, SAC=1610612758, SA=1610612759, TOR=1610612761, UTAH=1610612762, WSH=1610612764)
STATS = ["minutes_numeric", "fga", "fg3a", "fta", "pts", "ast", "oreb", "dreb", "reb", "fg3m", "tov", "fgm", "ftm"]


def e1_frame(players, teams, starters):
    """Mesma construção de E do e1_retro.py (até antes da avaliação)."""
    E1P = json.load(open(ROOT / "research/e1/e1_params.json"))
    p = bdh_io.standardize(bdh_io.read_any(players), "players")
    t = bdh_io.standardize(bdh_io.read_any(teams), "teams")
    F, R = ft.build(p, t)
    key = ["game_id", "team_id", "player_id"]
    F = F.merge(pd.concat([R[key], ft.redistribution(R, None, oracle=True).add_suffix("_or")], axis=1), on=key, how="left")
    for c in ("redis_min", "rel_tsa", "rel_ast", "rel_reb"):
        F[c] = 0.0
    F = md.prep(F)
    F["game_date"] = pd.to_datetime(F.game_date).dt.normalize()
    S = pd.read_parquet(starters)
    S["game_date"] = pd.to_datetime(S.game_date).dt.normalize()
    S = S.drop_duplicates(["game_date", "team_id", "player_id"])
    F = F.merge(S[["game_date", "team_id", "player_id", "starter"]], on=["game_date", "team_id", "player_id"], how="left")
    F["st"] = F.starter.map({True: 1.0, False: 0.0})
    W = E1P["titularidade"]
    F = F.sort_values(["player_id", "game_date", "game_id"]).reset_index(drop=True)
    g = F.groupby(["player_id", "season_label"]).st
    F["st_L5"] = g.transform(lambda x: x.shift().rolling(W["janela_recente"], min_periods=W["min_periods"]).mean())
    F["st_last"] = g.shift()
    F["elig"] = ((F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna() & (F.minutes_numeric > 0)).astype(int)
    F["st_rec"] = F.st_L5.fillna(F.st_last).fillna(F.st)
    F["dst"] = F.st - F.st_rec
    F["big"] = (F.v3_min >= W["papel_grande_v3_min"]).astype(float)
    F["big_dst"], F["sm_dst"] = F.big * F.dst, (1 - F.big) * F.dst
    # minutos do E1 congelado (TIT); só onde há titularidade
    fz = json.load(open(ROOT / "research/e1/out/e1_congelado.json"))["minutos"]["TIT"]
    X = F[fz["cols"]].to_numpy(float)
    F["e1_min"] = np.clip(fz["b0"] + ((X - np.array(fz["mu"])) / np.array(fz["sd"])) @ np.array(fz["b"]), 0, 48)
    # V7.1 reconstruído (BASE: v3 + decomp com minutos do V3), ajustado como no E1: VALID ← DESENV; 2026-27 ← DESENV+VALID
    E = F[(F.elig == 1) & F.st.notna()].copy()
    sl = E.season_label.to_numpy()
    dev = np.isin(sl, E1P["periodos"]["DESENV"]); val = np.isin(sl, E1P["periodos"]["VALID"])
    for s in md.M:
        Xd = md.stat_matrix(E, s, E.v3_min, ["decomp"]).to_numpy(float)
        y = E[s].to_numpy(float)
        a = np.clip(md.pred_lin(md.fit_lin(Xd[dev], y[dev]), Xd), 0, None)
        b = np.clip(md.pred_lin(md.fit_lin(Xd[dev | val], y[dev | val]), Xd), 0, None)
        E["v71_" + s] = np.where(np.isin(sl, E1P["periodos"]["TESTE"]), b, a)
        E["v3s_" + s] = E["v3_" + s]
    keep = ["game_id", "team_id", "player_id", "v71_pts", "v71_reb", "v71_ast", "v71_fg3m"]
    F = F.merge(E[keep], on=["game_id", "team_id", "player_id"], how="left")
    return F[["game_id", "team_id", "player_id", "game_date", "season_label", "elig", "prior_games", "v3_min", "e1_min",
              "st", "st_rec", "dst", "v3_pts", "v3_reb", "v3_ast", "v71_pts", "v71_reb", "v71_ast", "v71_fg3m"]]


def season_map(sn, data, NP, NT):
    games = pd.read_csv(data / f"games_{sn}.csv", dtype={"game_id": str, "home_id": str, "away_id": str})
    box = pd.read_csv(data / f"box_{sn}.csv.gz", dtype={"game_id": str, "team_id": str, "athlete": str})
    nt = NT[NT.season_label == sn].copy()
    nt["date"] = nt.game_date.dt.strftime("%Y-%m-%d")
    ng = nt.groupby("game_id").agg(date=("date", "first"), t=("team_id", lambda s: tuple(sorted(int(x) for x in s)))).reset_index()
    games["t"] = [tuple(sorted((IDS.get(h, -1), IDS.get(w, -2)))) for h, w in zip(games.home, games.away)]
    m = ng.merge(games[["game_id", "date", "t"]].rename(columns={"game_id": "espn_id"}), on=["date", "t"], how="inner")
    gnba = dict(zip(m.espn_id, m.game_id))

    def bx(k, st):
        try:
            d = dict(zip(json.loads(k), json.loads(st)))
            return [float(d[c]) for c in ("points", "rebounds", "assists", "steals", "blocks", "fouls", "plusMinus")]
        except Exception:  # noqa: BLE001
            return None
    bv = box.assign(v=[bx(k, s_) for k, s_ in zip(box["keys"], box["stats"])]).dropna(subset=["v"])
    VC = ["v_pts", "v_reb", "v_ast", "v_stl", "v_blk", "v_pf", "v_pm"]
    bv[VC] = pd.DataFrame(bv.v.tolist(), index=bv.index)
    bv["nba_game_id"] = bv.game_id.map(gnba)
    tid_ab = {}
    for _, r in games.iterrows():
        tid_ab[(r.game_id, str(r.home_id))] = r.home; tid_ab[(r.game_id, str(r.away_id))] = r.away
    bv["nba_team"] = pd.Series([IDS.get(tid_ab.get((g_, str(t_)))) for g_, t_ in zip(bv.game_id, bv.team_id)], index=bv.index, dtype=float)
    np_ = NP[NP.game_id.isin(set(gnba.values()))].copy()
    nv = np_.assign(v_pts=np_.pts, v_reb=np_.reb, v_ast=np_.ast, v_stl=np_.stl, v_blk=np_.blk, v_pf=np_.pf,
                    v_pm=pd.to_numeric(np_.plus_minus, errors="coerce"))
    nv[VC] = nv[VC].astype(float)
    ub = bv[~bv.duplicated(["nba_game_id", "nba_team"] + VC, keep=False)]
    un = nv[~nv.duplicated(["game_id", "team_id"] + VC, keep=False)]
    pairs = ub.merge(un[["game_id", "team_id", "player_id"] + VC], left_on=["nba_game_id", "nba_team"] + VC,
                     right_on=["game_id", "team_id"] + VC, suffixes=("", "_n"))
    cnt = pairs.groupby(["athlete", "player_id"]).size().rename("n").reset_index()
    cnt["tot"] = cnt.groupby("athlete").n.transform("sum")
    best = cnt.sort_values("n", ascending=False).drop_duplicates("athlete")
    best = best[(best.n >= 2) & (best.n / best.tot >= 0.9)]
    return gnba, dict(zip(best.athlete, best.player_id)), box


def main():
    ap = argparse.ArgumentParser()
    for k in ("players", "teams", "starters", "out"):
        ap.add_argument("--" + k, required=True)
    z = ap.parse_args()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    NP = pd.read_parquet(z.players); NT = pd.read_parquet(z.teams)
    for d in (NP, NT):
        d["game_date"] = pd.to_datetime(d.game_date).dt.normalize()
        d["team_id"] = pd.to_numeric(d.team_id).astype(float)
        d["game_id"] = d.game_id.astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(10)
    E = e1_frame(z.players, z.teams, z.starters)
    E["game_id"] = E.game_id.astype(str); E["team_id"] = pd.to_numeric(E.team_id).astype(float)
    E["player_id"] = pd.to_numeric(E.player_id)
    NP["player_id"] = pd.to_numeric(NP.player_id)
    data = Q / "data"
    info = {}
    for sn in sum(P3["temporadas"].values(), []):
        gnba, amap, box = season_map(sn, data, NP, NT)
        inv = {v: k for k, v in amap.items()}
        x = NP[NP.game_id.isin(set(gnba.values()))][["game_id", "team_id", "player_id", "game_date"] + STATS].copy()
        x = x.merge(E.drop(columns=["game_date"]), on=["game_id", "team_id", "player_id"], how="left")
        e2n = {v: k for k, v in gnba.items()}
        x["espn_game_id"] = x.game_id.map(e2n)
        x["athlete"] = x.player_id.map(inv)
        x["season"] = sn
        x = x.rename(columns={"game_id": "nba_game_id", "team_id": "nba_team_id", "minutes_numeric": "min"})
        x.to_csv(out / f"nba_{sn}.csv.gz", index=False, float_format="%.5g", compression={"method": "gzip", "mtime": 0})
        pl = x[x["min"] > 0]
        info[sn] = dict(jogos=len(gnba), atletas_mapeados=len(amap), jogador_jogos=int(len(pl)),
                        com_atleta=float(pl.athlete.notna().mean()), elegiveis=int((pl.elig == 1).sum()),
                        elegiveis_com_e1=int(((pl.elig == 1) & pl.e1_min.notna()).sum()),
                        elegiveis_com_v71=int(((pl.elig == 1) & pl.v71_pts.notna()).sum()))
        print(sn, info[sn], flush=True)
    (out / "export_info.json").write_text(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
