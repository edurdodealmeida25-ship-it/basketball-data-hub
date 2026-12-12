"""Testes da redistribuição por desfalque com soma fechada (ops/desfalque.py, pedido de 12/12). Base sintética, sem rede."""
import copy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

import desfalque as DF  # noqa: E402
from test_leitura import A, BENCH, MATE, STAR, _base, _ctx, _pick  # noqa: E402
from test_pos_escalacao import LAD, LADB  # noqa: E402


def _D():
    picks = [_pick(prob=58), _pick(n="Reserva Tres", line=6.5, prob=50, v3=6.0, mn=14.0)]
    s = [dict(n="Colega Dois", t="ATL", o="BOS", g="ATL @ BOS", mn=29.0, m={"pts": dict(v3=19.0, lad=LAD)}),
         dict(n="Estrela Um", t="ATL", o="BOS", g="ATL @ BOS", mn=34.0, m={"pts": dict(v3=25.0, lad=LAD)}),
         dict(n="Reserva Tres", t="ATL", o="BOS", g="ATL @ BOS", mn=14.0, m={"pts": dict(v3=6.0, lad=LADB)})]
    return dict(games=[dict(id="espn:1", away="ATL", home="BOS", tip="21h00", started=False, picks=picks)], search=s)


def _lads(D):
    return {(s["n"], m): v.get("lad") for s in D["search"] for m, v in s["m"].items()}


def test_soma_fechada_ausencia_nova():
    ctx = _ctx(_base())
    net, det, chk = DF.team_plan(ctx, A, {STAR: True}, [MATE, BENCH])
    assert det and det[0]["motor_ja_sabia"] is False
    assert all(abs(x) < 1e-6 for x in chk.values())            # ganho dos companheiros = parte livre do ausente
    livre = det[0]["livre"]
    assert abs(sum(net[p]["min"] for p in net) - livre["min"]) < 1e-6
    assert det[0]["jogos_sem"] == 6 and det[0]["peso_historico"] > 0
    assert net[MATE]["fg2a"] + net[MATE]["fg3a"] > net[BENCH]["fg2a"] + net[BENCH]["fg3a"]   # histórico: quem ganhou sem ele


def test_ausencia_ja_conhecida_soma_zero():
    """O motor já redistribuiu (boletim): o ajuste é só a diferença entre as divisões e soma zero no time."""
    ctx = _ctx(_base(), status={STAR: "out"})
    net, det, chk = DF.team_plan(ctx, A, {STAR: False}, [MATE, BENCH])
    assert det and det[0]["motor_ja_sabia"] is True
    for v in DF.VOL:
        assert abs(sum(net[p][v] for p in net)) < 1e-6


def test_poucos_jogos_sem_usa_posicao():
    ctx = _ctx(_base(star_missing=range(10, 12)))
    _, det, chk = DF.team_plan(ctx, A, {STAR: True}, [MATE, BENCH])
    assert det[0]["peso_historico"] == 0 and "posição" in det[0]["base"]
    assert all(abs(x) < 1e-6 for x in chk.values())


def test_ajuste_nao_muda_motor():
    ctx = _ctx(_base())
    D = _D()
    D0 = copy.deepcopy(D)
    reg = DF.ajustar(D, ctx, {"espn:1": {A: {STAR: True}}}, _lads(D), "desfalque confirmado")
    pk = D["games"][0]["picks"][0]
    a = pk["ajuste_desfalque"]
    assert a["saiu"] == "Estrela Um" and a["marca"] == "desfalque confirmado"
    assert a["media_depois"] > a["media_antes"] and a["chance_depois"] > a["chance_antes"]
    assert set(a) >= {"saiu", "media_antes", "media_depois", "chance_antes", "chance_depois", "base"}
    for k in ("prob", "line", "side", "odd", "v3", "med"):   # nada do motor muda
        assert pk[k] == D0["games"][0]["picks"][0][k]
    assert reg["escolhas"] and reg["times"][0]["soma_ajuste"]["min"] == 0
    assert all(x["saiu"] == "Estrela Um" for x in reg["jogadores"])


def test_auditoria_com_sem():
    import pandas as pd
    p = _base(n=41)
    ctx = _ctx(p)
    D = _D()
    reg = DF.ajustar(D, ctx, {"espn:1": {A: {STAR: True}}}, _lads(D), "desfalque confirmado")
    reg["camada"] = "posesc"
    day = str(pd.Timestamp(p.game_date.max()).date())
    R = DF.auditar([reg], p, day)
    assert R["escolhas"] >= 1 and R["chance_com"] >= R["chance_sem"]
