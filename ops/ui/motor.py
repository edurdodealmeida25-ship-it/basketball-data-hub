"""Relatório único do Motor BDH (Eduardo, 09/12/2026).

Uma página por edição: BDH_<d>_<MODO>_MOTOR_<stamp>.html. Parte da página mais completa que a edição já gravou
(INTEL = relatório enxuto + análise detalhada; sem ela, o ENXUTO) e:
  - organiza a guia de cada jogo em 10 seções (contexto, identidade, interação, roteiro, minutos/oportunidades,
    projeções/probabilidades, mercado, oportunidades, fundamentação, riscos);
  - padroniza a nomenclatura exibida ("Motor BDH"; nomes técnicos só nos arquivos e na documentação);
  - tira da página os campos de experimentos temporários (minutos da sombra de titulares);
  - rotula a chance como não validada.
Não recalcula nada: seleções, projeções, chances, odds e stakes passam sem alteração (teste em ops/tests/test_motor_report.py).

Uso: python ops_src/ops/ui/motor.py --day-dir records/reports/<d> --target <d> --mode T60 [--stamp <stamp>]
"""
from __future__ import annotations

import argparse
import base64
import glob
import gzip
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
D_OLD = "{\nconst D = "
D_NEW = "{\nconst D = window.BDH_D = "
INTEL_RX = re.compile(r'(<script type="text/plain" id="bdh-intel" data-enc="gzip-b64"[^>]*>)([^<]+)(</script>)')
EXPERIMENTAL_PLAYER_KEYS = ("e1",)   # experimento temporário (titulares/promovidos): fica fora do relatório operacional


def _scrub_intel(html: str) -> str:
    m = INTEL_RX.search(html)
    if not m:
        return html
    doc = json.loads(gzip.decompress(base64.b64decode(m.group(2))))
    for g in doc.get("games", []):
        for p in g.get("players", []):
            for k in EXPERIMENTAL_PLAYER_KEYS:
                p.pop(k, None)
    data = base64.b64encode(gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9)).decode("ascii")
    return html[:m.start(2)] + data + html[m.end(2):]


def build(html: str) -> str:
    if D_OLD in html:   # sem ENXUTO (T-15): só a análise detalhada, sem guias por jogo
        html = html.replace(D_OLD, D_NEW, 1)
    html = _scrub_intel(html)
    html = re.sub(r"<title>[^<]*</title>", "<title>Motor BDH</title>", html, count=1)
    css = (HERE / "motor.css").read_text(encoding="utf-8")
    js = (HERE / "motor.js").read_text(encoding="utf-8")
    blk = f"<!-- BDH:MOTOR inicio -->\n<style>{css}</style>\n<script>{js}</script>\n<!-- BDH:MOTOR fim -->\n"
    j = html.rfind("</body>")
    return html[:j] + blk + html[j:] if j >= 0 else html + blk


def source_page(day_dir, target, mode, stamp=None):
    """A página da edição: INTEL (mais completa) ou, na falta dela, o ENXUTO. Com stamp, a da mesma execução."""
    for kind in ("INTEL", "ENXUTO"):
        fs = sorted(glob.glob(str(Path(day_dir) / f"BDH_{target}_{mode}_{kind}_*.html")), key=lambda f: Path(f).stem.rsplit("_", 1)[-1])
        if stamp:
            fs = [f for f in fs if Path(f).stem.rsplit("_", 1)[-1] == stamp] or fs
        if fs:
            return fs[-1]
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--day-dir", required=True); ap.add_argument("--target", required=True); ap.add_argument("--mode", required=True)
    ap.add_argument("--stamp"); ap.add_argument("--src", help="página de origem (padrão: INTEL ou ENXUTO mais recente da edição)")
    z = ap.parse_args(argv)
    src = z.src or source_page(z.day_dir, z.target, z.mode, z.stamp)
    if not src:
        print(json.dumps(dict(motor=None, motivo="edição sem INTEL nem ENXUTO"))); return None
    stamp = Path(src).stem.rsplit("_", 1)[-1]
    out = Path(z.day_dir) / f"BDH_{z.target}_{z.mode}_MOTOR_{stamp}.html"
    out.write_text(build(Path(src).read_text(encoding="utf-8")), encoding="utf-8")
    print(json.dumps(dict(motor=str(out), origem=Path(src).name)))
    return out


if __name__ == "__main__":
    main()
