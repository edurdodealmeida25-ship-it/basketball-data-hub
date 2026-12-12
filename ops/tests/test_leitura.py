"""Testes da leitura esportiva por aposta (ops/leitura.py, pedido de 11/12). Base sintética, sem rede."""
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import leitura as LT  # noqa: E402

A, B = 1610612737, 1610612738           # ATL, BOS
ABBR = {A: "ATL", B: "BOS"}
STAR, MATE, BENCH, OPP1 = 101, 102, 103, 201
NAMES = {STAR: "Estrela Um", MATE: "Colega Dois", BENCH: "Reserva Tres", OPP1: "Rival Um"}
TARGET = "2026-12-11"


def _base(n=40, star_missing=range(10, 16), star_recent_missing=False, seed=3):
    """ATL × BOS repetido. STAR (ATL) falta em alguns jogos; nesses jogos MATE ganha minutos e arremessos."""
    rng = np.random.default_rng(seed)
    rows = []
    d0 = pd.Timestamp("2026-10-21")
    for k in range(n):
        g = f"0022600{k:03d}"
        date = d0 + pd.Timedelta(days=k)
        miss = k in star_missing or (star_recent_missing and k >= n - 10)
        for pid, tid, oid in ((STAR, A, B), (MATE, A, B), (BENCH, A, B), (OPP1, B, A)):
            if pid == STAR and miss:
                continue
            boost = pid == MATE and miss
            mins = 36.0 if boost else (34.0 if pid in (STAR, OPP1) else (28.0 if pid == MATE else 14.0))
            fga = 20 if boost else (18 if pid in (STAR, OPP1) else (12 if pid == MATE else 5))
            pts = (28 if boost else 18 if pid == MATE else 25 if pid in (STAR, OPP1) else 6) + int(rng.integers(-2, 3))
            rows.append(dict(game_id=g, player_id=pid, team_id=tid, opp_team_id=oid, game_date=date, season_label="2026-27", mins=mins,
                             fga=fga, fg3a=6, fta=4, pts=pts, reb=5 + (pid == MATE) * int(rng.integers(0, 3)), ast=4, fg3m=2 + int(rng.integers(0, 2))))
    return pd.DataFrame(rows)


def _ctx(p, status=None):
    return LT.Ctx(p, TARGET, names=NAMES, status=status or {}, abbr=ABBR)


def _pick(n="Colega Dois", side="Over", line=19.5, m="pts", prob=58, v3=19.0, mn=29.0, chips=("Sustentação: moderada",)):
    return dict(n=n, t="ATL", o="BOS", side=side, line=line, m=m, txt="", odd="1,85", prob=prob, v3=v3, med=19.0, mn=mn,
                l10=[[20.0, "BOS", True]] * 7 + [[15.0, "BOS", False]] * 3, h2h=[[21.0, "11/26", True], [22.0, "12/26", True]],
                why=["Nas últimas 5 atuações faz 20 pontos por jogo."], chips=list(chips),
                rank=[["Concessão coletiva", "3º que mais cede"]], sim={"n": 5, "mean": 21, "hits": 4, "rows": []}, ln=[])


def _D(picks, godds="Odds do jogo (consenso): Handicap: BOS -11,5 · Total de pontos: 225,5", started=False):
    lad = [[17.5, 0.70], [18.5, 0.64], [19.5, 0.58], [20.5, 0.51], [21.5, 0.45], [22.5, 0.38]]
    return dict(games=[dict(id="espn:1", away="ATL", home="BOS", tip="21h00", started=started,
                            head=dict(godds=godds, ctx=["Ritmo esperado de 102,0 posses por equipe, acima da média da liga (99,4)."]),
                            picks=picks)],
                search=[dict(n="Colega Dois", t="ATL", o="BOS", g="ATL @ BOS", mn=29.0, m={"pts": dict(v3=19.0, lad=lad)})],
                meta=dict(date="11/12/2026", kind="T60"), multi=dict(multis=[]))


def test_leitura_campos_e_oficial_inalterado():
    D = _D([_pick()])
    before = copy.deepcopy(D["games"][0]["picks"][0])
    LT.enrich(D, _ctx(_base()))
    pk = D["games"][0]["picks"][0]
    le = pk["leitura"]
    assert le["forca"] in ("forte", "moderada", "fraca")
    assert isinstance(le["tese"], list) and 1 <= len(le["tese"]) <= 3
    assert isinstance(le["fatores"], list) and isinstance(le["contra"], list)
    for k in ("prob", "odd", "line", "side", "v3", "mn", "l10", "chips"):
        assert pk[k] == before[k], k            # nada do motor muda
    assert any("Handicap" in c for c in le["contra"])   # titular em Over com placar elástico
    assert any("Ritmo" in f for f in le["fatores"])


def test_redistribuicao_titular_fora():
    p = _base()
    D = _D([_pick()])
    LT.enrich(D, _ctx(p, status={STAR: "out"}))
    pk = D["games"][0]["picks"][0]
    rd = pk["redist"]
    assert rd["mensuravel"] and rd["delta_min"] > 0 and rd["delta_fga"] > 0 and rd["delta_metrica"] > 0
    assert rd["selecao_oficial"].startswith("inalterada")
    assert rd["chance_redistribuida"] > rd["chance_original"]
    assert pk["prob"] == 58                                  # chance oficial intacta
    assert any(w.startswith("Redistribuição") for w in pk["why"])
    # contagem única (12/12): o V7.1 já redistribui quem está fora no boletim → a redistribuição é só informação, sem ponto na força
    assert LT.CFG["contagem_unica"] and not any("Redistribuição" in f for f in pk["leitura"]["fatores"])
    assert rd["contagem"].startswith("única") and rd["mudaria_selecao"] is False
    LT.CFG["contagem_unica"] = False
    try:
        D = _D([_pick()])
        LT.enrich(D, _ctx(p, status={STAR: "out"}))
        assert any("Redistribuição" in f for f in D["games"][0]["picks"][0]["leitura"]["fatores"])   # contagem dupla (anterior)
    finally:
        LT.CFG["contagem_unica"] = True


def test_redistribuicao_sem_dupla_contagem():
    """Se o colega já faltou nos 10 jogos recentes, a forma recente já absorveu a ausência: ajuste zero."""
    p = _base(star_missing=range(0, 0), star_recent_missing=True)
    D = _D([_pick()])
    LT.enrich(D, _ctx(p, status={STAR: "out"}))
    rd = D["games"][0]["picks"][0]["redist"]
    assert rd["mensuravel"] and rd["fora"][0]["fracao_recente"] == 0
    assert rd["delta_metrica"] == 0 and rd["delta_min"] == 0


def test_sem_titular_fora_nao_redistribui():
    D = _D([_pick()])
    LT.enrich(D, _ctx(_base()))
    assert "redist" not in D["games"][0]["picks"][0]


def test_duvida_propria_limita_forca():
    D = _D([_pick(chips=("Sustentação: forte",))], godds="")
    LT.enrich(D, _ctx(_base(), status={MATE: "questionable"}))
    le = D["games"][0]["picks"][0]["leitura"]
    assert le["forca"] != "forte" and any("questionável" in c for c in le["contra"])


def test_ligacao_pernas_do_mesmo_jogo():
    ctx = _ctx(_base())
    # mesma pessoa, pontos Over 20,5 e pontos Over 21,5: muito ligadas → conjunta acima do produto
    a = dict(pid=MATE, m="pts", side="Over", line=19.5, chance=0.6)
    b = dict(pid=MATE, m="pts", side="Over", line=20.5, chance=0.5)
    lg = LT.ligacao(ctx, a, b)
    assert lg["n_juntos"] >= 8 and lg["chance_conjunta"] > lg["chance_independente"]
    assert lg["chance_conjunta"] <= min(0.6, 0.5) + 1e-9
    # poucos jogos juntos → independência mantida
    lg2 = LT.ligacao(LT.Ctx(_base(n=5), TARGET, names=NAMES, abbr=ABBR), a, b)
    assert lg2["chance_conjunta"] == lg2["chance_independente"]


def test_combinadas_no_jogo_e_nota_da_multipla():
    D = _D([_pick(), _pick(n="Estrela Um", line=24.5, prob=60, v3=25.0, mn=34.0)])
    LT.enrich(D, _ctx(_base()))
    cb = D["games"][0]["combinadas"]
    assert len(cb) == 1 and cb[0]["simulacao"] is True and {"chance_conjunta", "chance_independente", "n_juntos"} <= set(cb[0])
    assert "uma perna por jogo" in D["multi"]["ligacao"]


def test_jogo_iniciado_mantem_leitura_anterior(tmp_path):
    D0 = _D([_pick()])
    LT.enrich(D0, _ctx(_base()))
    tpl = "<html><script>const D = __D__;</script></html>"
    f0 = tmp_path / f"BDH_{TARGET}_T60_ENXUTO_20261211T220000Z.html"
    f0.write_text(LT.write_D(tpl.replace("__D__", "{}"), D0), encoding="utf-8")
    D1 = _D([_pick()], started=True)
    LT.enrich(D1, _ctx(_base(), status={MATE: "out"}), day_dir=tmp_path, target=TARGET, page_name=f"BDH_{TARGET}_T30_ENXUTO_20261211T233000Z.html")
    assert D1["games"][0]["picks"][0]["leitura"] == D0["games"][0]["picks"][0]["leitura"]
    assert D1["games"][0]["leitura_de"].startswith("última edição")


def test_pagina_ida_e_volta():
    html = '<html><script>const D = {"games":[],"x":"a</b"};\nrender(D)</script></html>'
    D, _, _ = LT.read_D(html)
    D["y"] = "</script>"
    out = LT.write_D(html, D)
    assert "</script>\"" not in out and LT.read_D(out)[0]["y"] == "</script>" and out.endswith("render(D)</script></html>")


def test_parametros_congelados():
    c = json.loads((HERE.parent / "leitura.json").read_text(encoding="utf-8"))
    assert c["forca"]["forte"] > c["forca"]["moderada"] and c["redistribuicao"]["chance_corte"] == 0.55


def test_auditoria_por_forca_e_combinadas(tmp_path):
    day = "2026-11-20"   # dia dentro da base sintética
    p = _base()
    it = [dict(jogo="g1", jogador="Colega Dois", pid=MATE, mk="pts", lado="Over", linha=10.5, origem="motor", forca="forte", pontos=4.5, chance=60),
          dict(jogo="g1", jogador="Reserva Tres", pid=BENCH, mk="pts", lado="Over", linha=30.5, origem="leitura", forca="moderada", pontos=2.0, chance=55)]
    cb = [dict(jogo="g1", pernas=[dict(jogador="Colega Dois", pid=MATE, mk="pts", lado="Over", linha=10.5),
                                  dict(jogador="Reserva Tres", pid=BENCH, mk="pts", lado="Over", linha=30.5)],
               chance_independente=0.33, chance_conjunta=0.30, n_juntos=30)]
    old = dict(itens=[dict(it[0], forca="fraca")], combinadas=[])
    (tmp_path / f"BDH_{day}_T60_LEITURA_20261120T220000Z.json").write_text(json.dumps(old), encoding="utf-8")
    (tmp_path / f"BDH_{day}_T30_LEITURA_20261120T230000Z.json").write_text(json.dumps(dict(itens=it, combinadas=cb)), encoding="utf-8")
    led = tmp_path / "leitura_auditoria.csv"
    R = LT.auditar(tmp_path, day, p, led)
    assert R["por_forca"]["forte"] == dict(n=1, acertos=1, taxa=1.0)          # a última edição pré-jogo vale
    assert R["por_forca"]["moderada"]["acertos"] == 0
    assert R["combinadas"]["n"] == 1 and R["combinadas"]["brier_conjunta"] == round(0.30 ** 2, 4)
    assert R["combinadas"]["brier_independente"] == round(0.33 ** 2, 4)
    LT.auditar(tmp_path, day, p, led)                                          # idempotente
    assert len(pd.read_csv(led)) == 3
