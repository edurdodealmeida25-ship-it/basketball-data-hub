import re
"""Ponte com o agente de mercado (ops/mercado_agente.py; Eduardo, 04/12). Sem rede: coletas sintéticas no formato da SportsGameOdds."""
import json
import sys
import types
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mercado_agente as M  # noqa: E402
from agente_mercado import nucleo as N  # noqa: E402

D = "2026-12-04"
START = "2026-12-05T00:00:00Z"


def _ev(over_under, odds_o, odds_u):
    bk = lambda o, L: {"odds": o, "overUnder": str(L), "available": True, "lastUpdatedAt": "2026-12-04T10:00:00Z"}   # noqa: E731
    pid = "JALEN_JOHNSON_1_NBA"
    return {"eventID": "E1", "status": {"startsAt": START},
            "teams": {"home": {"names": {"short": "ATL", "long": "Atlanta Hawks"}}, "away": {"names": {"short": "PHI", "long": "Philadelphia 76ers"}}},
            "players": {pid: {"name": "Jalen Johnson"}},
            "odds": {f"assists-{pid}-game-ou-over": {"statID": "assists", "statEntityID": pid, "periodID": "game", "betTypeID": "ou", "sideID": "over",
                                                     "byBookmaker": {b: bk(o, L) for b, (L, o) in odds_o.items()}},
                     f"assists-{pid}-game-ou-under": {"statID": "assists", "statEntityID": pid, "periodID": "game", "betTypeID": "ou", "sideID": "under",
                                                      "byBookmaker": {b: bk(o, L) for b, (L, o) in odds_u.items()}}}}


def _raw(p, fetched, ev):
    Path(p).write_text(json.dumps({"fetched_at_utc": fetched, "data": [ev]}))


def _sel(p, line=7.5, side="Under"):
    pd.DataFrame([dict(mode="PRELIMINAR", target_date=D, generated_at_utc="2026-12-04T10:33:00+00:00", game_id="espn:1", game="PHI@ATL", tip="21h00",
                       start_utc="2026-12-05T00:00:00+00:00", player_id=1630552, player="Jalen Johnson", team="ATL", metric="ast", side=side,
                       line=line, chance=0.70, odd_min=1.43)]).to_csv(p, index=False)


def _day(tmp):
    dd = tmp / "reports" / D
    dd.mkdir(parents=True)
    _raw(dd / f"BDH_{D}_PRELIMINAR_ODDSMANHA_20261204T103318Z.json", "2026-12-04T10:33:18+00:00",
         _ev(7.5, {"draftkings": (7.5, "+110"), "fanduel": (7.5, "-110")}, {"draftkings": (7.5, "-140"), "fanduel": (7.5, "-110")}))
    _sel(dd / f"BDH_{D}_PRELIMINAR_SELECOES_20261204T103300Z.csv")
    _sel(dd / f"BDH_{D}_PRELIMINAR_SELECOES_20261204T103301Z.csv", line=5.5, side="Over")   # a mais recente vale (sem preço na linha)
    return dd


def test_exportar_formato_e_preco(tmp_path):
    dd = _day(tmp_path)
    (dd / f"BDH_{D}_PRELIMINAR_SELECOES_20261204T103301Z.csv").unlink()
    ap = M.exportar(dd, "PRELIMINAR", N.t("2026-12-04T10:40:00Z"))
    assert len(ap) == 1
    a = ap[0]
    assert a["id"] == f"{D}|PHI@ATL|prop:assistencias|Jalen Johnson|under|7.5"
    assert (a["mandante"], a["visitante"], a["evento_id"], a["mercado"], a["selecao"]) == ("Atlanta Hawks", "Philadelphia 76ers", "E1", "prop:assistencias", "under")
    assert a["casa"] == "fanduel" and abs(a["odd"] - 1.909) < 1e-3      # melhor odd na mesma linha
    assert a["chance_modelo"] == 0.70 and a["registrado_em_utc"] == "2026-12-04T10:33:18Z"


def test_sem_preco_vira_condicional(tmp_path):
    dd = _day(tmp_path)
    ap = M.exportar(dd, "PRELIMINAR", N.t("2026-12-04T10:40:00Z"))
    a = ap[0]
    assert a["odd"] is None and a["estimada"] is True


def test_pre_injeta_blocos_e_auditoria(tmp_path):
    dd = _day(tmp_path)
    (dd / f"BDH_{D}_PRELIMINAR_SELECOES_20261204T103301Z.csv").unlink()
    page = dd / f"BDH_{D}_PRELIMINAR_ENXUTO_20261204T103300Z.html"
    page.write_text('<div class="pane" id="p-geral"><section class="band"><div class="wrap">x</div></section>\n</div>\n\n<div id="gpanes"></div>')
    z = types.SimpleNamespace(day_dir=str(dd), mode="PRELIMINAR", page=str(page))
    out = M.cmd_pre(z, N.t("2026-12-04T10:40:00Z"))
    assert out["apostas_lidas"] == 1 and out["com_preco"] == 1
    h = page.read_text()
    assert "Leitura do mercado" in h and "Banca e seleção" in h and h.index("id='mercado'") < h.index('id="gpanes"')
    bj = json.loads(re.search(r"id='bdh-banca'>(.*?)</script>", h).group(1))   # decisão por linha para os cartões do enxuto
    assert bj["stake_max"] == M.BC["STAKE_MAX_U"] and bj["apostas"][0]["n"] == "Jalen Johnson"
    assert {"dec", "u", "om", "odd", "l", "s", "m"} <= set(bj["apostas"][0])
    M.cmd_pre(z, N.t("2026-12-04T10:41:00Z"))                    # reaplicar não duplica o bloco
    assert page.read_text().count("id='mercado'") == 1
    # fechamento T-30: o mercado foi para o nosso lado (under mais curto) -> CLV positivo
    _raw(dd / f"BDH_{D}_T30_ODDS_RAW_20261204T233000Z.json", "2026-12-04T23:30:00+00:00",
         _ev(7.5, {"draftkings": (7.5, "+130"), "fanduel": (7.5, "+120")}, {"draftkings": (7.5, "-160"), "fanduel": (7.5, "-150")}))
    act = pd.DataFrame([dict(player_id=1630552, minutes_numeric=34.0, ast=5.0, pts=20.0, reb=8.0, fg3m=1.0)])
    X = M.audit(tmp_path, D, act)
    s = X["clv"]["resumo"]["todas"]
    assert s["n"] == 1 and s["clv_medio"] > 0
    assert X["res"][f"{D}|PHI@ATL|prop:assistencias|Jalen Johnson|under|7.5"] == "ganhou"
    assert X["aval"]["sem_filtro_1u"]["n"] == 1
    assert (tmp_path / "mercado" / "clv" / "nba" / "registro_clv.jsonl").exists()
    assert (tmp_path / "mercado" / "avaliacao" / f"{D}.json").exists()
    html = M.audit_html(X, D)
    assert "CLV da entrada" in html and "ROI com filtro" in html
    M.audit(tmp_path, D, act)                                     # segunda vez não duplica o registro
    assert len((tmp_path / "mercado" / "clv" / "nba" / "registro_clv.jsonl").read_text().strip().splitlines()) == 1


def test_uniao_fica_com_a_primeira_entrada_com_preco():
    a0 = {"id": "x", "odd": None}
    a1 = {"id": "x", "odd": 1.9, "casa": "fanduel"}
    a2 = {"id": "x", "odd": 2.1, "casa": "draftkings"}
    assert M._uniao([[a0], [a1], [a2]])["x"] is a1
