"""Relatório único do Motor BDH: reorganiza e renomeia a exibição, sem mudar nenhum número da edição."""
import base64, gzip, json, re
from ops.ui import lean, motor
from ops.tests.test_lean import R, EV, _itf

INTEL = {"games": [{"id": "espn:1", "an": "MEM", "hn": "DET", "players": [{"pid": 1, "n": "A B", "e1": 31.0, "pm": 28.0, "m": {}}]}]}


def _page(with_intel=True):
    html = lean.render(lean.build_data(lean.read_interface(_itf(R)), EV, "f.html"))
    if with_intel:
        b = base64.b64encode(gzip.compress(json.dumps(INTEL).encode())).decode()
        tag = f'<script type="text/plain" id="bdh-intel" data-enc="gzip-b64">{b}</script>\n'
        html = html.replace("</body>", tag + "</body>") if "</body>" in html else html + tag
    return html


def _data(html, rx):
    return re.search(rx, html, re.S).group(1)


def test_numeros_e_selecoes_da_edicao_passam_identicos():
    src = _page(); out = motor.build(src)
    d_src = _data(src, r"\{\nconst D = (.*?);\nconst \$")
    d_out = _data(out, r"\{\nconst D = window\.BDH_D = (.*?);\nconst \$")
    assert json.loads(d_src) == json.loads(d_out)          # seleções, projeções, chances, odds, stakes
    assert "<title>Motor BDH</title>" in out and "BDH:MOTOR inicio" in out and "motor.js" not in out


def test_campo_experimental_sai_e_o_resto_da_analise_fica():
    out = motor.build(_page())
    b = _data(out, r'id="bdh-intel" data-enc="gzip-b64"[^>]*>([^<]+)<')
    doc = json.loads(gzip.decompress(base64.b64decode(b)))
    p = doc["games"][0]["players"][0]
    assert "e1" not in p and p["pm"] == 28.0 and p["n"] == "A B"


def test_sem_enxuto_nem_analise_ainda_gera_pagina():
    out = motor.build("<html><head><title>x</title></head><body><p>só a aba</p></body></html>")
    assert "BDH:MOTOR inicio" in out and "<title>Motor BDH</title>" in out


def test_origem_amarrada_a_execucao(tmp_path):
    import os, time
    d = tmp_path
    old = ["BDH_2026-12-10_T60_INTEL_20261210T210000Z.html", "BDH_2026-12-10_T60_ENXUTO_20261210T210000Z.html"]
    for n in old:
        (d / n).write_text("x")
    past = time.time() - 600
    for n in old:
        os.utime(d / n, (past, past))
    mark = d / "daily.log"; mark.write_text("x"); os.utime(mark, (past + 60, past + 60))
    # nesta execução só saiu o ENXUTO: usa o ENXUTO atual e sinaliza a falta da análise; nunca a INTEL antiga
    (d / "BDH_2026-12-10_T60_ENXUTO_20261210T220000Z.html").write_text("x")
    f, ok = motor.source_page(d, "2026-12-10", "T60", since=mark)
    assert f.endswith("ENXUTO_20261210T220000Z.html") and ok is False
    (d / "BDH_2026-12-10_T60_INTEL_20261210T220000Z.html").write_text("x")
    f, ok = motor.source_page(d, "2026-12-10", "T60", since=mark)
    assert f.endswith("INTEL_20261210T220000Z.html") and ok is True
    # stamp exato, sem cair para outro horário
    assert motor.source_page(d, "2026-12-10", "T60", stamp="20261210T230000Z") == (None, False)
    assert motor.source_page(d, "2026-12-10", "T60", stamp="20261210T210000Z")[0].endswith("INTEL_20261210T210000Z.html")
    # sem stamp nem marcador: não escolhe nada
    assert motor.source_page(d, "2026-12-10", "T60") == (None, False)
    assert motor.source_page(d, "2026-12-10", "T30", since=mark) == (None, False)


def test_sem_analise_detalhada_marca_o_aviso():
    out = motor.build(_page(with_intel=False), analise_ok=False)
    assert "window.BDH_MOTOR_SEM_ANALISE = true" in out
    assert "BDH_MOTOR_SEM_ANALISE = true" not in motor.build(_page())


def _intel_page(games):
    b = base64.b64encode(gzip.compress(json.dumps({"games": games}).encode())).decode()
    return f'<html><body><script type="text/plain" id="bdh-intel" data-enc="gzip-b64">{b}</script></body></html>'


def _edicao(d, nome, gen, kind="prospectivo", started=False, n="x"):
    g = {"id": "espn:1", "an": "BOS", "hn": "ATL", "started": started, "players": [{"n": n, "e1": 1.0}]}
    (d / f"{nome}.html").write_text(_intel_page([g]))
    (d / f"{nome}.json.gz").write_bytes(gzip.compress(json.dumps(
        {"kind": kind, "generated_utc": gen, "games": [{"id": "espn:1", "start_utc": "2026-12-09T00:00:00+00:00"}]}).encode()))


def test_jogo_iniciado_usa_a_ultima_analise_prospectiva_antes_do_inicio(tmp_path):
    _edicao(tmp_path, "BDH_2026-12-08_T60_INTEL_20261208T222519Z", "2026-12-08T22:25:19+00:00", n="antiga")
    _edicao(tmp_path, "BDH_2026-12-08_T15_INTEL_20261208T234257Z", "2026-12-08T23:42:57+00:00", n="ultima_pre")
    # gravada depois do início, mesmo marcada como não iniciada: não vale
    _edicao(tmp_path, "BDH_2026-12-08_T30_INTEL_20261209T001500Z", "2026-12-09T00:15:00+00:00", n="depois")
    # reconstrução anterior ao início: não vale
    _edicao(tmp_path, "BDH_2026-12-08_T60_INTEL_20261208T235500Z", "2026-12-08T23:55:00+00:00", kind="reconstruído", n="reconstr")
    # página sem o registro completo: não vale
    (tmp_path / "BDH_2026-12-08_T30_INTEL_20261208T235900Z.html").write_text(_intel_page([{"id": "espn:1", "an": "BOS", "hn": "ATL", "started": False, "players": []}]))
    ex = motor.pre_tip_games(tmp_path, "2026-12-08", "20261209T021139Z", set())
    assert len(ex) == 1 and ex[0]["players"][0]["n"] == "ultima_pre" and ex[0]["origem"]["edicao"] == "T15"
    assert motor.pre_tip_games(tmp_path, "2026-12-08", "20261209T021139Z", {("BOS", "ATL")}) == []   # já coberto pela execução
    out = motor.build(_page(), extra=ex)
    blk = _data(out, r'id="bdh-intel-motor" data-enc="gzip-b64">([^<]+)<')
    doc = json.loads(gzip.decompress(base64.b64decode(blk)))
    assert doc["games"][0]["origem"]["stamp"] == "20261208T234257Z" and "e1" not in doc["games"][0]["players"][0]
