"""DEV: extrai uma cópia enxuta da base + posições listadas (fontes gratuitas) para desenvolver o módulo de matchup
fora do Actions. Não é usado pela operação."""
import json, sys
from pathlib import Path
import pandas as pd, requests

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
for name in ("players", "teams"):
    d = pd.read_parquet(f"data/processed/{name}_regular.parquet")
    print(name, d.shape, list(d.columns))
    d = d[d.season_label.isin(["2025-26", "2026-27"])]
    d.to_parquet(out / f"{name}.parquet", index=False, compression="zstd")
H = {"User-Agent": "Mozilla/5.0", "Referer": "https://www.nba.com/", "Origin": "https://www.nba.com", "Accept": "application/json"}
log = {}
try:
    r = requests.get("https://stats.nba.com/stats/playerindex", params=dict(LeagueID="00", Season="2026-27", Historical=0), headers=H, timeout=40)
    r.raise_for_status(); rs = r.json()["resultSets"][0]
    pd.DataFrame(rs["rowSet"], columns=rs["headers"]).to_csv(out / "nba_playerindex.csv", index=False); log["playerindex"] = "ok"
except Exception as e:
    log["playerindex"] = repr(e)
rows = []
for ab in "atl bos bkn cha chi cle dal den det gs hou ind lac lal mem mia mil min no ny okc orl phi phx por sac sa tor utah wsh".split():
    try:
        r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{ab}/roster", timeout=30); r.raise_for_status()
        for a in r.json().get("athletes", []):
            rows.append(dict(team=ab.upper(), espn_id=a.get("id"), name=a.get("displayName"), pos=(a.get("position") or {}).get("abbreviation")))
    except Exception as e:
        log["espn_" + ab] = repr(e)
pd.DataFrame(rows).to_csv(out / "espn_rosters.csv", index=False)
log["espn_rows"] = len(rows)
(out / "log.json").write_text(json.dumps(log, indent=1)); print(log)
