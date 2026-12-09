"""Relatório único do Motor BDH (Eduardo, 09/12/2026).

Uma página por edição: BDH_<d>_<MODO>_MOTOR_<stamp>.html. Parte da página mais completa que a edição já gravou
(INTEL = relatório enxuto + análise detalhada; sem ela, o ENXUTO) e:
  - organiza a guia de cada jogo em 10 seções (contexto, identidade, interação, roteiro, minutos/oportunidades,
    projeções/probabilidades, mercado, oportunidades, fundamentação, riscos);
  - padroniza a nomenclatura exibida ("Motor BDH"; nomes técnicos só nos arquivos e na documentação);
  - tira da página os campos de experimentos temporários (minutos da sombra de titulares);
  - rotula a chance como não validada.
Não recalcula nada: seleções, projeções, chances, odds e stakes passam sem alteração (teste em ops/tests/test_motor_report.py).

Uso: python ops_src/ops/ui/motor.py --day-dir records/reports/<d> --target <d> --mode T60 --since daily.log
"""
from __future__ import annotations

import argparse
import datetime as dt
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


def _read_intel(html: str):
    m = INTEL_RX.search(html)
    return json.loads(gzip.decompress(base64.b64decode(m.group(2)))) if m else None


def _enc(doc) -> str:
    return base64.b64encode(gzip.compress(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 9)).decode("ascii")


def _utc(x):
    try:
        return dt.datetime.fromisoformat(str(x).replace("Z", "+00:00"))
    except Exception:   # noqa: BLE001
        return None


def pre_tip_games(day_dir, target, before_stamp, have):
    """Jogos que a análise desta execução não cobre (já iniciados): a última análise detalhada PROSPECTIVA gravada ANTES do início
    de cada um. A prova não depende do campo "started" da página: exige o registro completo da mesma edição
    (BDH_<d>_<MODO>_INTEL_<stamp>.json.gz) com kind "prospectivo", e o horário de geração (generated_utc) anterior ao início
    do jogo (start_utc) gravado nesse registro. Devolve [(jogo, origem)], com a edição de origem identificada."""
    out, seen = [], set(have)
    fs = sorted(glob.glob(str(Path(day_dir) / f"BDH_{target}_*_INTEL_*.html")), key=_stamp, reverse=True)
    for f in fs:
        st = _stamp(f)
        if not re.fullmatch(r"\d{8}T\d{6}Z", st) or (before_stamp and st >= before_stamp):
            continue
        full = Path(f).with_name(Path(f).stem + ".json.gz")
        try:
            rec = json.loads(gzip.decompress(full.read_bytes()))
            doc = _read_intel(Path(f).read_text(encoding="utf-8"))
        except Exception:   # noqa: BLE001  sem registro completo: não vale como origem
            continue
        if str(rec.get("kind", "")).lower() != "prospectivo":
            continue
        gen = _utc(rec.get("generated_utc"))
        starts = {g["id"]: _utc(g.get("start_utc")) for g in rec.get("games", [])}
        for g in (doc or {}).get("games", []):
            k = (g.get("an"), g.get("hn"))
            t0 = starts.get(g.get("id"))
            if k in seen or gen is None or t0 is None or not gen < t0:
                continue
            mode = Path(f).stem.split("_")[2]
            g["origem"] = dict(arquivo=Path(f).name, edicao=mode, stamp=st, gerado_utc=rec.get("generated_utc"), inicio_utc=g.get("start_utc") or str(t0))
            out.append(g); seen.add(k)
    return out


def _scrub_intel(html: str, extra=None) -> str:
    """Tira os campos experimentais da análise detalhada. Jogos de edições anteriores (extra) vão num bloco próprio, lido só pelo
    Motor BDH (a aba de análise detalhada continua mostrando apenas a execução atual)."""
    m = INTEL_RX.search(html)
    if m:
        doc = json.loads(gzip.decompress(base64.b64decode(m.group(2))))
        for g in doc.get("games", []):
            for p in g.get("players", []):
                for k in EXPERIMENTAL_PLAYER_KEYS:
                    p.pop(k, None)
        html = html[:m.start(2)] + _enc(doc) + html[m.end(2):]
    if extra:
        for g in extra:
            for p in g.get("players", []):
                for k in EXPERIMENTAL_PLAYER_KEYS:
                    p.pop(k, None)
        blk = f'<script type="text/plain" id="bdh-intel-motor" data-enc="gzip-b64">{_enc(dict(games=extra))}</script>\n'
        j = html.rfind("</body>")
        html = html[:j] + blk + html[j:] if j >= 0 else html + blk
    return html


def build(html: str, analise_ok: bool = True, extra=None) -> str:
    if D_OLD in html:   # sem ENXUTO (T-15): só a análise detalhada, sem guias por jogo
        html = html.replace(D_OLD, D_NEW, 1)
    html = _scrub_intel(html, extra)
    html = re.sub(r"<title>[^<]*</title>", "<title>Motor BDH</title>", html, count=1)
    css = (HERE / "motor.css").read_text(encoding="utf-8")
    js = (HERE / "motor.js").read_text(encoding="utf-8")
    flag = "" if analise_ok else "<script>window.BDH_MOTOR_SEM_ANALISE = true;</script>\n"
    blk = f"<!-- BDH:MOTOR inicio -->\n<style>{css}</style>\n{flag}<script>{js}</script>\n<!-- BDH:MOTOR fim -->\n"
    j = html.rfind("</body>")
    return html[:j] + blk + html[j:] if j >= 0 else html + blk


def _stamp(f):
    return Path(f).stem.rsplit("_", 1)[-1]


def source_page(day_dir, target, mode, stamp=None, since=None):
    """Origem amarrada à execução: nunca uma página de outro horário.
    - com stamp: só arquivos com exatamente esse stamp;
    - com since (arquivo marcador do início da execução): só arquivos gravados depois dele;
    - sem nenhum dos dois: None (não há como provar que a página é desta execução).
    Prefere a INTEL (ENXUTO + análise detalhada); sem ela, o ENXUTO da mesma execução, com analise_ok=False.
    Devolve (arquivo, analise_ok) ou (None, False)."""
    if not stamp and since is None:
        return None, False
    t0 = Path(since).stat().st_mtime if since is not None else None
    def cands(kind):
        fs = glob.glob(str(Path(day_dir) / f"BDH_{target}_{mode}_{kind}_*.html"))
        fs = [f for f in fs if re.fullmatch(r"\d{8}T\d{6}Z", _stamp(f))]
        if stamp:
            fs = [f for f in fs if _stamp(f) == stamp]
        if t0 is not None:
            fs = [f for f in fs if Path(f).stat().st_mtime > t0]
        return sorted(fs, key=_stamp)
    intel, lean = cands("INTEL"), cands("ENXUTO")
    if intel:
        return intel[-1], True
    if lean:
        return lean[-1], False
    return None, False


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--day-dir", required=True); ap.add_argument("--target", required=True); ap.add_argument("--mode", required=True)
    ap.add_argument("--stamp", help="stamp exato da execução")
    ap.add_argument("--since", help="arquivo marcador do início da execução (ex.: daily.log); só vale página gravada depois dele")
    z = ap.parse_args(argv)
    src, ok = source_page(z.day_dir, z.target, z.mode, z.stamp, z.since)
    if not src:
        print(json.dumps(dict(motor=None, motivo="nenhuma página INTEL ou ENXUTO desta execução; nada gerado"))); return None
    out = Path(z.day_dir) / f"BDH_{z.target}_{z.mode}_MOTOR_{_stamp(src)}.html"
    html = Path(src).read_text(encoding="utf-8")
    cur = _read_intel(html) if ok else None
    have = {(g.get("an"), g.get("hn")) for g in (cur or {}).get("games", [])}
    extra = pre_tip_games(z.day_dir, z.target, _stamp(src), have)
    out.write_text(build(html, analise_ok=ok, extra=extra), encoding="utf-8")
    print(json.dumps(dict(motor=str(out), origem=Path(src).name, analise_detalhada=ok,
                          jogos_de_edicao_anterior=[f"{g['an']}@{g['hn']} ← {g['origem']['arquivo']}" for g in extra])))
    return out


if __name__ == "__main__":
    main()
