import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import external_audit as X  # noqa: E402


def _p(rows):
    return pd.DataFrame(rows, columns=["season", "game_date", "player_id", "team_id", "mins", "pts", "reb", "ast", "fg3m"])


def test_external_rules_and_team_groups():
    before = _p([[2027, pd.Timestamp("2026-11-20"), 1, 10, 30, 20, 10, 2, 1], [2027, pd.Timestamp("2026-11-22"), 1, 10, 30, 22, 12, 2, 1],
                 [2027, pd.Timestamp("2026-11-22"), 2, 10, 25, 10, 4, 5, 2], [2027, pd.Timestamp("2026-11-22"), 3, 10, 8, 2, 1, 0, 0],
                 [2027, pd.Timestamp("2026-11-22"), 4, 99, 30, 30, 5, 5, 3]])
    day = _p([[2027, pd.Timestamp("2026-11-30"), 1, 10, 30, 25, 9, 2, 1], [2027, pd.Timestamp("2026-11-30"), 2, 10, 25, 8, 6, 5, 2]])
    X.AB2ID["AAA"] = 10
    picks = pd.DataFrame([dict(game="G", player="Um Jogador", team="AAA", stance="watch", metric=None, note=None),
                          dict(game="G", player="*", team="AAA", stance="avoid", metric="reb", note="rebotes do AAA"),
                          dict(game="G", player="Ninguém", team="AAA", stance="avoid", metric=None, note=None)])
    r = X.audit_external(picks, day, before, {1: "Um Jogador", 2: "Dois", 3: "Três", 4: "Quatro"})
    one = r[(r.player == "Um Jogador") & (r.stance == "watch")].iloc[0]
    assert one.result == "acerto" and one.season_avg == 21.0            # 25 ≥ média 21
    grp = r[r.group == "rebotes do AAA"]
    assert set(grp.player) == {"Um Jogador", "Dois"}                      # só ≥ 20 min/jogo e do elenco atual (4 é de outro time; 3 joga 8 min)
    assert dict(zip(grp.player, grp.result)) == {"Um Jogador": "acerto", "Dois": "erro"}   # 9 < 11 acerto; 6 ≥ 4 erro
    assert (r.result == "nome não encontrado").sum() == 1
    assert X.rate(r) == (2, 3)


def test_external_over_under_with_line():
    before = _p([[2027, pd.Timestamp("2026-11-22"), 1, 10, 30, 20, 10, 2, 1], [2027, pd.Timestamp("2026-11-22"), 2, 10, 30, 10, 5, 2, 3]])
    day = _p([[2027, pd.Timestamp("2026-11-30"), 1, 10, 30, 14, 9, 2, 1], [2027, pd.Timestamp("2026-11-30"), 2, 10, 30, 12, 6, 5, 2]])
    picks = pd.DataFrame([dict(game="G", player="Um", team="AAA", stance="over", metric="pts", note=None, line=13.5),
                          dict(game="G", player="Dois", team="AAA", stance="under", metric="pts", note=None, line=11.5),
                          dict(game="G", player="Dois", team="AAA", stance="over", metric="pts", note=None, line=None)])
    r = X.audit_external(picks, day, before, {1: "Um", 2: "Dois"})
    assert list(r.result) == ["acerto", "erro", "acerto"]   # 14 > 13.5; 12 não < 11.5; sem linha: 12 ≥ média 10
    assert r.line.iloc[0] == 13.5
