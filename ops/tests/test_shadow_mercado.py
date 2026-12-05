"""Sombra M6 (método de mercado de @nuncafoisorte_: Under com EV ≥ +7% após queda de odd), pré-registrada em 04/12/2026."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shadow_mercado as SM6  # noqa: E402

START = "2026-12-05T00:30:00Z"
DAY = "2026-12-04"


def _am(d):
    """decimal -> americana (string), como a SGO grava."""
    return f"+{round((d - 1) * 100)}" if d >= 2 else f"-{round(100 / (d - 1))}"


def coleta(path, fetched, books, open_line=12.5, open_under=1.95, pid="AS_1_NBA", name="Alex Sarr", stat="points"):
    """books = {casa: (linha, odd over, odd under)} (odds decimais)."""
    bu = {b: dict(available=True, odds=_am(u), overUnder=str(ln), lastUpdatedAt=fetched) for b, (ln, o, u) in books.items()}
    bo = {b: dict(available=True, odds=_am(o), overUnder=str(ln), lastUpdatedAt=fetched) for b, (ln, o, u) in books.items()}
    odds = {f"{stat}-{pid}-game-ou-under": dict(oddID=f"{stat}-{pid}-game-ou-under", opposingOddID=f"{stat}-{pid}-game-ou-over", statID=stat,
                                                 statEntityID=pid, periodID="game", betTypeID="ou", sideID="under", bookOverUnder=str(open_line),
                                                 openBookOverUnder=str(open_line), openBookOdds=_am(open_under), byBookmaker=bu),
            f"{stat}-{pid}-game-ou-over": dict(oddID=f"{stat}-{pid}-game-ou-over", opposingOddID=f"{stat}-{pid}-game-ou-under", statID=stat,
                                                statEntityID=pid, periodID="game", betTypeID="ou", sideID="over", bookOverUnder=str(open_line), byBookmaker=bo)}
    Path(path).write_text(json.dumps(dict(fetched_at_utc=fetched, data=[dict(eventID="E1", status=dict(startsAt=START),
                                                                             players={pid: dict(name=name)}, odds=odds)])))


def _day(tmp_path):
    d = tmp_path / "reports" / DAY
    d.mkdir(parents=True)
    # manhã (fora da janela de 6 h): serve de "antes"
    coleta(d / f"BDH_{DAY}_PRELIMINAR_ODDSMANHA_1.json", "2026-12-04T10:30:00Z",
           dict(fanduel=(12.5, 1.90, 1.90), draftkings=(12.5, 1.90, 1.90), betmgm=(12.5, 1.87, 1.95)))
    # T-60: Under cai 1,90 → 1,80 na FanDuel e na DraftKings; BetMGM ainda paga 2,05 na mesma linha (EV ≈ 2,05 × 0,526 = 1,08)
    # e a Caesars paga 1,95 numa linha 1 ponto acima (13,5), onde a Bovada cota os dois lados (justo ≈ 0,58 → EV ≈ 1,14, a maior)
    coleta(d / f"BDH_{DAY}_T60_ODDS_RAW_2.json", "2026-12-04T23:30:00Z",
           dict(fanduel=(12.5, 2.00, 1.80), draftkings=(12.5, 2.00, 1.80), betmgm=(12.5, 1.80, 2.05), caesars=(13.5, 1.80, 1.95),
                bovada=(13.5, 2.30, 1.65)))
    return d


def test_rules_frozen_and_stake():
    C = SM6.CFG
    assert C["lado"] == "under" and C["ev_minimo"] == 1.07 and C["janela_horas_antes"] == 6 and C["queda_minima_odd"] == 0.03
    assert C["odd_minima"] == 1.25 and C["diferenca_minima_linha"] == 0.5 and C["ignora_acima_da_abertura"] is True
    assert C["banca"] == {"banca_u": 100.0, "kelly_fracao": 0.25, "stake_min_simples_u": 1.25, "stake_max_u": 2.0, "passo_u": 0.25}
    assert "pinnacle" in C["casas_referencia"] and "fanduel" in C["casas_referencia"]
    # Kelly ¼ sobre 100 u, entre 1,25 e 2 u
    assert SM6.stake(0.4914, 2.22) == 1.75        # Kelly ¼ ≈ 1,86 u → degrau de 0,25
    assert SM6.stake(0.4914, 2.40) == 2.0         # Kelly ¼ ≈ 3,2 u → teto de 2 u
    assert SM6.stake(0.50, 2.04) == 1.25          # Kelly ¼ ≈ 0,48 u → piso de 1,25 u
    assert SM6.stake(0.45, 2.0) == 0.0            # sem valor, sem stake
    # exemplo do guia: Pinnacle 1,877 / 1,943 → justo do Under ≈ 49,1%; Bet365 2,22 → EV ≈ 108,9%
    p = SM6.no_vig_under(1.877, 1.943)
    assert abs(2.22 * p - 1.0894) < 0.002 and abs(2.40 * p - 1.1778) < 0.002


def test_detect_window_trigger_line_and_ev(tmp_path):
    d = _day(tmp_path)
    Q = SM6.load_quotes(d)
    assert set(Q.book) == {"fanduel", "draftkings", "betmgm", "caesars", "bovada"}
    # a coleta da manhã está fora da janela de 6 h: nenhum alerta
    assert SM6.detect(Q, f"BDH_{DAY}_PRELIMINAR_ODDSMANHA_1.json").empty
    A = SM6.detect(Q, f"BDH_{DAY}_T60_ODDS_RAW_2.json")
    assert len(A) == 1
    a = A.iloc[0]
    assert a.gatilho == "queda de odd" and abs(a.ref_odd_antes - 1.9) < 0.01 and abs(a.ref_odd - 1.8) < 0.01
    assert a.casa == "caesars" and a.tipo_linha == "linha melhor" and a.linha == 13.5
    assert a.fonte_justa.startswith("consenso das casas") and a.ev >= 1.07 and bool(a.entra) and a.stake_u >= 1.25


def test_above_opening_and_low_ev_are_logged_not_entered(tmp_path):
    d = tmp_path / "reports" / DAY
    d.mkdir(parents=True)
    coleta(d / "BDH_x_PRELIMINAR_ODDSMANHA_1.json", "2026-12-04T20:00:00Z", dict(fanduel=(12.5, 1.80, 2.10), betmgm=(12.5, 1.80, 2.10)), open_under=1.95)
    coleta(d / "BDH_x_T60_ODDS_RAW_2.json", "2026-12-04T23:30:00Z", dict(fanduel=(12.5, 1.85, 2.00), betmgm=(12.5, 1.70, 2.40)), open_under=1.95)
    A = SM6.detect(SM6.load_quotes(d), "BDH_x_T60_ODDS_RAW_2.json")
    assert len(A) == 1 and not bool(A.entra.iloc[0]) and A.motivo.iloc[0] == "acima da abertura (odd do Under)" and A.stake_u.iloc[0] == 0
    d2 = tmp_path / "r2"
    d2.mkdir()
    coleta(d2 / "BDH_x_PRELIMINAR_ODDSMANHA_1.json", "2026-12-04T20:00:00Z", dict(fanduel=(12.5, 1.90, 1.90), betmgm=(12.5, 1.90, 1.90)))
    coleta(d2 / "BDH_x_T60_ODDS_RAW_2.json", "2026-12-04T23:30:00Z", dict(fanduel=(12.5, 2.00, 1.80), betmgm=(12.5, 1.85, 1.95)))
    A = SM6.detect(SM6.load_quotes(d2), "BDH_x_T60_ODDS_RAW_2.json")
    assert A.motivo.iloc[0] == "EV abaixo de +7%" and not bool(A.entra.iloc[0])


def test_record_close_grade_and_audit(tmp_path):
    d = _day(tmp_path)
    f, n, k = SM6.record(d, d / f"BDH_{DAY}_T60_ODDS_RAW_2.json", "T60", DAY, {7: "Alex Sarr"}, now=pd.Timestamp("2026-12-04T23:31:00Z"))
    assert n == 1 and k == 1 and f.name.startswith(f"BDH_{DAY}_T60_SOMBRAMERCADO_")
    R = pd.read_csv(f)
    assert R.player_id.iloc[0] == 7 and set(R.param_hash) == {SM6.params_hash()}
    # T-30 (fechamento): o mercado andou para o Under; a Caesars agora cota 13,5 a 1,70 / 2,10 → CLV positivo e linha de consenso menor
    coleta(d / f"BDH_{DAY}_T30_ODDS_RAW_3.json", "2026-12-05T00:05:00Z",
           dict(fanduel=(12.5, 2.10, 1.72), draftkings=(12.5, 2.10, 1.72), caesars=(13.5, 2.10, 1.70)), open_line=11.5)
    # depois do início: ignorada
    coleta(d / f"BDH_{DAY}_T30_ODDS_RAW_4.json", "2026-12-05T00:40:00Z", dict(fanduel=(20.5, 1.9, 1.9), draftkings=(20.5, 1.9, 1.9)))
    act = pd.DataFrame(dict(player_id=[7], minutes_numeric=[30], pts=[11.0], reb=[5.0], ast=[2.0], fg3m=[1.0], pra=[18.0]))
    html = SM6.audit_block(tmp_path, DAY, act)
    L = pd.read_csv(tmp_path / "ops" / "sombra_mercado_avaliacao.csv")
    x = L.iloc[0]
    assert len(L) == 1 and bool(x.acerto) and x.real == 11 and abs(x.lucro_u - x.stake_u * (x.odd - 1)) < 1e-9
    assert x.clv > 0 and x.clv_pontos == 2.0 and str(x.mesma_coleta) == "False"
    assert "Sombra M6" in html and "Entradas da rodada" in html and "Alex Sarr" in html and "Caesars" in html
    # uma vez por rodada
    SM6.audit_block(tmp_path, DAY, act)
    assert len(pd.read_csv(tmp_path / "ops" / "sombra_mercado_avaliacao.csv")) == 1


def test_empty_day_says_so(tmp_path):
    act = pd.DataFrame(dict(player_id=[1], minutes_numeric=[30], pts=[10.0]))
    h = SM6.audit_block(tmp_path, DAY, act)
    assert "Ainda sem rodada conferida" in h
