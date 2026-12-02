"""Pesquisa BDH — exporta a base normalizada (mesma fonte da operação) para a branch de pesquisa."""
import pandas as pd
from pathlib import Path
out = Path("research/data"); out.mkdir(parents=True, exist_ok=True)
p = pd.read_parquet("data/processed/players_regular.parquet")
t = pd.read_parquet("data/processed/teams_regular.parquet")
print(list(p.columns)); print(list(t.columns))
p.to_parquet(out/"players.parquet", index=False, compression="zstd")
t.to_parquet(out/"teams.parquet", index=False, compression="zstd")
d = sorted(p[p.season_label.isin(["2025-26","2026-27"])].game_date.dt.strftime("%Y-%m-%d").unique())
(out/"game_days.txt").write_text(",".join(d))
print(len(p), len(t), len(d))
