"""E1 — titularidade por jogador-jogo (ESPN) casada com o player_id da NBA.

Só leitura dos dados. Casamento: dentro de (data, time), vetor de estatísticas do box da ESPN
(play-by-play: fga, fgm, fta, ftm, reb) contra o box da NBA, usando só linhas com vetor único
no time-jogo. Cada atleta da ESPN recebe o player_id mais frequente entre os casamentos.
fg3a fica de fora: a detecção de bola de três no texto de 2023-24 é incompleta.
Critério pré-registrado: cobertura >= 99% dos jogador-jogos com minutos > 0.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from challengers import bdh_io  # noqa: E402

IDS = dict(ATL=1610612737, BOS=1610612738, BKN=1610612751, CHA=1610612766, CHI=1610612741, CLE=1610612739,
           DAL=1610612742, DEN=1610612743, DET=1610612765, GS=1610612744, HOU=1610612745, IND=1610612754,
           LAC=1610612746, LAL=1610612747, MEM=1610612763, MIA=1610612748, MIL=1610612749, MIN=1610612750,
           NO=1610612740, NY=1610612752, OKC=1610612760, ORL=1610612753, PHI=1610612755, PHX=1610612756,
           POR=1610612757, SAC=1610612758, SA=1610612759, TOR=1610612761, UTAH=1610612762, WSH=1610612764)
VEC = ["fga", "fgm", "fta", "ftm", "reb"]


def season(pbp, s):
    rd = lambda k: pd.read_csv(Path(pbp) / f"{s}_{k}.csv.gz", dtype={"game_id": str, "team_id": str, "athlete": str})
    g, sh, rb, pl = rd("games"), rd("shots"), rd("rebounds"), rd("players")
    g = g[g.home.isin(IDS) & g.away.isin(IDS)].copy()          # descarta All-Star etc.
    sh = sh.dropna(subset=["athlete"])
    sh["ft"] = sh.type.str.contains("Free Throw", na=False)
    sh["mk"] = pd.to_numeric(sh.made, errors="coerce").fillna(0).astype(int)
    a = sh.assign(fga=~sh.ft, fgm=(~sh.ft) & (sh.mk == 1), fta=sh.ft, ftm=sh.ft & (sh.mk == 1)) \
          .groupby(["game_id", "athlete"])[["fga", "fgm", "fta", "ftm"]].sum().reset_index()
    r = rb[~rb.type.str.contains("Team", na=False)].dropna(subset=["athlete"]) \
          .groupby(["game_id", "athlete"]).size().rename("reb").reset_index()
    a = a.merge(r, how="outer", on=["game_id", "athlete"])
    a = pl.merge(a, how="left", on=["game_id", "athlete"])
    a[VEC] = a[VEC].fillna(0).astype(int)
    g["date"] = pd.to_datetime(g.date).dt.normalize()
    a = a.merge(g[["game_id", "date", "home", "away", "home_id"]], on="game_id")
    a["tid"] = np.where(a.team_id.astype(str) == a.home_id.astype(str), a.home.map(IDS), a.away.map(IDS)).astype("int64")
    a = a[a.dnp.astype(str) != "True"].copy()
    a["starter"] = a.starter.astype(str) == "True"
    a["season_label"] = s
    return a, len(g)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--players", required=True); ap.add_argument("--pbp", required=True)
    ap.add_argument("--seasons", default="2023-24,2024-25,2025-26,2026-27"); ap.add_argument("--out", required=True)
    z = ap.parse_args()
    p = bdh_io.standardize(bdh_io.read_any(z.players), "players")
    p["date"] = pd.to_datetime(p.game_date).dt.normalize()
    B = p[p.minutes_numeric > 0][["date", "team_id", "player_id", "season_label"] + VEC].copy()
    B = B.rename(columns={"team_id": "tid"})
    for c in VEC:
        B[c] = B[c].astype(int)
    rep, outs = {}, []
    for s in z.seasons.split(","):
        A, ng = season(z.pbp, s)
        Bs = B[B.season_label == s]
        key = ["date", "tid"] + VEC
        ua = A.groupby(key).athlete.transform("size") == 1
        ub = Bs.groupby(key).player_id.transform("size") == 1
        M = A[ua].merge(Bs[ub], on=key)
        mp = M.groupby("athlete").player_id.agg(lambda x: x.value_counts().index[0])
        A["player_id"] = A.athlete.map(mp)
        S = A.dropna(subset=["player_id"]).astype({"player_id": "int64"})
        S = S.drop_duplicates(["date", "tid", "player_id"])
        cov = Bs.merge(S[["date", "tid", "player_id", "starter"]], on=["date", "tid", "player_id"], how="left")
        st5 = cov.groupby(["date", "tid"]).starter.sum()
        win = cov.date <= A.date.max()   # informativo: só os dias que o play-by-play cobre
        rep[s] = dict(jogos_espn=int(ng), atletas_mapeados=int(len(mp)), linhas_box=int(len(Bs)),
                      cobertura=float(cov.starter.notna().mean()),
                      time_jogos_com_5_titulares=float((st5 == 5).mean()),
                      ultimo_dia_pbp=str(A.date.max().date()), linhas_box_apos_pbp=int((~win).sum()),
                      cobertura_na_janela_pbp=float(cov[win].starter.notna().mean()),
                      concordancia_vetor=float((M.athlete.map(mp) == M.player_id).mean()))
        outs.append(S[["date", "tid", "player_id", "starter", "game_id"]]
                    .rename(columns={"date": "game_date", "tid": "team_id", "game_id": "espn_id"}))
        print(s, json.dumps(rep[s]))
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    pd.concat(outs).to_parquet(out / "starters.parquet")
    json.dump(rep, open(out / "starters_cobertura.json", "w"), indent=1)


if __name__ == "__main__":
    main()
