import io
import json
import hashlib
from datetime import datetime, timezone
import pandas as pd
import requests

def main():
    results = []
    for season in (2024, 2025, 2026, 2027):
        for kind in ("player_game_logs", "team_game_logs"):
            url = f"https://basketball-data.billmill.org/nba/stats/{kind}/season={season}/data.parquet"
            response = requests.get(url, timeout=(15, 90))
            response.raise_for_status()
            df = pd.read_parquet(io.BytesIO(response.content))
            required = {"game_id", "game_date", "team_id", "pts", "reb", "ast"}
            if kind.startswith("player"):
                required.add("player_id")
            if df.empty or not required.issubset(df.columns):
                raise ValueError(f"Invalid dataset: {season} {kind}")
            regular = df[df.game_id.astype(str).str.zfill(10).str.startswith("002")]
            if regular.empty:
                raise ValueError("No regular season games")
            keys = ["game_id", "team_id"] + (["player_id"] if kind.startswith("player") else [])
            if regular.duplicated(keys).any():
                raise ValueError("Duplicate game records")
            results.append(dict(season=season, kind=kind, rows=len(regular), games=int(regular.game_id.nunique()), last_date=str(regular.game_date.max()), sha256=hashlib.sha256(response.content).hexdigest()))
    with open("cloud_check.json", "w") as f:
        json.dump(dict(generated_at=datetime.now(timezone.utc).isoformat(), results=results), f, indent=2)
    print(json.dumps(results, indent=2))

if __name__ == "__main__":
    main()
