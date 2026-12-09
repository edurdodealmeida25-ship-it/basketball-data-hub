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


def test_source_page_prefere_intel_da_mesma_execucao(tmp_path):
    for n in ["BDH_2026-12-10_T60_ENXUTO_20261210T220000Z.html", "BDH_2026-12-10_T60_INTEL_20261210T220000Z.html",
              "BDH_2026-12-10_T60_INTEL_20261210T230000Z.html"]:
        (tmp_path / n).write_text("x")
    assert motor.source_page(tmp_path, "2026-12-10", "T60", "20261210T220000Z").endswith("INTEL_20261210T220000Z.html")
    assert motor.source_page(tmp_path, "2026-12-10", "T60").endswith("INTEL_20261210T230000Z.html")
    assert motor.source_page(tmp_path, "2026-12-10", "T30") is None
