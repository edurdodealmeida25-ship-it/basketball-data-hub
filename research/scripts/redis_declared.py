"""Redistribuição pelo método do motor (challengers/features.redistribution) com status DECLARADO no boletim histórico (~17h ET):
OUT no boletim → P(jogar)=0; demais mantêm a presença recente. Disponível só onde há boletim arquivado (2025-26 e 2026-27)."""
import sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, "/tmp/claude-0/engine"); sys.path.insert(0, "research/analysis")
from challengers import bdh_io, features as ft
import injury_ids as I
DATA, OUT = Path("research/data"), Path("research/out")
p = bdh_io.standardize(pd.read_parquet(DATA / "players.parquet"), "players")
t = bdh_io.standardize(pd.read_parquet(DATA / "teams.parquet"), "teams")
F0, R = ft.build(p, t)
R = R.merge(t[["game_id", "team_id", "game_date", "season_label"]], on=["game_id", "team_id"], how="left")
inj, _ = I.load()
outs = set(zip(inj[inj.status == "out"].date.dt.normalize(), inj[inj.status == "out"].team_id, inj[inj.status == "out"].player_id))
dq = set(zip(inj[inj.status.isin(["questionable", "doubtful"])].date.dt.normalize(), inj[inj.status.isin(["questionable", "doubtful"])].team_id,
             inj[inj.status.isin(["questionable", "doubtful"])].player_id))
gd = pd.to_datetime(R.game_date).dt.normalize()
ov = pd.Series([0.0 if (d, tm, pl) in outs else np.nan for d, tm, pl in zip(gd, R.team_id, R.player_id)], index=R.index)
red = ft.redistribution(R, None, p_override=ov).add_suffix("_decl")
ora = ft.redistribution(R, None, oracle=True).add_suffix("_or")
X = pd.concat([R[["game_id", "team_id", "player_id", "season_label", "played"]], red, ora], axis=1)
X["n_out_decl"] = ov.fillna(1).eq(0).groupby([R.game_id, R.team_id]).transform("sum")
X["covered"] = X.season_label.isin(["2025-26", "2026-27"])
X.to_parquet(OUT / "redis_declared.parquet", index=False)
c = X[X.covered & X.played]
print(len(X), c[["redis_min_decl", "redis_min_or"]].corr().iloc[0, 1], (c.redis_min_decl != 0).mean())
