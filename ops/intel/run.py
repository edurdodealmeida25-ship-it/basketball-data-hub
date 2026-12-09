"""BDH · Inteligência esportiva e mercado v1.0 — rotina (camada opcional e isolada; nunca altera V3/V7.1, seleções ou relatórios).

Comandos:
  pre       (manhã, T-60, T-30, T-15) linha esportiva de todo o universo → congela → cruza com o mercado já gravado →
            livro de teses (records/intel/<d>/TESES_*.jsonl.gz) → pacote para a IA → aba "Inteligência" na interface (ENXUTO).
  auditar   (manhã seguinte) tese pré-jogo × realizado (records/intel/<d>/AUDITORIA_*.json + records/intel/auditoria_teses.csv).
  importar  resposta da IA (Claude ou ChatGPT), etapa esporte (1–17) ou mercado (18–25): valida, registra em records/intel/<d>/IA_*.json,
            gera o pacote de mercado (após a etapa esporte) e refaz a página da edição. Sem --resposta: importa records/intel/<d>/entrada/*.json.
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
import contexto as CX  # noqa: E402
import triage as TR  # noqa: E402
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


def apply_market(doc, day_dir, edition_utc, keys=None):
    """Cruza cada tese congelada com as coletas gravadas até `edition_utc` (e antes do início). Não altera nenhum campo esportivo.
    keys = só esses casos (pacote de mercado gerado depois, com as coletas até a geração)."""
    C = MK.captures(day_dir, before=edition_utc)
    n_mk = 0
    t = doc["target_date"]
    for gm in doc["games"]:
        for pl in gm["players"]:
            for m, x in (pl.get("metrics") or {}).items():
                if keys is not None and f"{t}|{gm['id']}|{pl['pid']}|{m}" not in keys:
                    continue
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
    pbp = getattr(z, "pbp_dir", None) or str(Path(z.book_dir) / "pbp")
    doc = DS.build(z.players, z.teams, z.rec_dir, z.day_dir, z.records, z.mode, now=now, dist=z.dist, names=names, only_games=only, pbp_dir=pbp)
    CX.attach(doc, CX.load(z.book_dir, doc["target_date"], before=now))   # contexto qualitativo importado ANTES da edição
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
    doc["edition_stamp"] = stamp
    decided = TR.run(doc)
    doc["triage"] = {k: dict(d=v["decision"], r=v["reason"], s=v["score"], w=v["why"][:3]) for k, v in decided.items()}
    doc["coverage"] = TR.coverage(decided)
    doc = PK.merge_ai(doc, PK.load_ia(z.book_dir, target))   # só 'ai_prev' (edições anteriores, rotuladas); nunca 'ai'
    out = Path(z.day_dir)
    full = out / f"BDH_{target}_{z.mode}_INTEL_{stamp}.json.gz"
    if full.exists():
        raise SystemExit(f"{full} já existe; nada foi sobrescrito")
    with gzip.open(full, "wt", encoding="utf-8") as fh:
        json.dump(clean(doc), fh, ensure_ascii=False, default=str, allow_nan=False)
    bf, recs = BK.write(z.book_dir, doc, stamp, kind)
    # reinterpretar só o que mudou: tese mantida desde a edição anterior e já interpretada lá não volta ao pacote
    with_ia = {r["thesis_id"] for r in recs if r["estado"] == "mantida"} & _interpreted(doc)
    pf = None
    try:
        pk = PK.build_sport(doc, skip=with_ia, force=deepen_requests(z.book_dir, target), decided=decided)
        pf = out / f"BDH_{target}_{z.mode}_INTEL_PACOTE_ESPORTE_{stamp}.json"
        pf.write_text(json.dumps(clean(pk), ensure_ascii=False, default=str, allow_nan=False, separators=(",", ":")), encoding="utf-8")
    except Exception as ex:   # noqa: BLE001
        print("::warning::pacote esportivo não gerado", repr(ex))
    audit_prev = latest_audit(z.book_dir, target)
    page = None
    src = z.page or UI.find_page(out, target, z.mode, now)
    if src:
        page = UI.inject_file(src, doc, audit_prev, out / f"BDH_{target}_{z.mode}_INTEL_{stamp}.html")
    print(json.dumps(dict(intel=full.name, livro=str(bf), registros=len(recs), pacote=pf and pf.name, pagina=page and Path(page).name,
                          jogos=len(doc["games"]), jogadores=sum(len(g["players"]) for g in doc["games"]), mercado=mkinfo["players_metrics_with_market"],
                          cobertura=pk.get("cobertura") if pf else doc["coverage"],
                          sport_hash=doc["sport_hash"], tipo=kind), ensure_ascii=False))
    return doc


def deepen_requests(book_dir, target):
    """Casos que a IA pediu para aprofundar na revisão da triagem (qualquer edição anterior do dia)."""
    out = set()
    for r in PK.load_ia(book_dir, target):
        for x in ((r.get("triagem") or {}).get("excecoes") or []):
            if x.get("decisao") == "aprofundar":
                out.add(x["key"])
    return out


def _interpreted(doc):
    t = doc["target_date"]
    return {f"{t}|{gm['id']}|{pl['pid']}|{m}" for gm in doc["games"] for pl in gm["players"] for m, x in (pl.get("metrics") or {}).items() if x.get("ai_prev")}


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
    # interpretação da IA ligada à MESMA edição (record_id) e gravada antes do início; nada é associado por aproximação
    ia = {}
    for r in PK.load_ia(z.book_dir, z.day):
        for it in r.get("items", []):
            if it.get("record_id") and not str(it.get("temporal", "")).startswith("pós"):
                ia.setdefault(it["record_id"], {})[r["etapa"]] = it
    A["ia_esporte"] = A.record_id.map(lambda k: bool((ia.get(k) or {}).get("esporte")))
    A["ia_niveis"] = A.record_id.map(lambda k: "|".join(((ia.get(k) or {}).get("esporte") or {}).get("niveis_investigar") or []))
    A["ia_classe"] = A.record_id.map(lambda k: ((ia.get(k) or {}).get("mercado") or {}).get("classe_integrada"))
    dd = getattr(z, "day_dir", None) or Path(z.book_dir).parent / "reports" / z.day   # checkout da branch de registros: records/reports/<dia>
    A = BK.clv(A, dd if Path(dd).exists() else None)
    # tese estruturada da IA (INTEL-1.1): o que foi antecipado × o que aconteceu, separado da auditoria automática
    ia_items = []
    for r in PK.load_ia(z.book_dir, z.day):
        if r.get("etapa") != "esporte":
            continue
        for it in r.get("items", []):
            if not str(it.get("temporal", "")).startswith("pós"):
                ia_items.append(dict(it, interpreter=r.get("interpreter"), imported_utc=r.get("imported_utc"), resposta_sha256=r.get("resposta_sha256"),
                                     interpretado_utc=it.get("interpretado_utc") or r.get("interpretado_utc")))
    AI = BK.audit_ai(ia_items, z.players, z.teams, z.day)
    S = BK.summarize(A)
    S.update(BK.summarize_v11(A, AI))
    d = Path(z.book_dir) / z.day
    fo = d / f"AUDITORIA_{now:%Y%m%dT%H%M%SZ}.json"
    rows = json.loads(A.to_json(orient="records", force_ascii=False))
    ai_rows = json.loads(AI.to_json(orient="records", force_ascii=False)) if not AI.empty else []
    if ai_rows:
        led2 = Path(z.book_dir) / "auditoria_ia_teses.csv"
        if not (led2.exists() and (pd.read_csv(led2, usecols=["date"]).date.astype(str) == z.day).any()):
            AI.assign(date=z.day).to_csv(led2, mode="a", header=not led2.exists(), index=False)
    fo.write_text(json.dumps(clean(dict(day=z.day, generated_utc=now.isoformat(), protocol=PAR["protocol_version"], summary=S, rows=rows, ia_rows=ai_rows,
                                  note="Decomposição descritiva; não prova causalidade. Interpretação, probabilidade e resultado econômico separados.")),
                             ensure_ascii=False, default=str), encoding="utf-8")
    led = Path(z.book_dir) / "auditoria_teses.csv"
    if not (led.exists() and (pd.read_csv(led, usecols=["date"]).date.astype(str) == z.day).any()):
        A.drop(columns=["components"], errors="ignore").assign(errors=A.errors.map(lambda e: "|".join(e) if isinstance(e, list) else ""),
                                                             deviations=A.get("deviations", pd.Series(dtype=object)).map(lambda e: "|".join(e) if isinstance(e, list) else "")).to_csv(led, mode="a", header=not led.exists(), index=False)
    print(json.dumps(dict(auditoria=fo.name, linhas=len(A), resumo={k: v for k, v in S.items() if k in ("geral", "mecanismos", "nao_jogou")}), ensure_ascii=False, default=str))


def _doc(path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _day_audit(book_dir, day):
    f = sorted(Path(book_dir, day).glob("AUDITORIA_*.json"))
    return json.loads(f[-1].read_text(encoding="utf-8")) if f else None


def cmd_pagina(z):
    """Refaz a página a partir de um dossiê gravado + interpretações registradas (ex.: conferência, ou depois de importar a IA)."""
    doc = _doc(z.intel)
    if z.book_dir:
        doc = PK.merge_ai(doc, PK.load_ia(z.book_dir, doc["target_date"]))
        doc["coverage"] = TR.coverage_ia(doc.get("coverage"), PK.load_ia(z.book_dir, doc["target_date"]), doc["mode"], PK.edition_stamp(doc))
    aud = json.loads(Path(z.audit).read_text(encoding="utf-8")) if z.audit else None
    out = UI.inject_file(z.page, doc, aud, z.out, open_tab=z.abrir)
    print(json.dumps(dict(pagina=str(out)), ensure_ascii=False))


def importar(pack_path, resp_path, book_dir, day_dir, now=None):
    """Valida e registra a resposta; etapa esporte → gera o PACOTE_MERCADO; refaz a página da edição com a interpretação."""
    fo, rec = PK.import_response(pack_path, resp_path, book_dir, now=now)
    out = dict(registro=fo.name, etapa=rec["etapa"], aceitos=rec["accepted"], rejeitados=rec["rejected"], pacote_mercado=None, pagina=None)
    day = Path(day_dir)
    base = f"BDH_{rec['target_date']}_{rec['mode']}_INTEL_{rec['edition_stamp']}"
    intel = day / f"{base}.json.gz"
    if not intel.exists():
        out["aviso"] = f"{intel.name} não encontrado: página não refeita"
        return out
    doc = _doc(intel)
    if rec["etapa"] == "esporte" and rec["accepted"]:
        t_use = now or datetime.now(timezone.utc)
        mp = PK.build_market(doc, sport_union(book_dir, rec), refresh=lambda keys: apply_market(doc, day, t_use, keys), now=t_use)
        doc["market_refreshed_utc"] = t_use.isoformat()
        mf = day / f"BDH_{rec['target_date']}_{rec['mode']}_INTEL_PACOTE_MERCADO_{rec['edition_stamp']}__{fo.name.split('__')[-1][:-5]}.json"
        mf.write_text(json.dumps(clean(mp), ensure_ascii=False, default=str, allow_nan=False, separators=(",", ":")), encoding="utf-8")
        out["pacote_mercado"] = mf.name
    src = day / f"{base}.html"
    if src.exists() and rec["accepted"]:
        doc = PK.merge_ai(doc, PK.load_ia(book_dir, rec["target_date"]))
        doc["coverage"] = TR.coverage_ia(doc.get("coverage"), PK.load_ia(book_dir, rec["target_date"]), doc["mode"], PK.edition_stamp(doc))
        aud = _day_audit(book_dir, rec["target_date"]) or latest_audit(book_dir, rec["target_date"])
        pg = day / f"{base}_IA_{rec['etapa'].upper()}_{fo.name.split('__')[-1][:-5]}.html"
        UI.inject_file(src, doc, aud, pg, open_tab=True)
        out["pagina"] = pg.name
    return out


def sport_union(book_dir, rec):
    """Todas as importações esportivas aceitas do MESMO pacote, em ordem de importação (a mais recente vale por caso), cada caso com
    o próprio registro e horário de importação: uma reimportação parcial gera o pacote de mercado completo, sem duplicar casos."""
    cur = {}
    for r in PK.load_ia(book_dir, rec["target_date"]):
        if r.get("etapa") == "esporte" and r.get("pack_id") == rec["pack_id"] and r.get("pack_sha256") == rec.get("pack_sha256"):
            for it in r.get("items", []):
                cur[it["key"]] = dict(it, registro=r["record_file"], importada_utc=r["imported_utc"])
    return dict(rec, items=list(cur.values())) if cur else rec


def pack_for(day_dir, pack_id, sha=None):
    """pack_id '<d>_<MODO>_<stamp>_<ETAPA>' (+ pack_sha256) → arquivo do pacote EXATO interpretado. Com o hash, só o pacote de mesmo
    pack_sha256 serve (pacotes de mercado da mesma edição compartilham o pack_id); sem hash (respostas INTEL-1.0), o mais recente do pack_id."""
    d, mode, stamp, etapa = pack_id.split("_")
    fs = sorted(Path(day_dir).glob(f"BDH_{d}_{mode}_INTEL_PACOTE_{etapa}_{stamp}*.json"))
    js = [(f, json.loads(f.read_text(encoding="utf-8"))) for f in fs]
    js = [(f, j) for f, j in js if j.get("pack_id") == pack_id]
    if sha:
        js = [(f, j) for f, j in js if j.get("pack_sha256") == sha]
    return js[-1][0] if js else None


def cmd_importar(z):
    if z.resposta:
        rj = json.loads(Path(z.resposta).read_text(encoding="utf-8"))
        pk = z.pack or pack_for(z.day_dir, rj["pack_id"], rj.get("pack_sha256"))
        print(json.dumps(importar(pk, z.resposta, z.book_dir, z.day_dir), ensure_ascii=False))
        return
    # pendentes: records/intel/<d>/entrada/*.json ainda não importados (por hash da resposta)
    done = {r.get("resposta_sha256") for r in PK.load_ia(z.book_dir, z.day)}
    done |= {json.loads(f.read_text(encoding="utf-8")).get("resposta_sha256") for f in Path(z.book_dir, z.day).glob("CONTEXTO_*.json")}
    for f in sorted(Path(z.book_dir, z.day, "entrada").glob("*.json")):
        raw = f.read_text(encoding="utf-8")
        if hashlib.sha256(raw.encode()).hexdigest()[:16] in done:
            continue
        try:
            if json.loads(raw).get("etapa") == "contexto":   # contexto qualitativo (não é resposta de pacote)
                fo, rec = CX.import_file(f, z.book_dir)
                print(f.name, json.dumps(dict(contexto=fo.name, aceitos=rec["accepted"], rejeitados=rec["rejected"]), ensure_ascii=False))
                continue
            rj = json.loads(raw)
            pk = pack_for(z.day_dir, rj["pack_id"], rj.get("pack_sha256"))
            if pk is None:
                print(f"::warning::{f.name}: pacote não encontrado para o pack_id/pack_sha256")
                continue
            print(f.name, json.dumps(importar(pk, f, z.book_dir, z.day_dir), ensure_ascii=False))
        except (Exception, SystemExit) as ex:   # noqa: BLE001
            print(f"::warning::{f.name}: {ex!r}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("pre", "reconstruir"):
        a = sub.add_parser(name)
        a.add_argument("--players", required=True); a.add_argument("--teams", required=True)
        a.add_argument("--rec-dir", required=True); a.add_argument("--day-dir", required=True)
        a.add_argument("--records", default=None, help="checkout da branch de registros (cache de titulares do E1)")
        a.add_argument("--book-dir", required=True); a.add_argument("--mode", default="PRELIMINAR")
        a.add_argument("--dist"); a.add_argument("--page"); a.add_argument("--now")
        a.add_argument("--no-names", action="store_true")
        a.add_argument("--pbp-dir", help="cache de arremessos ESPN (padrão: <book-dir>/pbp); ausente = sem zonas")
    a = sub.add_parser("auditar")
    a.add_argument("--players", required=True); a.add_argument("--teams", required=True)
    a.add_argument("--book-dir", required=True); a.add_argument("--day", required=True)
    a.add_argument("--day-dir", help="pasta reports/<dia> da rodada auditada (CLV pela última captura pré-jogo)")
    a = sub.add_parser("importar", help="sem --resposta: importa os pendentes de records/intel/<dia>/entrada/")
    a.add_argument("--pack"); a.add_argument("--resposta"); a.add_argument("--book-dir", required=True); a.add_argument("--day-dir", required=True)
    a.add_argument("--day")
    a = sub.add_parser("pagina")
    a.add_argument("--intel", required=True); a.add_argument("--page"); a.add_argument("--audit"); a.add_argument("--book-dir"); a.add_argument("--out", required=True)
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
