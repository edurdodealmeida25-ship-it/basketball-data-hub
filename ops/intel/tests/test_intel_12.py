"""INTEL-1.2 (diretriz consolidada de 09/12, §19): regressões das ressalvas da auditoria do PR 56, reproduzidas no código de 2326125.
Cada teste falhava antes da correção correspondente."""
import copy
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_intel import doc, env  # noqa: E402,F401
from test_intel_v11 import ED, _bk, _cap, _mk_read  # noqa: E402

import book as BK  # noqa: E402
import pack as PK  # noqa: E402


# ------------------------------------------------------------------ 1. idade individual da cotação
def test_old_quote_in_fresh_capture_is_not_executable(tmp_path):
    # captura das 22h50 (fresca), mas a cotação da fanduel não é atualizada desde 19h: idade 240 min na edição das 23h
    _cap(tmp_path, "20261210T225000Z", dict(fanduel=_bk(14.5, "+120", upd="2026-12-10T19:00:00Z"), draftkings=_bk(14.5, "-110")),
         dict(fanduel=_bk(14.5, "-140", upd="2026-12-10T19:00:00Z"), draftkings=_bk(14.5, "-110")))
    MK, x, mk = _mk_read(tmp_path)
    z = {r["L"]: r for r in mk["ladder"]}[14.5]
    assert z["best_over"] == pytest.approx(1.909, abs=0.01) and z["best_over_book"] == "draftkings"    # 2,20 antiga não é executável
    assert any(e["book"] == "fanduel" and "vencida" in e["motivo"] for e in z["excl_over"])          # mas fica registrada, com motivo
    sv = MK.side_view(mk, x, "Over", 14.5, "B")
    assert sv["exec_book"] == "draftkings" and sv["exec_age_min"] <= 30


def test_unknown_quote_age_is_not_executable(tmp_path):
    b = _bk(14.5, "-110")
    b.pop("lastUpdatedAt")
    b["altLines"] = []
    _cap(tmp_path, "20261210T225000Z", dict(fanduel=b), dict(fanduel=dict(b)))
    MK, x, mk = _mk_read(tmp_path)
    z = {r["L"]: r for r in mk["ladder"]}[14.5]
    assert z["best_over"] is None and z["excl_over"][0]["motivo"].startswith("idade desconhecida")


def test_withdrawn_offer_not_inherited_from_older_capture(tmp_path):
    # 22h: oferta presente; 22h40: o MESMO evento é capturado de novo, mas sem este jogador/métrica → oferta retirada
    _cap(tmp_path, "20261210T220000Z", dict(fanduel=_bk(14.5, "-110")), dict(fanduel=_bk(14.5, "-110")))
    ev = dict(eventID="E1", status=dict(startsAt="2026-12-11T00:00:00Z"), players=dict(P9=dict(name="Outro")), odds={})
    (tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T224000Z.json").write_text(json.dumps(dict(fetched_at_utc="2026-12-10T22:40:00+00:00", data=[ev])))
    MK, x, mk = _mk_read(tmp_path)
    assert mk["offer_state"].startswith("retirada")
    assert all(z["best_over"] is None and z["best_under"] is None for z in mk["ladder"])
    sv = MK.side_view(mk, x, "Over", 14.5, "B")
    assert sv["exec_odd"] is None and sv["offered"] == []


def test_event_missing_from_later_capture_is_partial_not_withdrawn(tmp_path):
    _cap(tmp_path, "20261210T224500Z", dict(fanduel=_bk(14.5, "-110")), dict(fanduel=_bk(14.5, "-110")))
    ev = dict(eventID="E2", status=dict(startsAt="2026-12-11T02:00:00Z"), players={}, odds={})
    (tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T225500Z.json").write_text(json.dumps(dict(fetched_at_utc="2026-12-10T22:55:00+00:00", data=[ev])))
    MK, x, mk = _mk_read(tmp_path)
    assert mk["offer_state"].startswith("evento ausente")
    assert {r["L"]: r for r in mk["ladder"]}[14.5]["best_over"] is not None    # idade da própria cotação ainda é válida


def test_stale_capture_not_executable(tmp_path):
    _cap(tmp_path, "20261210T180000Z", dict(fanduel=_bk(14.5, "-110", upd="2026-12-10T17:59:00Z")), dict(fanduel=_bk(14.5, "-110", upd="2026-12-10T17:59:00Z")))
    MK, x, mk = _mk_read(tmp_path)
    assert mk["stale"] and all(z["best_over"] is None for z in mk["ladder"])
    assert {r["L"]: r for r in mk["ladder"]}[14.5]["hist_over"] is not None     # preço preservado como histórico


# ------------------------------------------------------------------ 2. devolução (push): mesma definição dos dois lados
def test_divergence_uses_same_push_definition_on_integer_line(tmp_path):
    _cap(tmp_path, "20261210T225000Z", dict(fanduel=_bk(14, "-110")), dict(fanduel=_bk(14, "-110")), line=14)
    MK, x, mk = _mk_read(tmp_path)
    for z in mk["ladder"]:
        if z["L"] == 14:
            z["v71_over"], z["v71_push"] = 0.45, 0.10        # incondicional: 45% Over, 10% devolução, 45% Under
    sv = MK.side_view(mk, x, "Over", 14, "B")
    assert mk["nv_over"] == pytest.approx(0.5)
    assert sv["v71_sem_devolucao"] == pytest.approx(0.5) and sv["div_pp"] == pytest.approx(0.0)   # antes: 0,45 − 0,50 = −5 p.p. espúrio
    su = MK.side_view(mk, x, "Under", 14, "B")
    assert su["div_pp"] == pytest.approx(0.0)


# ------------------------------------------------------------------ 3. reconstrução nunca substitui o prospectivo
def _rec(tid, kind, gen, stamp, cls="A", level=10.5):
    side = dict(level=level, cls=cls, market={})
    return dict(thesis_id=tid, record_id=BK._rid(tid, "T60", stamp + kind), kind=kind, mode="T60", generated_utc=gen, start_utc="2026-12-11T00:00:00+00:00",
                sides=dict(Over=side, Under=dict(side, level=None)))


def test_last_pregame_keeps_prospective_separate():
    tid = "2026-12-10|espn:1|10|pts"
    rows = [_rec(tid, "prospectivo", "2026-12-10T22:00:00+00:00", "a"), _rec(tid, "reconstruído", "2026-12-10T23:30:00+00:00", "b", cls="D")]
    P = BK.last_pregame(rows)
    assert {v["last"]["kind"] for v in P.values()} == {"prospectivo", "reconstruído"}
    pros = [v for v in P.values() if v["last"]["kind"] == "prospectivo"][0]
    assert pros["last"]["sides"]["Over"]["cls"] == "A" and pros["n"] == 1


def test_previous_does_not_link_across_kinds(tmp_path, doc):
    d = copy.deepcopy(doc)
    BK.write(tmp_path, d, "20261210T220000Z", "reconstruído")
    f, recs = BK.write(tmp_path, d, "20261210T230000Z", "prospectivo")
    assert all(r["revisa"] is None and r["estado"] == "nova" for r in recs)       # antes: 'mantida' apontando para a reconstrução


def test_summary_general_is_prospective_only():
    A = pd.DataFrame([dict(played=True, hit=True, sport_cls="A", kind="prospectivo", mechanism="m", errors=[], f_hist=0.7, integrated=None, ret_unit=None, p_house=None),
                      dict(played=True, hit=False, sport_cls="A", kind="reconstruído", mechanism="m", errors=[], f_hist=0.7, integrated=None, ret_unit=None, p_house=None)])
    S = BK.summarize(A)
    assert S["geral"]["n"] == 1 and S["geral"]["hits"] == 1 and S["reconstruído (à parte)"]["n"] == 1


def test_ai_audit_dedup_per_temporal():
    AI = pd.DataFrame([dict(key="k", player_id=1, game_id="g", temporal="prospectivo", interpreted_utc="2026-12-10T21:00:00Z", imported_utc=None,
                            category="acerto pelo mecanismo previsto", hit=True, real=10.0, risk_text_match=False),
                       dict(key="k", player_id=1, game_id="g", temporal="reconstruído", interpreted_utc="2026-12-11T12:00:00Z", imported_utc=None,
                            category="erro de interpretação", hit=False, real=10.0, risk_text_match=False)])
    S = BK.summarize_v11(None, AI)
    assert S["ia_teses: prospectivo"]["n"] == 1 and S["ia_teses: reconstruído"]["n"] == 1   # antes: a reconstrução apagava o prospectivo


def test_reconstructed_ai_never_reaches_prospective_doc(doc):
    d = copy.deepcopy(doc)
    d.update(kind="prospectivo", edition_stamp="20261210T230000Z")
    gm, pl = d["games"][0], d["games"][0]["players"][0]
    m = next(iter(pl["metrics"]))
    key = f"{d['target_date']}|{gm['id']}|{pl['pid']}|{m}"
    rec = dict(etapa="esporte", mode=d["mode"], edition_stamp="20261210T220000Z", kind="reconstruído", items=[dict(key=key, x=1)])
    PK.merge_ai(d, [rec])
    assert "ai_prev" not in pl["metrics"][m] and "ai" not in pl["metrics"][m]
    rec["kind"] = "prospectivo"
    PK.merge_ai(d, [rec])
    assert "ai_prev" in pl["metrics"][m]


# ------------------------------------------------------------------ 4. CLV ligado ao evento da tese
def test_clv_ignores_other_event_of_same_player(tmp_path):
    _cap(tmp_path, "20261210T220000Z", dict(fanduel=_bk(14.5, "-110")), dict(fanduel=_bk(14.5, "-110")))
    ev = dict(eventID="E9", status=dict(startsAt="2026-12-12T00:00:00Z"), players=dict(P1=dict(name="Jogador Teste")),
              odds=json.loads((tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T220000Z.json").read_text())["data"][0]["odds"])
    for o in ev["odds"].values():
        o["bookOverUnder"] = "30.5"
    (tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T230000Z.json").write_text(json.dumps(dict(fetched_at_utc="2026-12-10T23:00:00+00:00", data=[ev])))
    A = pd.DataFrame([dict(player="Jogador Teste", metric="pts", side="Over", market_line=14.5, start_utc="2026-12-11T00:00:00+00:00")])
    out = BK.clv(A, tmp_path)
    assert out.close_line.iloc[0] == 14.5 and out.clv_line.iloc[0] == 0      # antes: 30.5 do jogo seguinte (CLV −16)
