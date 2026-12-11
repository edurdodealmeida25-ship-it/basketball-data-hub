"""Testes da edição pós-escalação (ops/pos_escalacao.py, pedido de 11/12). Base sintética, sem rede."""
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import leitura as LT  # noqa: E402
import pos_escalacao as PE  # noqa: E402
from test_leitura import ABBR, A, B, BENCH, MATE, NAMES, OPP1, STAR, TARGET, _base, _pick  # noqa: E402

NOW = datetime(2026, 12, 11, 23, 30, tzinfo=timezone.utc)
LAD = [[x + 0.5, max(0.02, min(0.98, 0.5 + (19.0 - x - 0.5) * 0.06))] for x in range(0, 40)]
LADB = [[x + 0.5, max(0.02, min(0.98, 0.5 + (6.0 - x - 0.5) * 0.08))] for x in range(0, 30)]


def _D():
    picks = [_pick(), _pick(n="Estrela Um", line=24.5, prob=60, v3=25.0, mn=34.0)]
    for p in picks:
        p["odd"] = "1,90"
    s = [dict(n="Colega Dois", t="ATL", o="BOS", g="ATL @ BOS", mn=29.0, m={"pts": dict(v3=19.0, lad=LAD)}),
         dict(n="Estrela Um", t="ATL", o="BOS", g="ATL @ BOS", mn=34.0, m={"pts": dict(v3=25.0, lad=LAD)}),
         dict(n="Reserva Tres", t="ATL", o="BOS", g="ATL @ BOS", mn=14.0, m={"pts": dict(v3=6.0, lad=LADB)}),
         dict(n="Rival Um", t="BOS", o="ATL", g="ATL @ BOS", mn=34.0, m={"pts": dict(v3=25.0, lad=LAD)})]
    return dict(games=[dict(id="espn:1", away="ATL", home="BOS", tip="21h00", started=False, head=dict(godds="", ctx=[]), picks=picks)],
                search=s, meta=dict(date="11/12/2026", kind="T30"))


def _esc(status="Confirmed"):
    return {A: dict(status=status, titulares={MATE: "G", BENCH: "F"}, inativos={STAR}, nomes={}, ts=""),
            B: dict(status=status, titulares={OPP1: "F"}, inativos=set(), nomes={}, ts="")}


def _offers():
    rows = [dict(key="reserva tres", metric="pts", line=7.5, side=s, book="casa1", odd=1.95, fetched=pd.Timestamp(NOW)) for s in ("Over", "Under")]
    return pd.DataFrame(rows)


def _ctx(offers=None):
    p = _base()
    c = LT.Ctx(p, TARGET, names=NAMES, status={}, abbr=ABBR, offers=offers)
    c.offers = offers.assign(key="reserva tres") if offers is not None else None
    return c


def test_casos_da_edicao():
    import odds_compare as OC
    off = _offers().assign(key=OC.name_key("Reserva Tres"))
    ctx = _ctx()
    ctx.offers = off
    e1 = {BENCH: dict(e1_min=24.0, st_rec=0.0, st=1.0), MATE: dict(e1_min=29.0, st_rec=1.0, st=1.0)}
    D, reg = PE.build(_D(), ctx, _esc(), "esc.json", NOW, e1, {BENCH: (4, 30.0)}, {}, NOW)
    g = D["games"][0]
    ef = {p["n"]: p["mudou_escalacao"]["efeito"] for p in g["picks"] if "mudou_escalacao" in p}
    assert ef["Estrela Um"] == "saiu"                                   # inativo: seleção não some, fica "saiu"
    assert ef["Colega Dois"] == "reforça"                               # ganha volume sem a estrela
    nova = [p for p in g["picks"] if p.get("nova_por_escalacao")]
    assert nova and nova[0]["n"] == "Reserva Tres" and nova[0]["side"] == "Over"   # titular novo vira seleção nova
    gm = {x["jogador"]: x for x in g["escalacao"]["ganham_minutos"]}
    assert gm["Reserva Tres"]["min_depois"] > 25 and gm["Reserva Tres"]["n_jogos"] == 4
    assert g["escalacao"]["status"] == "confirmada" and {"jogador": "Estrela Um", "time": "ATL", "motivo": "inativo na escalação"} in g["escalacao"]["fora"]
    rb = next(s for s in D["search"] if s["n"] == "Reserva Tres")["mudou_escalacao"]
    assert rb["minutos_antes"] == 14.0 and rb["projecao_depois"] > rb["projecao_antes"]
    me = next(p for p in g["picks"] if p["n"] == "Colega Dois")["mudou_escalacao"]
    assert me["chance_depois"] > me["chance_antes"] and me["odd_min_nova"] == round(1 / me["chance_depois"], 2)
    assert next(p for p in g["picks"] if p["n"] == "Colega Dois")["prob"] == 58   # chance oficial não é reescrita
    assert D["meta"]["kind"].startswith("Pós-escalação") and len(reg) >= 3


def test_sem_confirmacao_mantem_projecao():
    D, reg = PE.build(_D(), _ctx(), _esc("Expected"), "esc.json", NOW, {}, {}, {}, NOW)
    g = D["games"][0]
    assert g["escalacao"]["status"] == "provavel" and not reg
    assert all("mudou_escalacao" not in p for p in g["picks"])
    D, _ = PE.build(_D(), _ctx(), {}, "esc.json", NOW, {}, {}, {}, NOW)
    assert D["games"][0]["escalacao"]["status"] == "pendente"


def test_duvida_que_joga_volta_ao_normal():
    D, _ = PE.build(_D(), _ctx(), {A: dict(status="Confirmed", titulares={MATE: "G", STAR: "F"}, inativos=set(), nomes={}, ts=""),
                                   B: dict(status="Confirmed", titulares={OPP1: "F"}, inativos=set(), nomes={}, ts="")},
                    "esc.json", NOW, {}, {}, {STAR: "questionable"}, NOW)
    me = next(p for p in D["games"][0]["picks"] if p["n"] == "Estrela Um")["mudou_escalacao"]
    assert me["efeito"] == "neutro" and me["projecao_depois"] == me["projecao_antes"] and "projeção normal" in me["motivo"]
