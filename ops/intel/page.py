"""BDH · Inteligência esportiva — aba "Inteligência" dentro da interface existente (ENXUTO), sem site novo (§19).

Lê o dossiê já calculado, compacta para a página e injeta painel + dados + script antes do rodapé do ENXUTO, gravando um
arquivo NOVO (BDH_<d>_<MODO>_INTEL_<stamp>.html). O ENXUTO original nunca é alterado. No T-15, que não tem ENXUTO próprio,
usa o último ENXUTO do dia como base.
"""
from __future__ import annotations

import base64
import glob
import gzip
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from history import ALL, clean
import book as BK
from pack import QUESTIONS

HERE = Path(__file__).resolve().parent
SP = ZoneInfo("America/Sao_Paulo")
MODE_LBL = dict(PRELIMINAR="Manhã", T60="T-60", T30="T-30", T15="T-15")
ROUTE_OLD = 'const id = ["geral","busca"].concat(D.multi?["multi"]:[]).includes(k) || D.games.some(g=>g.id===k) ? k : "geral";'
ROUTE_NEW = 'const id = ["geral","busca"].concat(D.multi?["multi"]:[]).includes(k) || D.games.some(g=>g.id===k) || document.getElementById("p-"+k) ? k : "geral";'
ANCHOR = '<section class="band"><div class="wrap"><footer'


def brt(iso):
    if not iso:
        return ""
    return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone(SP).strftime("%d/%m %Hh%M")


def tip(iso):
    return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone(SP).strftime("%Hh%M")


def compact_metric(x):
    cv = x["curve"]
    st = cv["steps"]
    # degraus visíveis: do primeiro com frequência < 100% ao primeiro com 0%, com folga de 2
    lo = max(0, next((i for i, s in enumerate(st) if (s["f"] or 0) < 1), 0) - 2)
    hi = min(len(st), next((i for i, s in enumerate(st) if (s["f"] or 0) == 0), len(st)) + 2)
    I_ = x["identity"]
    mk = dict(x.get("market") or {})
    if mk.get("available"):
        mk["capture_brt"] = brt(mk.get("capture_utc"))
        for z in mk.get("ladder", []):
            z["bo_brt"], z["bu_brt"] = brt(z.get("best_over_utc")), brt(z.get("best_under_utc"))
            z["ho_brt"], z["hu_brt"] = brt(z.get("hist_over_utc")), brt(z.get("hist_under_utc"))
        mk["sides"] = {s: {k: v for k, v in sv.items()} for s, sv in (mk.get("sides") or {}).items()}
    return dict(
        id=dict(w=I_["windows"], min=I_["minutes"], ms=I_["minutes_stability"], st=I_["starter_rate"], stn=I_["starter_n"], st5=I_["starter_l5"],
                vol=I_["volume"], tr=I_["trend"]["label"], trtxt=I_["trend"]["txt"], drv=I_["trend"]["driver"], mixed=I_["mixed_seasons"]),
        cv=dict(s=[[s["L"], s["n"], s["k"], s["k10"], s["n10"], s["k5"], s["n5"], s["lo"], s["hi"], s["mag_over"], s["mag_under"]] for s in st[lo:hi]],
                o=cv["over_level"], u=cv["under_level"], cz=cv["context_zone"], at=cv["atypical_from"], note=cv["note"]),
        lv=x["levels"], mx=[dict(t=r["title"], k=r["kind"], c=[[c["lab"], c["n"], c["band"], c["idx"], c["mean"]] for c in r["cells"]]) for r in x["matrix"]],
        ex=x["exceptions"], op=dict(sim=(x["opp"] or {}).get("similar"), h2h=(x["opp"] or {}).get("h2h")),
        re=x["reaction"], oo=x.get("opportunity"), rf={k: v for k, v in x["refs"].items() if k != "v71_p_at"}, th=x["thesis"], an=x["answers"],
        mk=mk, ai=x.get("ai"), aip=x.get("ai_prev"), td=x.get("today"), cb=bool(x.get("combo")), ag=x.get("agenda"))


def compact(doc, audit=None):
    from dossier import ABBR
    games = []
    TRI = doc.get("triage") or {}
    for gm in doc["games"]:
        ps = []
        for pl in gm["players"]:
            tri = {m: TRI.get(f"{doc['target_date']}|{gm['id']}|{pl['pid']}|{m}") for m in (pl.get("metrics") or {})}
            ps.append(dict(pid=pl["pid"], tid=pl["tid"], n=pl["n"], team=ABBR.get(pl["tid"], ""), status=pl.get("status"), lineup=pl.get("lineup"), cov=pl.get("coverage"),
                           pm=pl.get("proj_min"), e1=pl.get("e1_min"), proj=pl.get("projected"), log=pl.get("log"),
                           reg=pl.get("regime"), rv=pl.get("regime_view"), opps=pl.get("opps"), cdep=pl.get("combo_dep"), tri=tri, zn=pl.get("zonas"),
                           m={m: dict(compact_metric(pl["metrics"][m]), cf=BK.confirmation(pl["metrics"][m], pl), inv=BK.invalidation(pl["metrics"][m], pl))
                              for m in ALL if m in (pl.get("metrics") or {})}))
        # camadas da defesa adversária: iguais para todos os jogadores da equipe → uma vez por equipe e métrica
        dl = {}
        for pl in gm["players"]:
            for m, x in (pl.get("metrics") or {}).items():
                dl.setdefault(str(pl["tid"]), {}).setdefault(m, (x.get("opp") or {}).get("layers"))
        games.append(dict(id=gm["id"], an=gm["an"], hn=gm["hn"], home=str(gm["home"]), away=str(gm["away"]), tip=tip(gm["start_utc"]), started=gm["started"],
                          ctx=gm["context"], teams=gm["teams"], players=ps, dl=dl, cq=gm.get("contexto") or []))
    games.sort(key=lambda g: (g["tip"], g["id"]))
    logcols = next((pl["log"]["cols"] for gm in doc["games"] for pl in gm["players"] if pl.get("log")), [])
    meta = dict(date=doc["target_date"], mode=doc["mode"], mode_label=MODE_LBL.get(doc["mode"], doc["mode"]), frozen_brt=brt(doc.get("sport_frozen_utc")),
                kind=doc.get("kind"), protocol=doc["protocol"], params_hash=doc["params_hash"], sport_hash=doc.get("sport_hash"), sources=doc["sources"],
                market_info=doc.get("market_info"), coverage=doc.get("coverage"), page_utc=datetime.now(SP).isoformat(),
                page_brt=datetime.now(SP).strftime("%d/%m %Hh%M"), market_refreshed_brt=brt(doc.get("market_refreshed_utc")))
    return dict(meta=meta, games=games, logcols=logcols, q=QUESTIONS, audit=audit)


def block(doc, audit=None, open_tab=False):
    # dados comprimidos (gzip + base64): o navegador abre com DecompressionStream; a página fica ~8× menor
    raw = json.dumps(clean(compact(doc, audit)), ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
    data = base64.b64encode(gzip.compress(raw, 9)).decode("ascii")
    op = ' data-open="1"' if open_tab else ""
    css = (HERE / "tab.css").read_text(encoding="utf-8")
    js = (HERE / "tab.js").read_text(encoding="utf-8")
    return (f"<!-- BDH:INTEL inicio -->\n<style>{css}</style>\n<div class=\"pane\" id=\"p-intel\"><section class=\"band\"><div class=\"wrap\" id=\"intel\"></div></section></div>\n"
            f"<script type=\"text/plain\" id=\"bdh-intel\" data-enc=\"gzip-b64\"{op}>{data}</script>\n<script>{js}</script>\n<!-- BDH:INTEL fim -->\n")


def inject(html, doc, audit=None, open_tab=False):
    if "<!-- BDH:INTEL inicio -->" in html:
        a = html.index("<!-- BDH:INTEL inicio -->")
        b = html.index("<!-- BDH:INTEL fim -->") + len("<!-- BDH:INTEL fim -->\n")
        html = html[:a] + html[b:]
    html = html.replace(ROUTE_OLD, ROUTE_NEW)
    blk = block(doc, audit, open_tab)
    # o script do ENXUTO precisa enxergar o painel: o bloco entra antes do rodapé e o script da aba roda depois do da página
    if ANCHOR in html:
        i = html.index(ANCHOR)
        pane_end = blk.index("<script type=\"text/plain\"")
        html = html[:i] + blk[:pane_end] + html[i:]
        rest = blk[pane_end:]
        j = html.rfind("</body>")
        html = (html[:j] + rest + html[j:]) if j >= 0 else html + rest
    else:
        html += blk
    return html


def find_page(day_dir, target, mode, now=None):
    pats = [f"BDH_{target}_{mode}_ENXUTO_*.html"] + ([f"BDH_{target}_*_ENXUTO_*.html"] if mode == "T15" else [])
    for pat in pats:
        fs = sorted((f for f in glob.glob(str(Path(day_dir) / pat)) if "_RADAR_" not in f and "_PREVIA_" not in f and "_POSJOGO_" not in f),
                    key=lambda f: Path(f).stem.rsplit("_", 1)[-1])   # radar/prévia (ops/camadas.py) não são edição de decisão
        if now is not None:
            fs = [f for f in fs if Path(f).stem.rsplit("_", 1)[-1] <= now.strftime("%Y%m%dT%H%M%SZ")]
        if fs:
            return fs[-1]
    return None


def standalone(doc, audit=None):
    """Sem ENXUTO na edição: página mínima com o mesmo estilo da interface, só com a aba."""
    tpl = (HERE.parent / "ui" / "lean_tpl.html").read_text(encoding="utf-8")
    head = tpl[:tpl.index("</style>") + len("</style>")]
    body = "\n<nav class=\"tabs\" id=\"tabs\" aria-label=\"Guias\"><a href=\"#intel\" data-k=\"intel\" class=\"on\">Inteligência</a></nav>\n"
    html = head + body + "<section class=\"band\"><div class=\"wrap\"><footer>Camada de inteligência esportiva (experimental, opcional).</footer></div></section>\n<style>#p-intel{display:block}</style>"
    return inject(html, doc, audit)


def inject_file(src, doc, audit, out, open_tab=False):
    html = Path(src).read_text(encoding="utf-8") if src else None
    res = inject(html, doc, audit, open_tab) if html else standalone(doc, audit)
    out = Path(out)
    if out.exists():
        raise SystemExit(f"{out} já existe; nada foi sobrescrito")
    out.write_text(res, encoding="utf-8")
    return out
