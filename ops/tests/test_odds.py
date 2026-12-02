"""Testes da comparação pós-modelo com a SportsGameOdds (sem rede: resposta sintética no formato da API v2)."""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import odds_compare as O  # noqa: E402

START = "2026-12-01T00:30:00+00:00"


def sel_rows():
    base = dict(game_id="0022600300", game="BOS@NYK", tip="21h30", start_utc=START, player_id=1628369, player="Jayson Tatum", team="BOS")
    return pd.DataFrame([
        dict(base, metric="pts", side="Over", line=24.5, chance=0.70, odd_min=1.43),
        dict(base, metric="pts", side="Over", line=26.5, chance=0.60, odd_min=1.67),
        dict(base, metric="pts", side="Over", line=28.5, chance=0.55, odd_min=1.82),
        dict(base, player_id=1, player="Luka Dončić Jr.", metric="reb", side="Under", line=8.5, chance=0.62, odd_min=1.62),
        dict(base, player_id=2, player="Ninguém Aqui", metric="ast", side="Over", line=5.5, chance=0.6, odd_min=1.67),
    ])


def events():
    return [dict(eventID="EV1", status=dict(startsAt="2026-12-01T00:30:00.000Z"),
                 players={"JAYSON_TATUM_1_NBA": dict(name="Jayson Tatum"), "LUKA_DONCIC_1_NBA": dict(firstName="Luka", lastName="Doncic")},
                 odds={"points-JAYSON_TATUM_1_NBA-game-ou-over": dict(bookOdds="-115", bookOverUnder="26.5", fairOdds="-105", byBookmaker={
                     "fanduel": dict(odds="+105", overUnder="26.5", available=True),      # 2.05 ≥ 1.67 na mesma linha → vale
                     "draftkings": dict(odds="-130", overUnder="25.5", available=True),   # linha mais fácil → usa 26.5 (1.67); 1.77 → vale
                     "betmgm": dict(odds="-200", overUnder="24.5", available=True),       # 1.50 ≥ 1.43 → vale
                     "caesars": dict(odds="+150", overUnder="29.5", available=True),      # mais difícil que todas → fora da faixa
                     "bovada": dict(odds="-250", overUnder="26.5", available=True),       # 1.40 < 1.67 → não vale
                     "unibet": dict(odds="+300", overUnder="26.5", available=False)}),    # indisponível → ignorada
                       "rebounds-LUKA_DONCIC_1_NBA-game-ou-under": dict(byBookmaker={
                     "fanduel": dict(odds="-110", overUnder="9.5", available=True)})})]    # under 9.5 mais fácil que 8.5 → 1.91 ≥ 1.62 vale


def test_american_to_decimal():
    assert O.american_to_decimal("-110") == 1.909
    assert O.american_to_decimal("+150") == 2.5
    assert O.american_to_decimal("x") is None


def test_compare_statuses():
    c = O.compare(sel_rows(), events(), "2026-11-30T23:00:00+00:00")
    t = c[c.player == "Jayson Tatum"].set_index("bookmaker")
    assert t.loc["fanduel", "status"] == "vale" and t.loc["fanduel", "odd_min"] == 1.67
    assert t.loc["draftkings", "status"] == "vale" and t.loc["draftkings", "our_line"] == 26.5
    assert t.loc["betmgm", "status"] == "vale" and t.loc["betmgm", "our_line"] == 24.5
    assert t.loc["caesars", "status"] == "fora_da_faixa"
    assert t.loc["bovada", "status"] == "nao_vale"
    assert "unibet" not in t.index
    luka = c[c.player.str.startswith("Luka")].iloc[0]
    assert luka.status == "vale" and luka.our_line == 8.5
    assert c[c.player == "Ninguém Aqui"].status.tolist() == ["sem_jogador"]


def test_cli_injects_tab_and_archives(tmp_path):
    stamp = "20261130T230000Z"
    sel_rows().to_csv(tmp_path / f"BDH_2026-11-30_T60_SELECOES_{stamp}.csv", index=False)
    page = tmp_path / f"BDH_2026-11-30_T60_CONFRONTO_{stamp}.html"
    page.write_text("<nav class='tabs' id='tabs'><button data-t='resumo'>Resumo</button><button data-t='combinados'>Combinados</button></nav>"
                    "<section class='tab' id='resumo'></section><section class='tab' id='combinados'></section>", encoding="utf-8")
    raw = tmp_path / "raw.json"
    raw.write_text(json.dumps(dict(fetched_at_utc="2026-11-30T23:00:00+00:00", data=events())))
    r = subprocess.run([sys.executable, str(Path(O.__file__)), "--out", str(tmp_path), "--mode", "T60", "--ledger", str(tmp_path / "u.csv"),
                        "--raw-json", str(raw)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    html = page.read_text(encoding="utf-8")
    assert "<button data-t='casas'>Casas</button>" in html and "id='casas'" in html and "▲ casa acima da odd teórica" in html
    assert (tmp_path / f"BDH_2026-11-30_T60_ODDS_COMPARA_{stamp}.csv").exists()


def test_inject_uses_stable_anchors_and_falls_back(tmp_path):
    p = tmp_path / "a.html"
    p.write_text("<nav id='tabs'><button data-t='resumo'>Resumo</button><!--BDH:TABS_END--></nav><section class='tab' id='resumo'></section><!--BDH:SECTIONS_END-->", encoding="utf-8")
    assert O.inject(p, "<section class='tab' id='casas'>x</section>")
    h = p.read_text(encoding="utf-8")
    assert h.index("data-t='casas'") < h.index("<!--BDH:TABS_END-->") and h.index("id='casas'") < h.index("<!--BDH:SECTIONS_END-->")
    assert not O.inject(p, "<section class='tab' id='casas'>y</section>")      # não duplica
    q = tmp_path / "b.html"
    q.write_text("<nav id='tabs'><button data-t='resumo'>Resumo</button></nav><section class='tab' id='resumo'></section>", encoding="utf-8")
    assert not O.inject(q, "<section class='tab' id='casas'>x</section>")       # sem âncoras: HTML separado


def test_no_key_is_silent_skip(tmp_path, monkeypatch):
    sel_rows().to_csv(tmp_path / "BDH_2026-11-30_T60_SELECOES_20261130T230000Z.csv", index=False)
    env = {k: v for k, v in __import__("os").environ.items() if k != "SPORTSGAMEODDS_API_KEY"}
    r = subprocess.run([sys.executable, str(Path(O.__file__)), "--out", str(tmp_path), "--mode", "T60", "--ledger", str(tmp_path / "u.csv")],
                       capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "ausente" in r.stdout
    assert not (tmp_path / "u.csv").exists()


def test_budget_counts(tmp_path):
    led = tmp_path / "u.csv"
    now = pd.Timestamp("2026-11-30T23:00:00Z")
    O.log_usage(led, dict(fetched_at_utc="2026-11-30T20:00:00+00:00", objects=5))
    O.log_usage(led, dict(fetched_at_utc="2026-11-10T20:00:00+00:00", objects=7))
    O.log_usage(led, dict(fetched_at_utc="2026-10-01T20:00:00+00:00", objects=100))
    assert O.budget(led, now) == (5, 12)
