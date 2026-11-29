"""BDH — converte boletins oficiais coletados em arquivo de status pré-jogo.

Para cada jogo, usa só o boletim mais recente publicado ANTES do início da partida; boletim
publicado depois do início é descartado para aquele jogo. Sem ID casado por nome exato → fora do
arquivo (listado à parte, nunca adivinhado). Não altera projeções já registradas.
"""
import argparse
import glob
import json
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reports", required=True, help="pasta com injury_report_*.csv")
    ap.add_argument("--date", required=True, help="data dos jogos no horário de Nova York (AAAA-MM-DD)")
    ap.add_argument("--out", required=True)
    z = ap.parse_args()
    files = sorted(glob.glob(f"{z.reports}/**/injury_report_*.csv", recursive=True))
    if not files:
        raise SystemExit("Nenhum boletim encontrado")
    d = pd.concat([pd.read_csv(f, dtype={"player_id": "Int64", "team_id": "Int64"}) for f in files], ignore_index=True)
    d["report_utc"] = pd.to_datetime(d.report_time_et).dt.tz_localize(ET).dt.tz_convert("UTC")
    gd = pd.to_datetime(d.game_date, format="%m/%d/%Y")
    d = d[gd == pd.Timestamp(z.date)].copy()
    d["tip_utc"] = (pd.to_datetime(d.game_date + " " + d.game_time_et, format="%m/%d/%Y %H:%M") + pd.Timedelta(hours=12)).dt.tz_localize(ET).dt.tz_convert("UTC")
    # o boletim informa a hora em formato de 12 h sem AM/PM; jogos da NBA são à tarde/noite (ET)
    pre = d[d.report_utc < d.tip_utc]
    late = d[d.report_utc >= d.tip_utc]
    last = pre.groupby("matchup").report_utc.transform("max")
    cur = pre[pre.report_utc == last]
    ok = cur[cur.player_id.notna() & (cur.status != "NOT_YET_SUBMITTED")]
    out = pd.DataFrame(dict(player_id=ok.player_id.astype("int64"), team_id=ok.team_id.astype("int64"), status=ok.status.str.lower(),
                            observed_at=ok.report_utc.dt.strftime("%Y-%m-%dT%H:%M:%S+00:00"), source=ok.source, matchup=ok.matchup, player=ok.player))
    out = out.drop_duplicates(["player_id", "team_id"])
    out.to_csv(z.out, index=False)
    summ = dict(date=z.date, reports=len(files), games_with_pregame_report=int(cur.matchup.nunique()),
                games_only_post_tipoff=sorted(set(late.matchup) - set(pre.matchup)), rows=int(len(out)), by_status=out.status.value_counts().to_dict(),
                teams_not_submitted=sorted(cur[cur.status == "NOT_YET_SUBMITTED"].team.unique().tolist()),
                without_id=cur[cur.player_id.isna() & cur.player.notna()][["player", "team", "status"]].to_dict("records"))
    print(json.dumps(summ, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
