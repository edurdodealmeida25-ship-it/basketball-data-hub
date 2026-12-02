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


def status_layer(search: list, cur_rec, mor_rec, registry: dict) -> list:
    """Acrescenta a cada jogador da busca o status no boletim agora (s) e na manhã (s0), e a projeção ajustada aos
    desfalques (cenário condicionado do motor congelado, cond_*) agora (a) e na manhã (a0).
    Casa jogador por ID exato do registro (nunca por nome aproximado); quem não está no boletim = available.
    Só exibe: não altera V3, chances, odds nem seleções. Devolve a lista de mudanças de status desde a manhã."""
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


def build_data(R: dict, ev: dict | None, source: str, changes: list | None = None) -> dict:
    idx = evidence_index(ev)
    games = []
    for g in R.get("games", []):
        picks = []
        for p in g.get("picks", []):
            e = idx.get((p.get("name"), p.get("metric")), {})
            picks.append(dict(
                n=p["name"], t=p.get("team"), o=p.get("opp"), side=p.get("side", ""), line=p.get("line"),
                m=p.get("metric"), txt=p.get("line_txt"), odd=p.get("odd"), prob=p.get("prob"),
                v3=p.get("proj_v3"), med=p.get("v71_med_round"), mn=p.get("min_exp"),
                l10=[[x.get("v"), x.get("o"), bool(x.get("hit"))] for x in p.get("l10", [])],
                h2h=[[x.get("v"), x.get("o"), bool(x.get("hit"))] for x in p.get("h2h", [])],
                why=(p.get("why") or [])[:3], chips=p.get("chips", []),
                rank=e.get("rank", []), sim=e.get("sim")))
        games.append(dict(id=g["id"], away=g["away"], home=g["home"], tip=g.get("tip", ""),
                          head=g.get("head", {}), picks=picks))
    M = R.get("meta", {})
    return dict(games=games, search=R.get("search", []),
                meta=dict(date=M.get("date_br", ""), gen=M.get("generated_time", ""), kind=M.get("kind", "")),
                file=source, changes=changes or [])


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
    a = ap.parse_args(argv)
    R = read_interface(Path(a.interface).read_text(encoding="utf-8"))
    ev = json.loads(Path(a.evidence).read_text(encoding="utf-8")) if a.evidence else None
    changes = []
    if a.rec_dir:
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        import report_game as rg
        reg, _ = rg.load_registry()
        changes = status_layer(R.get("search", []), a.rec_dir, a.morning_rec or None, reg)
    data = build_data(R, ev, Path(a.interface).name, changes)
    Path(a.out).write_text(render(data), encoding="utf-8")
    n = sum(len(g["picks"]) for g in data["games"])
    print(f"ENXUTO: {a.out} ({len(data['games'])} jogos, {n} seleções, {len(data['search'])} jogadores, "
          f"{len(changes)} mudanças no boletim desde a manhã)")


if __name__ == "__main__":
    main()
