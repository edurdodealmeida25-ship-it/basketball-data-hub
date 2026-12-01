"""Monta a interface v2 do BDH: um único HTML autocontido (offline, sem dependências externas).

Uso:
  python -m ops.ui.build --report <BDH_..._CONFRONTO_*.html> [--audit <AUDITORIA_*.html>] --out <saida.html> [--cmp cmp.json]

Os dados vêm do relatório já publicado (adaptador ops/ui/legacy_parse.py) e entram comprimidos
(gzip + base64) num <script type="application/json">; o navegador descompacta e renderiza
só a vista aberta. Nada de V3/V7.1, critérios de seleção ou auditoria é recalculado.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import json
import re
from datetime import datetime, timedelta
from pathlib import Path

from .legacy_parse import parse_audit, parse_report

HERE = Path(__file__).parent

ICONS = {
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.8-3.6 3.4-5.5 6.5-5.5s5.7 1.9 6.5 5.5"/><path d="M16 4.8a3.3 3.3 0 0 1 0 6.4M18 14.8c1.9.7 3.1 2.4 3.5 5.2"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="m20 20-4.2-4.2"/>',
    "check": '<path d="M4 12.5 9 17.5 20 6.5"/>',
    "book": '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5"/>',
    "pulse": '<path d="M3 12h4l2.5-6 5 12 2.5-6h4"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "theme": '<circle cx="12" cy="12" r="8"/><path d="M12 4v16a8 8 0 0 0 0-16z" fill="currentColor"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "down": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "eq": '<path d="M5 9h14M5 15h14"/>',
    "alert": '<path d="M12 4 2.8 20h18.4z"/><path d="M12 10v4.5M12 17.5v.01"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>',
    "star": '<path d="m12 3.5 2.6 5.3 5.9.9-4.25 4.1 1 5.85L12 16.9l-5.25 2.75 1-5.85L3.5 9.7l5.9-.9z"/>',
    "chev": '<path d="m9 6 6 6-6 6"/>',
}


def meta_from(rep: dict, src: str) -> dict:
    m = rep["meta"]
    date = re.search(r"(\d{2})/(\d{2})/(\d{4})", rep["h1"])
    date_br = date.group(0) if date else ""
    gen = re.search(r"gerada às (\d{2}h\d{2})", m)
    base = re.search(r"base até (\d{4})-(\d{2})-(\d{2})", m)
    out = re.search(r"(\d+) fora no boletim", m)
    kind = "Prévia de validação" if "Prévia" in rep["h1"] or "validação" in rep["h1"] else rep["h1"].split("–")[1].strip() if "–" in rep["h1"] else "Relatório"
    blob = json.dumps(rep["games"][0]["sections"].get("I. Rastreabilidade", []) if rep["games"] else [], ensure_ascii=False)
    bul = re.search(r"Boletim oficial publicado às (\d{2}h\d{2})", blob)
    reg = re.search(r"registro (\w+)", blob)
    eng = re.search(r"motor congelado <code>(\w+)</code>", blob)
    slots = {}
    for g in rep["games"]:
        slots.setdefault(g["tip"], []).append(f'{g["away"]} @ {g["home"]}')
    sl = []
    for tip, gs in slots.items():
        t = datetime.strptime(tip, "%Hh%M") - timedelta(minutes=60)
        sl.append({"tip": tip, "games": ", ".join(gs), "t60": "até " + t.strftime("%Hh%M")})
    band = rep["band"]
    # próxima etapa conforme a edição: manhã/prévia → T-60; T-60 → T-30; T-30 → T-15
    step, mins = ("T-60", 60)
    if "T-60" in kind or "T60" in kind:
        step, mins = ("T-30", 30)
    elif "T-30" in kind or "T30" in kind:
        step, mins = ("T-15", 15)
    nxt = ""
    if slots:
        t0 = datetime.strptime(next(iter(slots)), "%Hh%M") - timedelta(minutes=mins)
        nxt = f"{step} · {t0:%Hh%M}"
    prelim = step == "T-60"
    return {
        "date_br": date_br,
        "kind": kind,
        "generated": f"{date_br[:5]} {gen.group(1)}" if gen else "",
        "generated_time": gen.group(1) if gen else "",
        "base_br": f"{base.group(3)}/{base.group(2)}/{base.group(1)}" if base else "",
        "bulletin": f"{bul.group(1)} (Brasília)" if bul else "—",
        "out_bulletin": out.group(1) if out else "—",
        "registry": reg.group(1) if reg else "",
        "engine": eng.group(1)[:7] if eng else "c75efdd",
        "source": src,
        "slots": sl,
        "next": nxt,
        "band": band,
        "band_short": "Não substitui o T-60 completo de cada jogo; odds das casas só entram no T-60." if prelim else "",
    }


def build(report: str, audit: str | None, out: str, cmp: dict | None = None) -> dict:
    rep = parse_report(Path(report).read_text(encoding="utf-8"))
    if audit:
        rep["audit"] = parse_audit(Path(audit).read_text(encoding="utf-8"))
    rep["meta"] = meta_from(rep, Path(report).name) | {"cmp": cmp or {}}
    # o meta original (string) fica preservado
    raw = json.dumps(rep, ensure_ascii=False, separators=(",", ":")).encode()
    b64 = base64.b64encode(gzip.compress(raw, 9)).decode()
    css = (HERE / "app.css").read_text(encoding="utf-8")
    js = (HERE / "app.js").read_text(encoding="utf-8")
    sprite = "".join(f'<symbol id="i-{k}" viewBox="0 0 24 24">{v}</symbol>' for k, v in ICONS.items())
    M = rep["meta"]
    html = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="claude:viewport-fit-sides" content="cover"><title>BDH · Rodada {M['date_br']}</title><style>{css}</style></head><body>
<svg width="0" height="0" style="position:absolute" aria-hidden="true">{sprite}</svg>
<a class="skip" href="#main">Pular para o conteúdo</a>
<header class="top"><div class="top-in">
<button class="ibtn menu-btn" id="menu" type="button" aria-label="Abrir menu" aria-expanded="false" aria-controls="side"><svg class="ic"><use href="#i-menu"/></svg></button>
<a class="brand" href="#visao"><span class="logo">BDH</span><span><b>Basketball Data Hub</b><small>Inteligência estatística · NBA</small></span></a>
<div class="hmeta" id="hmeta"></div><span class="sp"></span>
<button class="ibtn" id="theme" type="button" aria-label="Alternar tema claro/escuro"><svg class="ic"><use href="#i-theme"/></svg></button>
</div><div class="mmeta" id="mmeta"></div></header>
<div class="scrim" id="scrim"></div>
<div class="shell"><aside class="side" id="side" aria-label="Navegação"></aside><main id="main" tabindex="-1"><div class="loading">Carregando a rodada…</div></main></div>
<script type="application/json" id="bdh-data" data-enc="gzip">{b64}</script>
<script>{js}</script></body></html>"""
    Path(out).write_text(html, encoding="utf-8")
    return {"bytes": len(html.encode()), "json_raw": len(raw), "json_gz_b64": len(b64)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--audit")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cmp")
    a = ap.parse_args()
    print(build(a.report, a.audit, a.out, json.loads(Path(a.cmp).read_text()) if a.cmp else None))
