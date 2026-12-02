import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import matchup_decision as DV  # noqa: E402


def _raw():
    ev = dict(status=dict(startsAt="2026-12-01T00:00:00.000Z"),
              teams=dict(home=dict(names=dict(short="DET")), away=dict(names=dict(short="DEN"))),
              players={"CADE_1": dict(name="Jalen Duren")},
              odds={"points-away-game-ml-away": dict(bookOdds="+152"), "points-home-game-ml-home": dict(bookOdds="-185"),
                    "points-home-game-sp-home": dict(bookSpread="-4.5"), "points-all-game-ou-over": dict(bookOverUnder="218.5"),
                    "rebounds-CADE_1-game-ou-over": dict(bookOverUnder="9.5", bookOdds="-110",
                                                         byBookmaker=dict(fanduel=dict(available=True, overUnder="9.5", odds="+105"),
                                                                          draftkings=dict(available=True, overUnder="10.5", odds="-120")))})
    return dict(fetched_at_utc="2026-11-30T23:25:00+00:00", data=[ev])


def test_fill_odds_game_and_player_markers_and_fallback():
    page = (DV.odds_marker("1", "DEN", "DET", "2026-12-01T00:00:00Z")
            + DV.book_marker("1", dict(name="Jalen Duren"), "reb", "Over", 9.5, "2026-12-01T00:00:00Z")
            + DV.book_marker("1", dict(name="Ninguém"), "reb", "Over", 9.5, "2026-12-01T00:00:00Z")
            + DV.odds_marker("2", "BOS", "DAL", "2026-12-01T01:00:00Z"))
    out = DV.fill_odds(page, _raw())
    assert "DEN 2,52" in out and "DET 1,54" in out and "DET -4,5" in out and "218,5" in out
    assert "casa: <b>2,05</b> (FanDuel, mesma linha" in out          # melhor casa na MESMA linha
    assert "sem cotação coletada" in out                               # jogador sem mercado mantém o texto padrão
    assert out.count("ainda não coletadas") == 1                        # jogo sem evento mantém o texto padrão
    assert DV.fill_odds(out, _raw()) == out                             # idempotente (marcadores preservados)


def test_fill_never_touches_old_pages(tmp_path, monkeypatch):
    (tmp_path / "BDH_2026-11-30_T60_CONFRONTO_20261130T010000Z.html").write_text(DV.odds_marker("1", "DEN", "DET", "2026-12-01T00:00:00Z"))
    (tmp_path / "BDH_2026-11-30_T60_ODDS_RAW_20261130T232452Z.json").write_text(json.dumps(_raw()))
    monkeypatch.setattr(sys, "argv", ["x", "--fill-odds", "--out", str(tmp_path)])
    DV.main()
    assert "ainda não coletadas" in (tmp_path / "BDH_2026-11-30_T60_CONFRONTO_20261130T010000Z.html").read_text()


def test_play_positions_fix_bigs_from_profile():
    import numpy as np
    import pandas as pd
    import matchup as M
    rows = []
    prof = {1: (0.0, 13.0, 30, 10), 2: (8.0, 9.0, 32, 10), 3: (6.0, 8.0, 30, 20), 4: (0.5, 6.0, 30, 10)}   # 3PA, REB por 36, min, time
    for pid, (a3, rb, mn, t) in prof.items():
        for g in range(8):
            rows.append(dict(season_label="S", game_id=f"{t}{g}", player_id=pid, team_id=t, mins=mn, fg3a=a3 * mn / 36, reb=rb * mn / 36))
    q = pd.DataFrame(rows)
    espn = pd.Series({1: "F", 2: "C", 3: "C", 4: "G"}, dtype=object)
    pos, ch = M.play_positions(q, "S", espn)
    assert pos[1] == "C" and pos[2] == "F"       # Diabaté-like → pivô; Reid-like ao lado dele → ala-pivô
    assert pos[3] == "C"                          # grande que arremessa, mas sem pivô interior no time: mantém a ESPN
    assert pos[4] == "G" and {c[0] for c in ch} == {1, 2}
    pos2, ch2 = M.play_positions(q, "S", espn, out_today={1})
    assert pos2[2] == "C" and 2 not in {c[0] for c in ch2}   # pivô interior fora hoje: o ala-pivô aberto volta a ser C


def test_low_minutes_reason_from_box_score():
    from types import SimpleNamespace as N
    mk = lambda mins, pf, gid="1": N(mins=mins, pf=pf, game_id=gid, team_id=10)
    assert DV.low_minutes_reason(mk(30, 5), 32, {}) is None                       # minutos normais: sem marca
    assert DV.low_minutes_reason(mk(18, 6), 32, {})[0] == "6F"
    assert DV.low_minutes_reason(mk(18, 5), 32, {})[0] == "5F"
    assert DV.low_minutes_reason(mk(18, 2), 32, {("1", 10): -24.0})[0] == "PE"    # placar elástico
    assert DV.low_minutes_reason(mk(18, 2), 32, {("1", 10): -5.0})[0] == "?"      # sem explicação no box score


def test_search_data_lists_every_projected_player_with_frozen_lines():
    import numpy as np
    import pandas as pd
    fx = pd.DataFrame([dict(game_id="g1", away_team_id=1610612764, home_team_id=1610612766, start_utc=pd.Timestamp("2026-12-01T00:00Z"))])
    row = dict(game_id="g1", team_id=1610612766, player_id=7, opp_team_id=1610612764, v3_min=30.0, status=np.nan)
    for m in ("pts", "reb", "ast", "fg3m"):
        row.update({f"v3_{m}": 5.0, f"dec_med_{m}": 5.0, f"p10_{m}": 1.0, f"p90_{m}": 9.0})
    proj = pd.DataFrame([row, dict(row, player_id=8)])
    lines = [x + 0.5 for x in range(0, 61)]
    dist = {("g1", 7, "reb"): dict(method="binomial_negativa", lines=lines, p_over=[max(0.0, 1 - x / 12) for x in lines])}
    d = DV.search_data(proj, dist, lambda pid: f"P{pid}", {1610612764: "WAS", 1610612766: "CHA"}, fx)
    assert [x["n"] for x in d] == ["P7", "P8"]                                # todos, inclusive quem não tem distribuição
    assert [r[0] for r in d[0]["m"]["reb"]["lad"]] == [2.5, 3.5, 4.5, 5.5, 6.5, 7.5]   # mediana ± 2,5
    assert d[1]["m"]["reb"]["lad"] == [] and d[0]["g"] == "WAS @ CHA"
    assert "</script>" not in DV.search_tab([dict(n="</script>", t="X", o="Y", g="g", h="h", st="", mn=1, m={})]).split("<script>")[1][:-len("</script></section>")]
