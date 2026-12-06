"""Adaptador: página CONFRONTO/PRÉVIA atual (HTML) -> dados estruturados (JSON) para a interface v2.

Só leitura. Não recalcula nada: todo número vem do HTML já publicado pelos geradores
(ops/matchup_report.py, matchup_decision.py, matchup_detail.py, potential.py). Nenhum
modelo (V3, V7.1), critério de seleção ou regra de auditoria é tocado aqui.

Blocos sem extrator específico viram uma árvore genérica (título, parágrafo, lista,
tabela, grupo), para que nenhum dado se perca na migração.
"""
from __future__ import annotations

import json
import re

from bs4 import BeautifulSoup, Comment, NavigableString, Tag

EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF️‍⭐⏰-⏿]"
)
KEEP_CLASSES = {"g", "r", "mu", "warnc", "n", "bad", "ok", "tag", "chip", "lm"}


def num(x):
    """'1.234,5' / '12,7' / '+3,1' / '107%' -> float (ou None)."""
    if x is None:
        return None
    t = str(x).strip().replace("−", "-").replace("%", "").replace("′", "")
    t = t.replace(".", "").replace(",", ".") if "," in t else t
    try:
        return float(t)
    except ValueError:
        return None


def txt(el):
    if el is None:
        return ""
    s = el.get_text(" ", strip=True) if isinstance(el, Tag) else str(el)
    s = EMOJI.sub("", s)
    return re.sub(r"\s+", " ", s).strip()


def clean_inline(el) -> str:
    """HTML interno limpo: sem estilos, sem emojis, sem marcadores; badges de time -> <span class=tm>."""
    if isinstance(el, NavigableString):
        return EMOJI.sub("", str(el)).replace("<", "&lt;")
    frag = BeautifulSoup(str(el), "html.parser")
    root = frag.find()
    for c in frag.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    for sp in frag.find_all("span", class_="b"):
        sp.attrs = {"class": ["tm"]}
    for t in frag.find_all(True):
        if t.name in ("script", "style"):
            t.decompose()
            continue
        cls = [c for c in (t.get("class") or []) if c in KEEP_CLASSES or c.startswith("pc") or c == "tm"]
        keep = {}
        if cls:
            keep["class"] = cls
        if t.name == "a" and t.get("href", "").startswith("http"):
            keep["href"] = t["href"]
        if t.get("title"):
            keep["title"] = t["title"]
        if t.get("colspan"):
            keep["colspan"] = t["colspan"]
        t.attrs = keep
    inner = "".join(str(c) for c in root.contents) if root is not None else str(frag)
    inner = EMOJI.sub("", inner)
    return re.sub(r"\s+", " ", inner).strip()


# ---------------------------------------------------------------- árvore genérica
def table_json(tb: Tag):
    head, rows = [], []
    marks = {}
    thead = tb.find("thead")
    trs = tb.find_all("tr")
    for tr in trs:
        cells = tr.find_all(["td", "th"], recursive=False)
        is_head = (thead is not None and tr.find_parent("thead") is thead) or (
            not rows and not head and cells and all(c.name == "th" for c in cells)
        )
        row = []
        for c in cells:
            h = clean_inline(c)
            cell = {"h": h}
            if c.get("colspan"):
                cell["span"] = int(c["colspan"])
            if c.get("data-v"):
                cell["v"] = float(c["data-v"])
            row.append(cell if len(cell) > 1 else h)
            if "n" in (c.get("class") or []):
                marks.setdefault(len(row) - 1, 0)
                marks[len(row) - 1] += 1
        (head if is_head else rows).append(row)
    # colunas numéricas: marcadas com .n, ou quase todas as células parecem número
    ncol = max([len(r) for r in head + rows] or [0])
    numc = []
    for j in range(ncol):
        vals = [r[j] for r in rows if j < len(r)]
        marked = marks.get(j, 0) - sum(1 for r in head if j < len(r))
        looks = sum(
            1
            for v in vals
            if re.fullmatch(r"[\s+\-−]*[\d.,]+\s*(%|′)?(\s*\(\d+º\))?|—|[\d,]+[–-][\d,]+", re.sub("<[^>]+>", "", v if isinstance(v, str) else v["h"]))
        )
        numc.append(1 if vals and (marked * 2 >= len(vals) or looks * 10 >= len(vals) * 8) and j > 0 else 0)
    out = {"t": "tb", "hd": head, "rows": rows, "num": numc}
    if "sort" in (tb.get("class") or []):
        out["sort"] = 1
    return out


def blocks(container: Tag):
    out = []
    for ch in container.children:
        if isinstance(ch, Comment):
            continue
        if isinstance(ch, NavigableString):
            t = EMOJI.sub("", str(ch)).strip()
            if t:
                out.append({"t": "p", "h": t})
            continue
        if not isinstance(ch, Tag):
            continue
        n, cls = ch.name, ch.get("class") or []
        if n in ("h2", "h3", "h4"):
            out.append({"t": "h", "l": int(n[1]), "x": txt(ch)})
        elif n == "p":
            h = clean_inline(ch)
            if h:
                out.append({"t": "p", "h": h, **({"mu": 1} if "mu" in cls else {})})
        elif n in ("ul", "ol"):
            out.append({"t": "ul", "i": [clean_inline(li) for li in ch.find_all("li", recursive=False)], **({"mu": 1} if "mu" in cls else {})})
        elif n == "table":
            out.append(table_json(ch))
        elif n == "details":
            sm = ch.find("summary", recursive=False)
            body = BeautifulSoup("<div></div>", "html.parser").div
            for c in list(ch.children):
                if c is not sm:
                    body.append(c.extract() if isinstance(c, Tag) else NavigableString(str(c)))
            out.append({"t": "d", "s": clean_inline(sm) if sm else "", "c": blocks(body)})
        elif n == "div" and ("tw" in cls or "ptw" in cls or "tw2" in cls) and ch.find("table"):
            for tb in ch.find_all("table", recursive=False) or [ch.find("table")]:
                b = table_json(tb)
                if ch.get("data-m"):
                    b["m"] = ch["data-m"]
                out.append(b)
        elif n == "div" and "mt" in cls:
            continue  # seletor de métrica antigo: recriado pela interface
        elif n == "div" and ("card" in cls or "dg" in cls):
            out.append({"t": "card", "c": blocks(ch)})
        elif n == "div" and ("grey" in cls or "warn" in cls or "band" in cls):
            out.append({"t": "p", "h": clean_inline(ch), "mu": 1 if "grey" in cls else 0, **({"warn": 1} if "warn" in cls else {})})
        elif n in ("div", "span", "section") and ch.find(["table", "details", "p", "ul", "h3", "h4", "div"]):
            out.extend(blocks(ch))
        else:
            h = clean_inline(ch)
            if h:
                out.append({"t": "p", "h": h})
    return out


# ---------------------------------------------------------------- extratores específicos
def minutes(t):
    """'17′ ?' (atuação atípica marcada) -> 17.0; o marcador não pode apagar o número."""
    m = re.search(r"\d+(?:[.,]\d+)?", str(t or ""))
    return num(m.group(0)) if m else None


def parse_seq(div: Tag):
    out = []
    for sp in div.find_all("span", recursive=False):
        sm = [txt(x) for x in sp.find_all("small")]
        b = sp.find("b")
        out.append(
            {
                "v": num(txt(b)) if b else None,
                "o": sm[0] if sm else "",
                "min": minutes(sm[1]) if len(sm) > 1 else None,
                "hit": "h" in (sp.get("class") or []),
                "low": bool(sp.find(class_="lm")) or "lm" in str(sp),
                "x": txt(sp.find("i")) if sp.find("i") else "",
            }
        )
    return out


# número no formato brasileiro sem engolir a vírgula que separa itens ("12,7, mediana" -> "12,7")
_N = r"(\d+(?:,\d+)?)"
GREY_RX = {
    "l5": r"últimas 5 atuações " + _N,
    "season": r"temp\. " + _N,
    "min_season": r"min " + _N + r" →",
    "min_l5": r"min \d+(?:,\d+)? → " + _N,          # minutos no L5 (não é o esperado)
    "v3": r"V3 " + _N,
    "v71_mean": r"V7\.1 média " + _N,
    "v71_med": r"mediana " + _N,
    "p10": r"\[" + _N + r"–",
    "p90": r"–" + _N + r"\]",
    "played": r"jogou (\d+ dos últimos \d+)",
}
METRIC_WORD = {"pontos": "pts", "rebotes": "reb", "assistências": "ast", "cestas de 3": "fg3m"}


def parse_pick(pk: Tag):
    top = pk.find("div", class_="top")
    left = top.find("div")
    first = left.find("div")
    name = txt(first.find("b"))
    star = "⭐" in first.get_text()
    team = txt(first.find("span", class_="b"))
    vs = txt(first.find("span", class_="mu"))  # 'vs CLE · C'
    m = re.match(r"vs (\w+)(?: · (\w+))?", vs)
    line_txt = txt(left.find("div", class_="ln"))
    od = left.find("div", class_="od")
    book = ""
    if od:
        raw = str(od)
        mb = re.search(r"<!--BDH:BOOK (\{.*?\})-->(.*?)<!--/BDH:BOOK-->", raw, re.S)
        if mb:
            book = txt(BeautifulSoup(mb.group(2), "html.parser"))
    other = ""
    for d in left.find_all("div", recursive=False):
        if "Outras linhas" in d.get_text():
            other = txt(d).replace("Outras linhas:", "").strip()
    odd = txt(od.find("b")) if od else ""
    prob = re.search(r"probabilidade experimental (\d+)%", od.get_text()) if od else None
    pj = top.find("div", class_="pj")
    pjt = pj.get_text(" ", strip=True)
    side = "Under" if line_txt.startswith("Menos") else "Over"
    ml = re.match(r"(Mais|Menos) de ([\d,]+) (.+)", line_txt)
    metric = METRIC_WORD.get(ml.group(3), ml.group(3)) if ml else ""
    seqs = pk.find_all("div", class_="seq", recursive=False)
    labels = [txt(d) for d in pk.find_all("div", class_="mu", recursive=False)]
    h2h_label = next((l for l in labels if l.startswith("Contra")), "")
    det = pk.find("details", recursive=False)
    card = det.find("div", class_="card") if det else None
    tags, chips, grey, porque, signals = [], [], "", "", []
    lines_model = ""
    if card:
        tags = [txt(t) for t in card.find_all("span", class_="tag")]
        chips = [txt(t) for t in card.find_all("span", class_="chip")]
        greys = card.find_all("div", class_="grey")
        grey = txt(greys[0]) if greys else ""
        porque = txt(greys[1]).replace("Por quê:", "").strip() if len(greys) > 1 else ""
        b = card.find("b", string=re.compile("Linhas de referência"))
        if b:
            seg = []
            for sib in b.next_siblings:
                if isinstance(sib, Tag) and sib.name == "div":
                    break
                seg.append(str(sib))
            lines_model = txt(BeautifulSoup("".join(seg), "html.parser")).lstrip(": ").strip()
        tb = card.find("table")
        if tb:
            signals = [[txt(td) for td in tr.find_all("td")] for tr in tb.find_all("tr")]
    stats = {}
    for k, rx in GREY_RX.items():
        mm = re.search(rx, grey)
        if mm:
            stats[k] = mm.group(1) if k == "played" else num(mm.group(1))
    l10 = parse_seq(seqs[0]) if seqs else []
    vals = [x["v"] for x in l10 if x["v"] is not None]
    if vals:
        stats["l10"] = round(sum(vals) / len(vals), 1)
    mp = re.search(r"Projeção(?: V3)? ([\d,]+)", pjt)
    mmed = re.search(r"mediana V7\.1 ([\d,]+)", pjt)
    mmin = re.search(r"~(\d+) min", pjt)
    return {
        "name": name,
        "star": star,
        "team": team,
        "opp": m.group(1) if m else "",
        "pos": (m.group(2) or "") if m else "",
        "side": side,
        "line": num(ml.group(2)) if ml else None,
        "metric": metric,
        "line_txt": line_txt,
        "odd": odd,
        "prob": int(prob.group(1)) if prob else None,
        "other": other,
        "book": book,
        "proj_v3": num(mp.group(1)) if mp else None,
        "v71_med_round": num(mmed.group(1)) if mmed else None,
        "min_exp": num(mmin.group(1)) if mmin else None,
        "l10": l10,
        "h2h_label": h2h_label,
        "h2h": parse_seq(seqs[1]) if len(seqs) > 1 else [],
        "why": [clean_inline(li) for li in pk.find("ul", class_="why").find_all("li")] if pk.find("ul", class_="why") else [],
        "tags": tags,
        "chips": chips,
        "grey": grey,
        "porque": porque,
        "lines_model": lines_model,
        "signals": signals,
        "stats": stats,
    }


def parse_vd(td: Tag):
    return "".join(("V" if "w" in (i.get("class") or []) else "D") for i in td.find_all("i"))


def parse_header(dg: Tag):
    teams = []
    tb = dg.find("table")
    for tr in tb.find("tbody").find_all("tr"):
        tds = tr.find_all("td")
        rec = txt(tds[1].find("b"))
        rank = txt(tds[1].find("span", class_="mu"))
        teams.append(
            {
                "ab": txt(tds[0].find("span", class_="b")),
                "color": re.search(r"background:(#[0-9A-Fa-f]{6})", str(tds[0])).group(1),
                "venue": txt(tds[0].find("span", class_="mu")),
                "record": rec,
                "rank": rank,
                "last5": parse_vd(tds[2]),
                "streak": txt(tds[2].find("span", class_="mu")),
            }
        )
    godds, h2h, absences, ctx = "", [], {}, []
    for p in dg.find_all("p", recursive=False):
        raw = str(p)
        t = p.get_text("\n", strip=False)
        if "BDH:GODDS" in raw:
            mg = re.search(r"<!--BDH:GODDS (\{.*?\})-->(.*?)<!--/BDH:GODDS-->", raw, re.S)
            godds = txt(BeautifulSoup(mg.group(2), "html.parser")) if mg else txt(p)
        elif "confrontos diretos" in t:
            parts = re.split(r"<br\s*/?>", raw)[1:]
            h2h = [txt(BeautifulSoup(x, "html.parser")) for x in parts if txt(BeautifulSoup(x, "html.parser"))]
        elif "Desfalques" in t:
            parts = re.split(r"<br\s*/?>", raw)[1:]
            for x in parts:
                sx = BeautifulSoup(x, "html.parser")
                b = sx.find("b")
                if b:
                    ab = txt(b)
                    b.extract()
                    absences[ab] = txt(sx)
    ul = dg.find("ul", class_="ctx")
    if ul:
        ctx = [clean_inline(li) for li in ul.find_all("li")]
    return {"teams": teams, "godds": godds, "h2h": h2h, "absences": absences, "ctx": ctx}


def parse_potential(det: Tag):
    sm = det.find("summary", recursive=False)
    classes = txt(sm.find("span")) if sm and sm.find("span") else ""
    main = det.find("table", class_="pt")
    rows = []
    hdr = [txt(th) for th in main.find("tr").find_all("th")]
    for tr in main.find_all("tr")[1:]:
        tds = tr.find_all("td")
        pc = tds[0].find("span", class_=re.compile("pc"))
        label = txt(tds[0]).replace(txt(pc), "").strip() if pc else txt(tds[0])
        tot = tds[3]
        rng = txt(tot.find("span", class_="mu")) if tot.find("span", class_="mu") else ""
        rows.append(
            {
                "ind": label,
                "cls": txt(pc) if pc else "",
                "ck": [c for c in pc.get("class", []) if c.startswith("pc-")][0][3:] if pc else "",
                "a": txt(tds[1]),
                "h": txt(tds[2]),
                "tot": txt(tot.find("b")) if tot.find("b") else txt(tot),
                "rng": rng,
                "lg": txt(tds[4]),
            }
        )
    notes, rest = [], []
    started = False
    for ch in list(det.children):
        if ch is sm or (isinstance(ch, Tag) and "ptw" in (ch.get("class") or []) and not started):
            started = True
            continue
        if isinstance(ch, Tag) and ch.name == "p":
            notes.append(clean_inline(ch))
        elif isinstance(ch, Tag) and ch.name in ("ul", "ol"):
            notes.append("<ul class='cl'>" + "".join(f"<li>{clean_inline(li)}</li>" for li in ch.find_all("li", recursive=False)) + "</ul>")
        elif isinstance(ch, Tag) and ch.name == "details":
            holder = BeautifulSoup("<div></div>", "html.parser").div
            holder.append(ch.extract())
            rest.extend(blocks(holder))
    return {"summary": classes, "hdr": hdr, "rows": rows, "notes": notes, "more": rest}


def parse_l10_table(tb: Tag):
    out = []
    for tr in tb.find("tbody").find_all("tr"):
        tds = [txt(td) for td in tr.find_all("td")]
        if len(tds) < 7:
            continue
        mm = re.match(r"(\d+) / (\d+) / (\d+) / (\d+)", tds[3])
        out.append(
            {
                "d": tds[0],
                "o": tds[1],
                "min": num(tds[2]),
                "pts": int(mm.group(1)) if mm else None,
                "reb": int(mm.group(2)) if mm else None,
                "ast": int(mm.group(3)) if mm else None,
                "fg3m": int(mm.group(4)) if mm else None,
                "vol": tds[4],
                "ts": tds[5],
                "ctx": tds[6],
                "dnp": "" if mm else tds[3],
            }
        )
    return out


def parse_game(sec: Tag):
    gid = sec["id"]
    gh = sec.find("div", class_="gh")
    abs_ = [txt(s) for s in gh.find_all("span", class_="b")]
    tip = txt(gh).split()[-1]
    dg = sec.find("div", class_="dg", recursive=False)
    head = parse_header(dg)
    pot = sec.find("details", class_="pot")
    potential = parse_potential(pot) if pot else None
    picks = [parse_pick(p) for p in sec.find_all("div", class_=re.compile(r"^pick"), recursive=False)]
    full = sec.find("details", class_="full")
    secs, cur = {}, None
    fichas, hist, proj, classes, conv_cards = {}, {}, {}, {}, []
    if full:
        sm = full.find("summary", recursive=False)
        if sm:
            sm.extract()
        groups = {}
        for ch in list(full.children):
            if isinstance(ch, Tag) and ch.name == "h3":
                cur = txt(ch)
                groups[cur] = []
                continue
            if cur is not None:
                groups[cur].append(ch)
        for title, nodes in groups.items():
            letter = title[0]
            holder = BeautifulSoup("<div></div>", "html.parser").div
            for nd in nodes:
                holder.append(nd.extract() if isinstance(nd, Tag) else NavigableString(str(nd)))
            if letter == "E":
                # fichas por jogador
                for d in holder.find_all("details", recursive=False):
                    s = txt(d.find("summary"))
                    mf = re.match(r"(.+?) \((\w+)\) · ([\d,]+) min", s)
                    if mf:
                        h4s = d.find_all("h4")
                        l10 = []
                        for h in h4s:
                            if "Últimos 10" in txt(h):
                                tbl = h.find_next("table")
                                l10 = parse_l10_table(tbl)
                                h.find_next("div", class_="tw").extract()
                                h.extract()
                        fichas[mf.group(1)] = {"team": mf.group(2), "min": num(mf.group(3)), "l10": l10, "blocks": blocks(_wrap(d, skip_summary=True))}
                        d.extract()
                    elif re.match(r".+\(\d+\)$", s):
                        cname = re.sub(r"\s*\(\d+\)$", "", s)
                        items = []
                        for li in d.find_all("li"):
                            t = txt(li)
                            mi = re.match(r"(.+?) \((\w+)\) · (pontos|rebotes|assistências|cestas de 3): (alta|baixa|estabilidade|[\wçã ]+?) — (.*)", t)
                            flags = [txt(w) for w in li.find_all("span", class_="warnc")]
                            if mi:
                                body = mi.group(5)
                                for f in flags:
                                    body = body.replace(f, "").strip()
                                items.append({"name": mi.group(1), "team": mi.group(2), "metric": METRIC_WORD[mi.group(3)], "dir": mi.group(4), "x": body, "flags": flags})
                        classes[cname] = items
                        d.extract()
                for c in holder.find_all("div", class_="card", recursive=False):
                    conv_cards.append(blocks(_wrap(c)))
                    c.extract()
                secs[title] = blocks(holder)
            elif letter == "F":
                for d in holder.find_all("details", recursive=False):
                    s = txt(d.find("summary"))
                    mf = re.match(r"(.+?) \((\w+)\)", s)
                    if not mf:
                        continue
                    h2h, h2h_note = [], ""
                    h4 = d.find("h4")
                    if h4 and txt(h4).startswith("Contra"):
                        tbl = h4.find_next("table")
                        hd = [txt(th) for th in tbl.find_all("th")]
                        for tr in tbl.find("tbody").find_all("tr"):
                            row = dict(zip(hd, [txt(td) for td in tr.find_all("td")]))
                            h2h.append(row)
                        h4.find_next("div", class_="tw").extract()
                        nxt = h4.find_next_sibling("p")
                        if nxt is not None and "Composição do adversário" in nxt.get_text():
                            h2h_note = txt(nxt)
                            nxt.extract()
                        h4.extract()
                    hist[mf.group(1)] = {"team": mf.group(2), "h2h": h2h, "note": h2h_note, "blocks": blocks(_wrap(d, skip_summary=True))}
                    d.extract()
                secs[title] = blocks(holder)
            elif letter == "G":
                for tw in holder.find_all("div", class_="tw", recursive=False):
                    if tw.get("data-m"):
                        tb = tw.find("table")
                        hd = [txt(th) for th in tb.find("thead").find_all("th")]
                        rows = []
                        for tr in tb.find("tbody").find_all("tr"):
                            cells = []
                            for td in tr.find_all("td"):
                                cells.append({"t": txt(td), **({"v": round(float(td["data-v"]), 3)} if td.get("data-v") else {})})
                            rows.append(cells)
                        proj[tw["data-m"]] = {"hd": hd, "rows": rows}
                        tw.extract()
                secs[title] = blocks(holder)
            else:
                secs[title] = blocks(holder)
    return {
        "id": gid,
        "away": abs_[0],
        "home": abs_[1],
        "tip": tip,
        "head": head,
        "potential": potential,
        "picks": picks,
        "sections": secs,
        "fichas": fichas,
        "hist": hist,
        "proj": proj,
        "classes": classes,
        "conv": conv_cards,
    }


def _wrap(tag: Tag, skip_summary=False):
    holder = BeautifulSoup("<div></div>", "html.parser").div
    for c in list(tag.children):
        if skip_summary and isinstance(c, Tag) and c.name == "summary":
            continue
        holder.append(c.extract() if isinstance(c, Tag) else NavigableString(str(c)))
    return holder


def parse_report(html: str):
    soup = BeautifulSoup(html, "lxml")
    title = txt(soup.find("title"))
    wrap = soup.find("div", class_="wrap")
    h1 = txt(wrap.find("h1"))
    band = txt(wrap.find("div", class_="band"))
    meta = txt(wrap.find("div", class_="mu", recursive=False))
    howto = [clean_inline(li) for li in wrap.find("details", recursive=False).find_all("li")]
    # busca: dados embutidos
    search = []
    for sc in soup.find_all("script"):
        s = sc.string or ""
        if s.startswith("(function(){var D="):
            search, _ = json.JSONDecoder().raw_decode(s[len("(function(){var D="):])
    tabs = soup.find_all("section", class_="tab")
    # abas de jogo têm cabeçalho div.gh; as demais (ex.: "casas" no T-60/T-30) viram páginas genéricas
    games = [parse_game(sec) for sec in tabs if sec["id"] not in ("resumo", "busca") and sec.find("div", class_="gh")]
    extras = []
    for sec in tabs:
        if sec["id"] in ("resumo", "busca") or sec.find("div", class_="gh"):
            continue
        btn = soup.select_one(f'#tabs button[data-t="{sec["id"]}"]')
        title = "Casas × modelo" if sec["id"] == "casas" else (txt(btn) if btn else sec["id"].replace("-", " ").capitalize())
        extras.append({"id": sec["id"], "title": title, "blocks": blocks(sec)})
    # resumo: o que vem antes dos indicadores (validação T-30, ajustes) e os detalhes da rodada (classes, alterações, entrega, método)
    pre, rnd = [], []
    res = soup.find("section", id="resumo")
    if res is not None:
        holder = BeautifulSoup("<div></div>", "lxml").div
        for ch in list(res.children):
            if isinstance(ch, Tag) and ("kpis" in (ch.get("class") or []) or "dg" in (ch.get("class") or [])):
                break
            holder.append(ch.extract() if isinstance(ch, Tag) else NavigableString(str(ch)))
        pre = blocks(holder)
        full = res.find("details", class_="full")
        if full is not None:
            sm = full.find("summary", recursive=False)
            if sm:
                sm.extract()
            rnd = blocks(full)
    foot = wrap.find("footer")
    return {
        "title": title,
        "h1": h1,
        "band": band,
        "meta": meta,
        "howto": howto,
        "search": search,
        "games": games,
        "extras": extras,
        "pre": pre,
        "round": rnd,
        "footer": clean_inline(foot) if foot else "",
    }


# ---------------------------------------------------------------- auditoria
def parse_audit(html: str):
    soup = BeautifulSoup(html, "lxml")
    wrap = soup.find("div", class_="wrap")
    out = {"h1": txt(wrap.find("h1")), "meta": txt(wrap.find("div", class_="mu")), "kpis": [], "band": "", "sections": []}
    k = wrap.find("div", class_="kpis")
    if k is not None:   # rodada sem seleção com preço real: a auditoria não tem bloco de KPIs
        out["kpis"] = [[txt(d.find("b")), txt(d).replace(txt(d.find("b")), "", 1).strip()] for d in k.find_all("div", class_="kpi")]
    band = wrap.find("div", class_="band")
    out["band"] = clean_inline(band) if band is not None else ""
    cur = None
    for ch in wrap.children:
        if isinstance(ch, Tag) and ch.name == "h2":
            cur = {"id": ch.get("id") or "", "title": txt(ch), "nodes": []}
            out["sections"].append(cur)
        elif cur is not None:
            cur["nodes"].append(ch)
    sel = []
    for s in out["sections"]:
        holder = BeautifulSoup("<div></div>", "html.parser").div
        for nd in s.pop("nodes"):
            holder.append(nd.extract() if isinstance(nd, Tag) else NavigableString(str(nd)))
        if s["title"].startswith("4."):
            ul = holder.find("ul", recursive=False)
            for li in (ul.find_all("li", recursive=False) if ul is not None else []):
                t = li.get_text(" ", strip=True)
                b = li.find("b")
                m = re.search(r"\((\w+), ([\w@]+)\) · (Over|Under) ([\d,]+) (.+?) · (.+?), (\d+)%", t)
                comp = {}
                for key in ("minutos", "volume", "aproveitamento", "contexto"):
                    mm = re.search(key + r" ([+\-−]\d+)%", t)
                    if mm:
                        comp[key] = int(mm.group(1).replace("−", "-"))
                mp = re.search(r"Projeção V7\.1 ([\d,]+).*?real ([\d,]+)", t)
                sel.append(
                    {
                        "hit": "✅" in t,
                        "name": txt(b),
                        "team": m.group(1) if m else "",
                        "game": m.group(2) if m else "",
                        "side": m.group(3) if m else "",
                        "line": num(m.group(4)) if m else None,
                        "metric": m.group(5) if m else "",
                        "cls": m.group(6) if m else "",
                        "prob": int(m.group(7)) if m else None,
                        "tags": [txt(x) for x in li.find_all("span", class_="tag")],
                        "proj": num(mp.group(1)) if mp else None,
                        "real": num(mp.group(2)) if mp else None,
                        "comp": comp,
                        "note": (re.search(r"Atenção: (.+?)\.?$", t).group(1) if "Atenção:" in t else ""),
                    }
                )
            ul.extract()
        s["blocks"] = blocks(holder)
    out["selections"] = sel
    return out
