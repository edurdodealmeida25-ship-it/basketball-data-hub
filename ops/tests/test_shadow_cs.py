"""Sombra M5 (arremesso de 3 de recepção × defesa), pré-registrada em 03/12/2026."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shadow_cs as CS  # noqa: E402
from tests.test_book_audit import raw, START  # noqa: E402


def test_rules_frozen():
    assert CS.CFG["K"] == 10 and CS.CFG["elegivel"] == {"min_jogos": 5, "min_3pa_por_jogo": 3.0}
    assert CS.SIDE["UR"] == "Over" and CS.SIDE["UL"] == "Under"
    assert CS.quadrant(5.0, 4.0, 1.1) == "UR" and CS.quadrant(5.0, 4.0, 0.9) == "UL"
    assert CS.quadrant(3.0, 4.0, 1.1) == "LR" and CS.quadrant(3.0, 4.0, 0.9) == "LL" and CS.quadrant(float("nan"), 4.0, 1.0) is None
    assert len(set(CS.NBA2ESPN.values())) == 30


def _fake_day(d):
    if d.isoformat() == "2026-10-26":
        return None                                    # jogo em andamento: não grava
    return [dict(game_id=f"G{d:%m%d}", date=str(d), home="1", away="2")]


def _fake_game(g):
    # time 2 (ESPN) é a defesa fraca: cede 8 de recepção; time 1 cede 2
    return [dict(date=g["date"], game_id=g["game_id"], team_id="1", opp_id="2", athlete="10", name="Um Jogador", fg3a=7, fg3m=3, cs3a=6, cs3m=2),
            dict(date=g["date"], game_id=g["game_id"], team_id="1", opp_id="2", athlete="11", name="Reserva", fg3a=3, fg3m=1, cs3a=2, cs3m=1),
            dict(date=g["date"], game_id=g["game_id"], team_id="2", opp_id="1", athlete="20", name="Dois Jogador", fg3a=4, fg3m=1, cs3a=2, cs3m=0)]


def test_collect_record_grade(tmp_path, monkeypatch):
    monkeypatch.setitem(CS.CFG, "inicio_temporada", "2026-10-20")
    day = "2026-10-28"
    r = CS.collect(tmp_path, day, _fake_day, _fake_game)
    files = sorted((tmp_path / "ops" / "pbp_cs").glob("*.csv"))
    assert r == dict(datas_novas=7, pendentes=1) and "2026-10-26.csv" not in {f.name for f in files}
    before = files[0].read_text()
    CS.collect(tmp_path, day, lambda d: [dict(game_id="X", date=str(d), home="1", away="2")], _fake_game)
    assert files[0].read_text() == before                # nunca reescreve
    rec = tmp_path / "prospective" / day / "20261028T230000Z"; rec.mkdir(parents=True)
    (rec / "manifest.json").write_text(json.dumps(dict(target_date=day)))
    M = ["pts", "reb", "ast", "fg3m"]
    pd.DataFrame(dict(game_id=["espn:9"] * 2, team_id=[1610612737, 1610612738], player_id=[1, 2], start_utc=[START] * 2, v3_min=[30.0, 30.0],
                      valid_projection=[True, True], **{f"dec_mean_{m}": [3.0, 1.2] for m in M}, **{f"dec_med_{m}": [3.0, 1.0] for m in M})).to_csv(rec / "shadow_projections.csv", index=False)
    pd.DataFrame(dict(game_id=["espn:9"], home_team_id=[1610612737], away_team_id=[1610612738], start_utc=[START])).to_csv(rec / "fixtures.csv", index=False)
    out = tmp_path / "reports" / day; out.mkdir(parents=True)
    rf = out / f"BDH_{day}_T60_ODDS_RAW_1.json"
    raw(rf, "2026-12-03T23:00:00Z", [("U1", "Um Jogador", "threePointersMade", 2.5, "-110", "-110"),
                                    ("D2", "Dois Jogador", "threePointersMade", 1.5, "+100", "-120")])
    f, n = CS.record(tmp_path, rec, out, "T60", [rf], {1: "Um Jogador", 2: "Dois Jogador"}, now=pd.Timestamp("2026-12-03T23:01:00Z"))
    R = pd.read_csv(f).set_index("player_id")
    assert n == 2 and set(R.param_hash) == {CS.params_hash()}
    # Um Jogador: 6 C&S/jogo ≥ média dos elegíveis (5), contra o time 2 que cede 6 (liga 4) → UR, Over
    assert R.loc[1, "quadrante"] == "UR" and R.loc[1, "side"] == "Over" and R.loc[1, "fac_cs"] > 1
    assert R.loc[2, "quadrante"] == "LL"
    act = pd.DataFrame(dict(player_id=[1, 2], minutes_numeric=[30, 25], fg3m=[3, 1]))
    html = CS.audit_block(tmp_path, day, act)
    G = pd.read_csv(tmp_path / "ops" / "sombra_cs_avaliacao.csv").set_index("player_id")
    assert bool(G.loc[1, "acerto_linha_casa"]) and not bool(G.loc[2, "acerto_linha_casa"])
    assert "Volume + defesa fraca (Over)" in html
    CS.audit_block(tmp_path, day, act)
    assert len(pd.read_csv(tmp_path / "ops" / "sombra_cs_avaliacao.csv")) == 2      # uma vez por rodada
