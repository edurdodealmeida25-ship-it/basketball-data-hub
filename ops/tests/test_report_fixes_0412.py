"""Correções do relatório de auditoria apontadas na rodada de 03/12 (pedido do Eduardo, 04/12/2026)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import audit_deep as AD  # noqa: E402
import audit_potential as AP  # noqa: E402
import book_audit as BA  # noqa: E402
import multipla as MP  # noqa: E402


def _games(n):
    return pd.DataFrame(dict(game_id=[f"espn:{i}" for i in range(n)] * 2, target_date="2026-12-05", ok=[1.0, 0.0] * n, prob=0.5))


def test_interval_needs_ten_games():
    assert BA.MIN_GAMES_CI == 10
    lo, hi = BA.boot_games(_games(3), "ok", "prob", 200)          # 3 jogos davam faixas falsamente estreitas (M3, M4 e M5 em 03/12)
    assert not np.isfinite(lo) and not np.isfinite(hi)
    assert not np.isfinite(BA.boot_games(_games(9), "ok", "prob", 200)[0])
    lo, hi = BA.boot_games(_games(10), "ok", "prob", 200)
    assert np.isfinite(lo) and np.isfinite(hi) and lo <= 0 <= hi
    assert BA.ci_txt((np.nan, np.nan)) == "" and BA.ci_txt(None) == ""          # sem jogos suficientes, nada de "(— a —)"
    assert BA.ci_txt((-0.031, 0.052)) == " <span class='mu'>(−3,1 a +5,2)</span>"
    assert BA.ci_txt((-0.031, 0.052), suf="%") == " <span class='mu'>(−3,1% a +5,2%)</span>"


def test_section9_reason_knows_rule_a1():
    assert AD.A1_START == BA.A1_START
    r = AD.no_selection_reason(False, True, 32, 3, 1, "2026-12-03")       # UTA@POR em 03/12: Ace Bailey estava no T-60 e no T-30, sem preço
    assert "regra A1" in r and "1 leitura(s) na edição final" in r and "55% e 67%" not in r
    old = AD.no_selection_reason(False, True, 32, 3, 1, "2026-12-02")     # antes da A1 o texto antigo continua valendo
    assert "55% e 67%" in old and "regra A1" not in old
    assert "55% e 67%" in AD.no_selection_reason(False, True, 32, 3, 0, "2026-12-03")   # com A1, mas sem leitura na edição final
    assert AD.no_selection_reason(True, True, 32, 3, 1, "2026-12-03") == ""
    assert AD.no_selection_reason(False, False, 0, 0, 0, "2026-12-03") == "nenhuma edição gravada antes do início"
    assert "nenhuma das 33 leituras" in AD.no_selection_reason(False, True, 33, 0, 0, "2026-12-03")


def test_final_edition_readings_listed_under_a1():
    S = pd.DataFrame(dict(game_id=["g1"] * 3, mode=["PRELIMINAR", "T60", "T30"], best=[True] * 3, player_id=[9, 9, 9], player=["Ace"] * 3, metric=["reb"] * 3,
                          side=["Under"] * 3, line=[6.5] * 3, chance=[0.65] * 3,
                          generated_at_utc=["2026-12-03T12:00:00Z", "2026-12-04T01:24:00Z", "2026-12-04T02:21:00Z"]))
    act = pd.DataFrame(dict(player_id=[9], minutes_numeric=[38.0], reb=[8.0]))
    fin = AD.prelim_shadow(S, "g1", act, ("T30", "T60"))
    assert len(fin) == 1 and fin[0][0].mode == "T30" and fin[0][2] == "não bateria"            # só a última edição de validação
    assert len(AD.prelim_shadow(S, "g1", act)) == 1 and AD.prelim_shadow(S, "g1", act)[0][0].mode == "PRELIMINAR"
    cov = [dict(game="UTA@POR", gid="g1", nsel=0, nfin=1, modes={}, hits=0, nplayed=0, score="UTA 109 × 118 POR", ncls=32, nconv=3,
                why=AD.no_selection_reason(False, True, 32, 3, 1, "2026-12-03"))]
    h = AD.cov_html(cov, S, act, pd.DataFrame())
    assert "Leituras da edição final, só como informação" in h and "retirados na validação" not in h and "0 de 1 bateriam" in h


def test_section7_single_class_has_no_dashes():
    j = pd.DataFrame(dict(klass=["Convergência moderada"], metric=["reb"], resultado=["não bateu"], chance=[0.56]))
    h = AD.conv_html(j)
    assert "só houve destaque secundário" in h and "com uma classe só na rodada não há composição a comparar" in h
    assert "— dos destaques" not in h and "principal —" not in h
    both = pd.DataFrame(dict(klass=["Convergência moderada", "Convergência forte"], metric=["reb", "pts"], resultado=["bateu", "bateu"], chance=[0.56, 0.64]))
    assert "dos destaques principais eram rebotes" in AD.conv_html(both)


def test_unnamed_player_is_labelled():
    assert AP.pname({7: "Fulano de Tal"}, 7) == "Fulano de Tal"
    assert AP.pname({}, 1643113) == "jogador sem nome no registro (id 1643113)"       # bloco 4 de 03/12 mostrava só "1643113"


def test_early_line_shows_collection_time_and_flags_late_collection():
    R = pd.DataFrame(dict(fonte_cedo=["manha", "manha"], coleta_cedo_utc=["2026-12-03T23:42:27+00:00"] * 2,
                          start_utc=["2026-12-04T00:30:00+00:00", "2026-12-04T03:00:00+00:00"]))
    t = MP.early_note(R)                                                              # 03/12: a "manhã" saiu às 20h42, 48 min antes do primeiro jogo
    assert "às 20h42 de Brasília" in t and "0,8 h antes do primeiro jogo" in t and "não compara" in t
    ok = MP.early_note(R.assign(coleta_cedo_utc="2026-12-03T10:30:00+00:00"))        # 07h30 de Brasília: sem aviso
    assert "às 07h30 de Brasília" in ok and "14,0 h antes" in ok and "Atenção" not in ok
    assert MP.early_note(R.assign(fonte_cedo="abertura")) == "" and MP.early_note(pd.DataFrame()) == ""
    h = MP.clv_html([], "BDH_2026-12-03_PRELIMINAR_ODDSMANHA_20261203T234227Z.json", "2026-12-03", t)
    assert "linha cedo = BDH_2026-12-03_PRELIMINAR_ODDSMANHA" in h and "Coleta feita às 20h42" in h
