"""Sombra do E1 (minutos pela escalação confirmada), pré-registrada em 05/12/2026."""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import e1_sombra as E1  # noqa: E402

DAY = "2026-12-05"
TID, OPP = 1610612738, 1610612765


def _base(rows):
    B = pd.DataFrame(rows)
    for s in E1.M:
        B["v3_" + s] = B.get("v3_" + s, 10.0)
        B["rate_" + s] = B.get("rate_" + s, 0.4)
    return B


def test_frozen_config_complete():
    assert set(E1.CFG["modelos"]["producao"]) == {f"{n}_{s}" for n in ("BASE", "TIT") for s in E1.M}
    m = E1.CFG["modelos"]["minutos"]["TIT"]
    assert m["cols"] == ["v3_min", "big_dst", "sm_dst", "dst"] and len(m["b"]) == 4


def test_promotion_raises_minutes_and_points():
    B = _base([dict(v3_min=20.0, st=1.0, st_rec=0.0), dict(v3_min=20.0, st=0.0, st_rec=0.0),
               dict(v3_min=20.0, st=0.0, st_rec=1.0)])
    X = E1.shadow(B)
    assert X.e1_min[0] > X.e1_min[1] > X.e1_min[2]
    assert X.e1_pts[0] > X.e1_pts[2]
    assert list(X.mudou) == [True, False, True]
    assert (X.base_pts.nunique() == 1)            # mesma produção com os minutos do V3


def test_missing_rate_falls_back_to_v3():
    B = _base([dict(v3_min=20.0, st=0.0, st_rec=0.0)])
    B["rate_pts"] = float("nan")
    d = E1.decomp(B, "pts", B.v3_min)
    assert d.iloc[0] == B.v3_pts.iloc[0]


def _box(rows):
    b = pd.DataFrame(rows)
    b["game_date"] = pd.to_datetime(b.game_date)
    b["season_label"] = "2026-27"
    for c in E1.VEC + E1.M:
        if c not in b:
            b[c] = 0
    return b


def test_starter_mapping_and_recent_share():
    days = [f"2026-11-{d:02d}" for d in range(20, 26)]
    box, cache = [], []
    for i, d in enumerate(days):
        box.append(dict(game_date=d, team_id=TID, player_id=1, minutes_numeric=30, fga=10 + i, fgm=5, fta=2, ftm=2, reb=4))
        box.append(dict(game_date=d, team_id=TID, player_id=2, minutes_numeric=20, fga=3, fgm=1, fta=0, ftm=0, reb=i))
        cache.append(dict(date=d, game_id=f"g{i}", team_id=TID, athlete="a1", name="A", starter=i >= 3, fga=10 + i, fgm=5, fta=2, ftm=2, reb=4))
        cache.append(dict(date=d, game_id=f"g{i}", team_id=TID, athlete="a2", name="B", starter=False, fga=3, fgm=1, fta=0, ftm=0, reb=i))
    b = _box(box)
    S, cov = E1.starters_by_pid(pd.DataFrame(cache), b)
    assert cov == 1.0 and len(S) == 12
    rec = E1.recent_start(b, S, DAY)
    assert abs(rec[1] - 3 / 5) < 1e-9 and rec[2] == 0.0


def test_game_rows_parses_espn_box():
    summ = {"boxscore": {"players": [{"team": {"abbreviation": "BOS"}, "statistics": [{
        "keys": ["minutes", "fieldGoalsMade-fieldGoalsAttempted", "freeThrowsMade-freeThrowsAttempted", "rebounds"],
        "athletes": [{"athlete": {"id": "9", "displayName": "X"}, "starter": True, "stats": ["30", "5-11", "2-3", "7"]},
                     {"athlete": {"id": "8"}, "didNotPlay": True, "stats": []}]}]}]}}
    rows = E1.game_rows(dict(game_id="g", date=DAY), get=lambda url: summ)
    assert rows == [dict(date=DAY, game_id="g", team_id=TID, athlete="9", name="X", starter=True, fga=11, fgm=5, fta=3, ftm=2, reb=7)]


def _esc(status, starters, inactive=()):
    ps = [dict(personId=p, teamId=TID, playerName=f"P{p}", lineupStatus=status, position="G", rosterStatus="Active", timestamp="t")
          for p in starters]
    ps += [dict(personId=p, teamId=TID, playerName=f"P{p}", lineupStatus=status, position="", rosterStatus="Inactive") for p in inactive]
    return dict(ok=True, dados=dict(games=[dict(gameId="0022600001", gameStatus=1, homeTeam=dict(teamId=TID, players=ps),
                                                  awayTeam=dict(teamId=OPP, players=[]))]))


def test_record_and_audit_once(tmp_path):
    rec = tmp_path / "records"
    dd = rec / "reports" / DAY
    dd.mkdir(parents=True)
    _base([dict(game_id="espn:1", team_id=TID, player_id=p, v3_min=v) for p, v in ((1, 30.0), (2, 18.0), (3, 25.0))]).to_csv(
        dd / f"BDH_{DAY}_E1BASE.csv", index=False)
    (dd / f"BDH_{DAY}_T60_ESCALACAO_20261205T230000Z.json").write_text(json.dumps(_esc("Expected", [1, 3])))
    (dd / f"BDH_{DAY}_T30_ESCALACAO_20261205T233000Z.json").write_text(json.dumps(_esc("Confirmed", [1, 2], inactive=[3])))
    hist = [dict(game_date=f"2026-11-{d}", team_id=TID, player_id=p, minutes_numeric=m) for d in (20, 21, 22) for p, m in ((1, 30), (2, 18))]
    players = tmp_path / "players.parquet"
    _box(hist).to_parquet(players)
    rd = tmp_path / "d"
    rd.mkdir()
    pd.DataFrame(dict(game_id=["espn:1"] * 2, player_id=[1, 2], start_utc=["2026-12-06T00:30:00Z"] * 2,
                      **{f"dec_mean_{s}": [10.0, 5.0] for s in E1.M})).to_csv(rd / "shadow_projections.csv", index=False)
    now = datetime(2026, 12, 5, 23, 31, tzinfo=timezone.utc)
    out = E1.record(dd, "T30", rec, players, rec_dir=rd, now=now)
    X = pd.read_csv(out)
    assert sorted(X.player_id) == [1, 2]                 # inativo fica fora
    assert X.pregame.all() and set(X.lineup_status) == {"Confirmed"}
    assert X.set_index("player_id").st.to_dict() == {1: 1.0, 2: 1.0}
    act = pd.DataFrame(dict(player_id=[1, 2], minutes_numeric=[33.0, 22.0], pts=[20, 8], reb=[5, 3], ast=[4, 1], fg3m=[2, 1]))
    html1 = E1.audit_block(rec, DAY, act)
    assert "Sombra E1" in html1
    led = pd.read_csv(rec / "ops" / "e1_sombra_avaliacao.csv")
    assert len(led) == 2 and led.div_titulares.iloc[0] == 2 and led.div_divergentes.iloc[0] == 1
    E1.audit_block(rec, DAY, act)
    assert len(pd.read_csv(rec / "ops" / "e1_sombra_avaliacao.csv")) == 2   # uma vez por rodada


def test_audit_without_records_is_quiet(tmp_path):
    (tmp_path / "reports" / DAY).mkdir(parents=True)
    h = E1.audit_block(tmp_path, DAY, pd.DataFrame(dict(player_id=[1], minutes_numeric=[10.0], pts=[1], reb=[1], ast=[1], fg3m=[0])))
    assert "Ainda sem rodada" in h
