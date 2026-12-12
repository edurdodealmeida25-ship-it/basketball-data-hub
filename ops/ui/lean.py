"""Relatório enxuto (padrão aprovado por Eduardo em 02/12/2026).

Lê o INTERFACE já gerado (JSON embutido) e a EVIDENCIA da mesma edição e
monta um HTML único e offline: visão geral, uma guia por jogo e busca de
todos os jogadores projetados. Não recalcula nada: os números do motor (V3 +
V7.1) passam sem alteração; H2H e defesas parecidas aparecem só como contexto.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import json
import re
from pathlib import Path

TPL = Path(__file__).with_name("lean_tpl.html")
_CAMADA = {"PRELIMINAR": "previa", "T60": "decisao", "T30": "decisao", "T15": "decisao", "POSESC": "decisao", "RADAR": "radar", "PREVIA": "previa"}


def camada_do_arquivo(nome) -> str | None:
    """Mesma regra de ops/site_contrato.py (CAMADA_MODO), pelo modo no nome do arquivo."""
    m = re.search(r"BDH_\d{4}-\d{2}-\d{2}_([A-Z0-9]+)_", Path(str(nome)).name)
    return _CAMADA.get(m.group(1)) if m else None
_RX = re.compile(r'id="bdh-data" data-enc="gzip">([^<]+)<')


def read_interface(html: str) -> dict:
    m = _RX.search(html)
    if not m:
        raise ValueError("INTERFACE sem bloco bdh-data")
    return json.loads(gzip.decompress(base64.b64decode(m.group(1))))


def evidence_index(ev: dict | None) -> dict:
    out = {}
    for it in (ev or {}).get("items", []):
        layers = (it.get("defense") or {}).get("layers", [])
        sim = it.get("similar") or {}
        out[(it.get("player"), it.get("metric"))] = dict(
            rank=[[l.get("lab", "").split(" (")[0], l.get("rank", "")] for l in layers[:3]],
            sim=dict(n=sim.get("n", 0), mean=sim.get("mean"), hits=sim.get("hits"),
                     rows=[[r.get("d"), r.get("o"), r.get("v")] for r in sim.get("rows", [])][:8]))
    return out


MET = ("pts", "reb", "ast", "fg3m")


def _read(rec, name):
    import pandas as pd
    f = Path(rec) / name if rec else None
    return pd.read_csv(f) if f is not None and f.exists() else None


def status_layer(search: list, cur_rec, mor_rec, registry: dict, skip_games=frozenset()) -> list:
    """Acrescenta a cada jogador da busca o status no boletim agora (s) e na manhã (s0), e a projeção ajustada aos
    desfalques (cenário condicionado do motor congelado, cond_*) agora (a) e na manhã (a0).
    Casa jogador por ID exato do registro (nunca por nome aproximado); quem não está no boletim = available.
    Só exibe: não altera V3, chances, odds nem seleções. Devolve a lista de mudanças de status desde a manhã.
    Jogos já iniciados (skip_games) ficam de fora: o boletim seguinte não lista mais os jogadores deles, e o retrato
    desses jogos é o da última edição antes do início."""
    inv = {}
    for pid, nm in (registry or {}).items():
        inv.setdefault(nm, []).append(int(pid))
    st_now, st_mor = _read(cur_rec, "status_pre_jogo.csv"), _read(mor_rec, "status_pre_jogo.csv")
    pj_now, pj_mor = _read(cur_rec, "shadow_projections.csv"), _read(mor_rec, "shadow_projections.csv")
    if st_now is None and pj_now is None:
        return []
    smap = lambda d: {} if d is None else {int(r.player_id): str(r.status) for r in d.itertuples()}
    S, S0 = smap(st_now), smap(st_mor)

    def amap(d):
        if d is None:
            return {}
        out = {}
        for r in d.itertuples():
            v = [getattr(r, "cond_min", None)] + [getattr(r, f"cond_{m}", None) for m in MET]
            if all(x == x and x is not None for x in v):
                out[int(r.player_id)] = [round(float(x), 1) for x in v]
        return out
    A, A0 = amap(pj_now), amap(pj_mor)
    changes = []
    for x in search:
        if x.get("g") in skip_games:
            continue
        ids = inv.get(x.get("n"), [])
        if len(ids) != 1:
            continue
        pid = ids[0]
        x["s"] = S.get(pid, "available")
        if mor_rec is not None:
            x["s0"] = S0.get(pid, "available")
            if x["s0"] != x["s"]:
                changes.append(dict(n=x["n"], t=x.get("t"), g=x.get("g"), de=x["s0"], para=x["s"]))
        if pid in A:
            x["a"] = A[pid]
        if pid in A0 and A0[pid] != A.get(pid):
            x["a0"] = A0[pid]
    return changes


def selecoes_path(interface) -> Path | None:
    """SELECOES da mesma edição do INTERFACE (mesma pasta, mesmo modo e mesmo carimbo)."""
    p = Path(interface)
    f = p.with_name(p.name.replace("_INTERFACE_", "_SELECOES_").replace(".html", ".csv"))
    return f if f.exists() else None


def selection_lines(path) -> dict:
    """Todas as linhas que passaram no critério do motor, por (jogador, métrica, lado): [[linha, chance %, odd mín., melhor]].
    O INTERFACE só traz a melhor linha de cada leitura; o SELECOES traz também as vizinhas que ainda valem."""
    import csv
    out = {}
    if not path or not Path(path).exists():
        return out
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            try:
                row = [float(r["line"]), round(100 * float(r["chance"]), 1), float(r["odd_min"]),
                       str(r.get("best", "")).strip().lower() == "true"]
            except (KeyError, TypeError, ValueError):
                continue
            out.setdefault((r.get("player"), r.get("metric"), str(r.get("side", "")).lower()), []).append(row)
    for v in out.values():
        v.sort(key=lambda x: x[0])
    return out


def build_data(R: dict, ev: dict | None, source: str, changes: list | None = None, lines: dict | None = None) -> dict:
    idx = evidence_index(ev)
    lines = lines or {}
    games = []
    for g in R.get("games", []):
        picks = []
        for p in g.get("picks", []):
            e = idx.get((p.get("name"), p.get("metric")), {})
            ln = lines.get((p.get("name"), p.get("metric"), str(p.get("side", "")).lower()), [])
            # chance com uma casa decimal (pedido do site, 12/12): a do SELECOES na própria linha, a mesma da escada
            prob = next((r[1] for r in ln if r[0] == p.get("line")), p.get("prob"))
            picks.append(dict(
                n=p["name"], t=p.get("team"), o=p.get("opp"), side=p.get("side", ""), line=p.get("line"),
                m=p.get("metric"), txt=p.get("line_txt"), odd=p.get("odd"), prob=prob,
                v3=p.get("proj_v3"), med=p.get("v71_med_round"), mn=p.get("min_exp"),
                l10=[[x.get("v"), x.get("o"), bool(x.get("hit"))] for x in p.get("l10", [])],
                h2h=[[x.get("v"), x.get("o"), bool(x.get("hit"))] for x in p.get("h2h", [])],
                why=(p.get("why") or [])[:3], chips=p.get("chips", []),
                rank=e.get("rank", []), sim=e.get("sim"),
                ln=ln))
        games.append(dict(id=g["id"], away=g["away"], home=g["home"], tip=g.get("tip", ""),
                          head=g.get("head", {}), picks=picks))
    M = R.get("meta", {})
    return dict(games=games, search=R.get("search", []),
                meta=dict(date=M.get("date_br", ""), gen=M.get("generated_time", ""), kind=M.get("kind", ""),
                          # camadas do site (12/12): manhã (PRELIMINAR) = prévia; T-60/T-30/T-15 = decisão (D0); radar D+2 e
                          # prévia D+1 vêm de ops/camadas.py. Regra única em ops/site_contrato.py
                          camada=camada_do_arquivo(source) or "decisao", data_jogo="-".join(reversed(M.get("date_br", "").split("/"))) if M.get("date_br") else ""),
                file=source, changes=changes or [])


_STAMP = re.compile(r"_(\d{8}T\d{6}Z)\.(?:html|json)$")


def stamp_of(path) -> str:
    m = _STAMP.search(str(path))
    return m.group(1) if m else ""


def tip_utc(date_iso: str, tip: str):
    """Início do jogo em UTC a partir do horário de Brasília ("21h00") e da data da rodada (data de Nova York).
    Jogos com horário antes do meio-dia em Brasília (00h30, 01h00) caem no dia seguinte."""
    from datetime import datetime, timedelta, timezone
    m = re.match(r"(\d{1,2})h(\d{2})", tip or "")
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    d = datetime.fromisoformat(date_iso) + timedelta(days=1 if h < 12 else 0)
    return d.replace(hour=h, minute=mi, tzinfo=timezone(timedelta(hours=-3))).astimezone(timezone.utc)


def merge_editions(editions: list, date_iso: str) -> dict:
    """editions = [(stamp, data)] em ordem cronológica, a última é a edição atual.
    Mantém TODOS os jogos do dia: cada jogo vem da edição mais recente que o trouxe; jogos já iniciados no momento
    da edição atual ficam marcados (started) e mostram de qual edição é o retrato."""
    from datetime import datetime, timezone
    cur_stamp, cur = editions[-1]
    now = datetime.strptime(cur_stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc) if cur_stamp else None
    latest, by_game_search, pre_tip = {}, {}, set()
    for st, d in editions:
        ed = f"{d['meta'].get('kind', '')} · {d['meta'].get('gen', '')}".strip(" ·")
        prelim = "_PRELIMINAR_" in str(d.get("file", ""))
        for g in d["games"]:
            gn = f"{g['away']} @ {g['home']}"
            if prelim and g["id"] in pre_tip:   # prévia tardia (ex.: rodada disparada por merge) não apaga o T-60/T-30
                continue
            if not prelim:
                pre_tip.add(g["id"])
            latest[g["id"]] = dict(g, ed=ed)
            by_game_search[gn] = [x for x in d["search"] if x.get("g") == gn]
    games = []
    for g in latest.values():
        t = tip_utc(date_iso, g.get("tip", ""))
        g["started"] = bool(now and t and t <= now)
        g["_t"] = t.isoformat() if t else "9"
        games.append(g)
    games.sort(key=lambda g: (g["_t"], g["id"]))
    for g in games:
        g.pop("_t")
    search = [x for g in games for x in by_game_search.get(f"{g['away']} @ {g['home']}", [])]
    return dict(cur, games=games, search=search)


def render(data: dict, tpl: str | None = None) -> str:
    js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (tpl or TPL.read_text(encoding="utf-8")).replace("__DATA__", js)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--interface", required=True)
    ap.add_argument("--evidence")
    ap.add_argument("--out", required=True)
    ap.add_argument("--rec-dir", help="registro desta execução (status_pre_jogo.csv, shadow_projections.csv)")
    ap.add_argument("--morning-rec", help="registro da análise da manhã, para comparar o boletim")
    ap.add_argument("--day-dir", help="pasta reports/<data>: junta as edições anteriores do dia para manter todos os jogos")
    ap.add_argument("--multipla", help="JSON da múltipla da manhã (ops/multipla.py), mostrado na guia Múltipla")
    a = ap.parse_args(argv)
    R = read_interface(Path(a.interface).read_text(encoding="utf-8"))
    ev = json.loads(Path(a.evidence).read_text(encoding="utf-8")) if a.evidence else None
    data = build_data(R, ev, Path(a.interface).name, lines=selection_lines(selecoes_path(a.interface)))
    if a.day_dir:
        cur = Path(a.interface)
        m = re.search(r"BDH_(\d{4}-\d{2}-\d{2})_", cur.name)
        day = m.group(1) if m else ""
        eds = []
        for p in sorted(Path(a.day_dir).glob(f"BDH_{day}_*_INTERFACE_*.html"), key=stamp_of):
            if p.resolve() == cur.resolve() or stamp_of(p) >= stamp_of(cur):
                continue
            mode = p.name.split(f"BDH_{day}_")[1].split("_")[0]
            evs = sorted(Path(a.day_dir).glob(f"BDH_{day}_{mode}_EVIDENCIA_*.json"), key=stamp_of)
            evp = next((e for e in evs if stamp_of(e) >= stamp_of(p)), evs[-1] if evs else None)
            try:
                d = build_data(read_interface(p.read_text(encoding="utf-8")),
                               json.loads(evp.read_text(encoding="utf-8")) if evp else None, p.name,
                               lines=selection_lines(selecoes_path(p)))
            except Exception as exc:  # uma edição antiga ilegível não derruba a atual
                print(f"::warning::ENXUTO: edição ignorada {p.name}: {exc!r}")
                continue
            eds.append((stamp_of(p), d))
        data = merge_editions(eds + [(stamp_of(cur), data)], day)
    changes = []
    if a.rec_dir:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import report_game as rg
        reg, _ = rg.load_registry()
        started = {f"{g['away']} @ {g['home']}" for g in data["games"] if g.get("started")}
        changes = status_layer(data["search"], a.rec_dir, a.morning_rec or None, reg, started)
    data["changes"] = changes
    if a.multipla and Path(a.multipla).exists():
        data["multi"] = json.loads(Path(a.multipla).read_text(encoding="utf-8"))
    Path(a.out).write_text(render(data), encoding="utf-8")
    n = sum(len(g["picks"]) for g in data["games"])
    print(f"ENXUTO: {a.out} ({len(data['games'])} jogos, {n} seleções, {len(data['search'])} jogadores, "
          f"{len(changes)} mudanças no boletim desde a manhã)")


if __name__ == "__main__":
    main()
