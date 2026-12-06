"""BDH · Inteligência esportiva e mercado v1.0 — rotina (camada opcional e isolada; nunca altera V3/V7.1, seleções ou relatórios).

Comandos:
  pre       (manhã, T-60, T-30, T-15) linha esportiva de todo o universo → congela → cruza com o mercado já gravado →
            livro de teses (records/intel/<d>/TESES_*.jsonl.gz) → pacote para a IA → aba "Inteligência" na interface (ENXUTO).
  auditar   (manhã seguinte) tese pré-jogo × realizado (records/intel/<d>/AUDITORIA_*.json + records/intel/auditoria_teses.csv).
  importar  interpretação estruturada da IA (Claude/ChatGPT) → BDH_<d>_<MODO>_INTEL_IA_<stamp>.json (+ página com o texto).
  reconstruir  rodada histórica de conferência (marca os registros como 'reconstruído').

Uma falha aqui não interrompe nada: o workflow roda este passo com continue-on-error e nada depende dos arquivos dele.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import pandas as pd  # noqa: E402

import book as BK  # noqa: E402
import dossier as DS  # noqa: E402
import market as MK  # noqa: E402
import pack as PK  # noqa: E402
import thesis as TH  # noqa: E402
import page as UI  # noqa: E402
from history import METRICS, PAR, clean  # noqa: E402


def sport_hash(doc):
    """Impressão digital da linha esportiva congelada (antes do mercado)."""
    s = json.dumps(doc, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(s.encode()).hexdigest()[:16]


def apply_market(doc, day_dir, edition_utc):
    """Cruza cada tese congelada com as coletas gravadas até o horário da edição. Não altera nenhum campo esportivo."""
    C = MK.captures(day_dir, before=edition_utc)
    n_mk = 0
    for gm in doc["games"]:
        for pl in gm["players"]:
            for m, x in (pl.get("metrics") or {}).items():
                mk = MK.read(C, pl, m, x, gm["start_utc"], edition_utc, x.get("v71_p"))
                if mk.get("available"):
                    n_mk += 1
                    mk["sides"] = {}
                    for s in ("Over", "Under"):
                        th = x["thesis"][s]
                        sv = MK.side_view(mk, x, s, th.get("level"), th["cls"])
                        mk["sides"][s] = sv
                x["market"] = mk
                for s in ("Over", "Under"):
                    th = x["thesis"][s]
                    sv = (mk.get("sides") or {}).get(s) or {}
                    cls, why = TH.integrate(th, sv if sv.get("available") else None, sv.get("f_hist"))
                    th["integrated"], th["integrated_why"] = cls, why
                    if sv.get("answers") is not None:
                        sv["answers"]["25"] = f"{cls}: " + "; ".join(why)
    return dict(players_metrics_with_market=n_mk, captures=0 if C is None or C.empty else int(len(C)),
                files=sorted(set(C.file)) if C is not None and not C.empty else [])


def cmd_pre(z, kind=None):
    now = datetime.fromisoformat(z.now).astimezone(timezone.utc) if z.now else datetime.now(timezone.utc)
    names = {}
    if not z.no_names:
        try:
            import report_game as rg
            names = rg.load_registry()[0]
        except Exception as ex:   # noqa: BLE001
            print("::warning::nomes", repr(ex))
    # manhã: todos os jogos do dia; faixas T-60/T-30/T-15: só os que ainda não começaram (reaproveita o resto do dia)
    only = None
    if z.mode != "PRELIMINAR":
        fx = pd.read_csv(Path(z.rec_dir) / "fixtures.csv", dtype={"game_id": str})
        only = {r.game_id for r in fx.itertuples() if pd.Timestamp(r.start_utc).tz_convert("UTC") > pd.Timestamp(now)} if len(fx) else None
        if not only:
            print("INTEL: nenhum jogo por começar nesta faixa")
            return None
    doc = DS.build(z.players, z.teams, z.rec_dir, z.day_dir, z.records, z.mode, now=now, dist=z.dist, names=names, only_games=only)
    frozen_utc = datetime.now(timezone.utc) if not z.now else now
    doc["sport_frozen_utc"] = frozen_utc.isoformat()
    doc["sport_hash"] = sport_hash(doc)
    mkinfo = apply_market(doc, z.day_dir, now)
    doc["market_info"] = mkinfo
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    target = doc["target_date"]
    if kind is None:
        started = [gm for gm in doc["games"] if gm["started"]]
        kind = "prospectivo" if not z.now else "reconstruído"
        if started and kind == "prospectivo":
            doc["note_started"] = f"{len(started)} jogo(s) já iniciado(s): as teses deles ficam no livro como pós-início e não entram na auditoria pré-jogo."
    doc["kind"] = kind
    if z.ia:
        doc = PK.merge_ai(doc, json.loads(Path(z.ia).read_text(encoding="utf-8")))
    out = Path(z.day_dir)
    full = out / f"BDH_{target}_{z.mode}_INTEL_{stamp}.json.gz"
    if full.exists():
        raise SystemExit(f"{full} já existe; nada foi sobrescrito")
    with gzip.open(full, "wt", encoding="utf-8") as fh:
        json.dump(clean(doc), fh, ensure_ascii=False, default=str, allow_nan=False)
    bf, recs = BK.write(z.book_dir, doc, stamp, kind)
    pk = PK.build(doc)
    pf = out / f"BDH_{target}_{z.mode}_INTEL_PACOTE_{stamp}.json"
    pf.write_text(json.dumps(clean(pk), ensure_ascii=False, default=str, allow_nan=False), encoding="utf-8")
    # versão curta para colar no Claude/ChatGPT: só os casos prioritários de cada jogo (mesmo pack_id, mesma importação)
    pri = set(pk["priority"])
    pf2 = out / f"BDH_{target}_{z.mode}_INTEL_PACOTE_IA_{stamp}.json"
    pf2.write_text(json.dumps(clean(dict(pk, items=[i for i in pk["items"] if i["key"] in pri], n_items=len(pri),
                                         note="Versão curta: só os casos prioritários. O pacote completo tem o universo inteiro.")),
                              ensure_ascii=False, default=str, allow_nan=False), encoding="utf-8")
    audit_prev = latest_audit(z.book_dir, target)
    page = None
    src = z.page or UI.find_page(out, target, z.mode, now)
    if src:
        page = UI.inject_file(src, doc, audit_prev, out / f"BDH_{target}_{z.mode}_INTEL_{stamp}.html")
    print(json.dumps(dict(intel=full.name, livro=str(bf), registros=len(recs), pacote=pf.name, pagina=page and Path(page).name,
                          jogos=len(doc["games"]), jogadores=sum(len(g["players"]) for g in doc["games"]), mercado=mkinfo["players_metrics_with_market"],
                          sport_hash=doc["sport_hash"], tipo=kind), ensure_ascii=False))
    return doc


def latest_audit(book_dir, target):
    prev = sorted(p for p in Path(book_dir).glob("*/AUDITORIA_*.json") if p.parent.name < target)
    if not prev:
        return None
    try:
        return json.loads(prev[-1].read_text(encoding="utf-8"))
    except Exception:   # noqa: BLE001
        return None


def cmd_auditar(z):
    now = datetime.now(timezone.utc)
    A = BK.audit(z.book_dir, z.day, z.players, z.teams)
    if A is None or A.empty:
        print(f"AUDITORIA INTEL: sem teses pré-jogo ou sem box de {z.day}")
        return
    S = BK.summarize(A)
    d = Path(z.book_dir) / z.day
    fo = d / f"AUDITORIA_{now:%Y%m%dT%H%M%SZ}.json"
    rows = json.loads(A.to_json(orient="records", force_ascii=False))
    fo.write_text(json.dumps(clean(dict(day=z.day, generated_utc=now.isoformat(), protocol=PAR["protocol_version"], summary=S, rows=rows,
                                  note="Decomposição descritiva; não prova causalidade. Interpretação, probabilidade e resultado econômico separados.")),
                             ensure_ascii=False, default=str), encoding="utf-8")
    led = Path(z.book_dir) / "auditoria_teses.csv"
    if not (led.exists() and (pd.read_csv(led, usecols=["date"]).date.astype(str) == z.day).any()):
        A.assign(errors=A.errors.map(lambda e: "|".join(e) if isinstance(e, list) else "")).to_csv(led, mode="a", header=not led.exists(), index=False)
    print(json.dumps(dict(auditoria=fo.name, linhas=len(A), resumo={k: v for k, v in S.items() if k in ("geral", "mecanismos", "nao_jogou")}), ensure_ascii=False, default=str))


def cmd_pagina(z):
    """Refaz a página a partir de um dossiê já gravado (ex.: conferência com a auditoria da própria rodada ou com a IA importada)."""
    with gzip.open(z.intel, "rt", encoding="utf-8") as fh:
        doc = json.load(fh)
    if z.ia:
        doc = PK.merge_ai(doc, json.loads(Path(z.ia).read_text(encoding="utf-8")))
    aud = json.loads(Path(z.audit).read_text(encoding="utf-8")) if z.audit else None
    out = UI.inject_file(z.page, doc, aud, z.out, open_tab=z.abrir)
    print(json.dumps(dict(pagina=str(out)), ensure_ascii=False))


def cmd_importar(z):
    fo, ok, errs = PK.import_response(z.pack, z.resposta, z.out)
    print(json.dumps(dict(ia=fo.name, aceitos=len(ok), rejeitados=errs), ensure_ascii=False))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("pre", "reconstruir"):
        a = sub.add_parser(name)
        a.add_argument("--players", required=True); a.add_argument("--teams", required=True)
        a.add_argument("--rec-dir", required=True); a.add_argument("--day-dir", required=True)
        a.add_argument("--records", default=None, help="checkout da branch de registros (cache de titulares do E1)")
        a.add_argument("--book-dir", required=True); a.add_argument("--mode", default="PRELIMINAR")
        a.add_argument("--dist"); a.add_argument("--page"); a.add_argument("--ia"); a.add_argument("--now")
        a.add_argument("--no-names", action="store_true")
    a = sub.add_parser("auditar")
    a.add_argument("--players", required=True); a.add_argument("--teams", required=True)
    a.add_argument("--book-dir", required=True); a.add_argument("--day", required=True)
    a = sub.add_parser("importar")
    a.add_argument("--pack", required=True); a.add_argument("--resposta", required=True); a.add_argument("--out", required=True)
    a = sub.add_parser("pagina")
    a.add_argument("--intel", required=True); a.add_argument("--page"); a.add_argument("--audit"); a.add_argument("--ia"); a.add_argument("--out", required=True)
    a.add_argument("--abrir", action="store_true", help="página abre direto na aba Inteligência")
    z = ap.parse_args(argv)
    if z.cmd == "pre":
        cmd_pre(z)
    elif z.cmd == "reconstruir":
        if not z.now:
            raise SystemExit("reconstruir exige --now (horário da edição reconstruída)")
        cmd_pre(z, kind="reconstruído")
    elif z.cmd == "auditar":
        cmd_auditar(z)
    elif z.cmd == "pagina":
        cmd_pagina(z)
    elif z.cmd == "importar":
        cmd_importar(z)


if __name__ == "__main__":
    _ = METRICS
    main()
