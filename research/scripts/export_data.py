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
print([c for c in p.columns if 'name' in c or 'abbr' in c])
# elencos atuais da ESPN (posição G/F/C) — mesma fonte da operação; só posições ATUAIS (não há histórico gratuito)
import sys, json
sys.path.insert(0, "research/scripts")
try:
    import requests
    rows = []
    from _espn_ids import ESPN_IDS
    for ab in ESPN_IDS:
        r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{ab.lower()}/roster", timeout=30)
        for a in r.json().get("athletes", []):
            rows.append(dict(team=ab, name=a.get("displayName"), pos=(a.get("position") or {}).get("abbreviation")))
    pd.DataFrame(rows).to_csv(out/"espn_rosters_current.csv", index=False)
    print("espn", len(rows))
except Exception as e:
    print("espn falhou", e)
