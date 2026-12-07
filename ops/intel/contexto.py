"""BDH · Inteligência esportiva — contexto qualitativo importado (INTEL-1.1, P1 §9).

Informações investigadas fora do BDH (ChatGPT, Claude ou o próprio Eduardo): boletim, declarações de treinador, imprensa local,
rotação, restrição de minutos, retorno, estratégia, necessidade competitiva. Entram por arquivo JSON em intel/<d>/entrada/
(campo "etapa": "contexto"), são validadas e gravadas uma vez em records/intel/<d>/CONTEXTO_<importação>.json.

Nunca alteram projeções, teses automáticas, V3/V7.1, E1 ou seleções: aparecem na ficha e no pacote esportivo como contexto, com
fonte, horário, status (confirmado/esperado/rumor/hipótese) e confiança, e podem ser vinculadas a teses (key do item).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

TIPOS = ["lesão", "declaração", "imprensa local", "rotação", "restrição de minutos", "retorno", "estratégia", "contexto competitivo", "outro"]
STATUS = ["confirmado", "esperado", "rumor", "hipótese"]
CONF = ["alta", "média", "baixa"]

MODELO = {"etapa": "contexto", "target_date": "AAAA-MM-DD", "interpreter": "<ChatGPT|Claude|Eduardo + versão>",
          "items": [{"equipe": "MIA", "jogador": "Tyler Herro (ou vazio para a equipe)", "tipo": "|".join(TIPOS), "status": "|".join(STATUS),
                     "fonte": "<veículo/conta>", "url": "<link>", "publicado_utc": "<ISO 8601>", "coletado_utc": "<ISO 8601>",
                     "informacao": "<fato objetivo, sem opinião>", "interpretacao": "<leitura esportiva>", "confianca": "|".join(CONF),
                     "consequencias": ["<o que deve mudar: minutos, função, arremessos...>"], "teses": ["<key do item, opcional>"]}]}


def _ts(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def validate(resp):
    ok, errs = [], []
    if resp.get("etapa") != "contexto":
        return [], ["etapa deve ser 'contexto'"]
    if not str(resp.get("interpreter") or "").strip() or str(resp.get("interpreter")).startswith("<"):
        errs.append("intérprete não informado")
    for i, it in enumerate(resp.get("items") or []):
        e = []
        for f in ("fonte", "informacao", "interpretacao"):
            if len(str(it.get(f) or "").strip()) < 5:
                e.append(f"'{f}' vazio")
        if not (it.get("equipe") or it.get("jogador")):
            e.append("informe equipe ou jogador")
        if it.get("tipo") not in TIPOS:
            e.append(f"tipo '{it.get('tipo')}' inválido")
        if it.get("status") not in STATUS:
            e.append(f"status '{it.get('status')}' inválido ({'/'.join(STATUS)})")
        if it.get("confianca") not in CONF:
            e.append(f"confiança '{it.get('confianca')}' inválida")
        if _ts(it.get("publicado_utc") or it.get("coletado_utc")) is None:
            e.append("horário (publicado_utc ou coletado_utc) ausente ou inválido")
        if e:
            errs.append(f"item {i + 1} ({it.get('jogador') or it.get('equipe')}): " + "; ".join(e))
        else:
            ok.append(dict(it, id=hashlib.sha1(json.dumps(it, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]))
    return ok, errs


def import_file(path, book_dir, now=None):
    now = now or datetime.now(timezone.utc)
    raw = Path(path).read_text(encoding="utf-8")
    resp = json.loads(raw)
    ok, errs = validate(resp)
    day = resp.get("target_date")
    if not day or len(day) != 10:
        raise SystemExit("contexto sem target_date")
    d = Path(book_dir) / day
    d.mkdir(parents=True, exist_ok=True)
    sha = hashlib.sha256(raw.encode()).hexdigest()[:16]
    for f in d.glob("CONTEXTO_*.json"):
        if json.loads(f.read_text(encoding="utf-8")).get("resposta_sha256") == sha:
            raise SystemExit(f"{Path(path).name}: já importado em {f.name}")
    fo = d / f"CONTEXTO_{now:%Y%m%dT%H%M%SZ}.json"
    while fo.exists():
        fo = d / f"CONTEXTO_{now:%Y%m%dT%H%M%S}_{sha[:4]}Z.json"
    rec = dict(etapa="contexto", target_date=day, interpreter=resp.get("interpreter"), imported_utc=now.isoformat(), resposta_sha256=sha,
               arquivo=Path(path).name, accepted=len(ok), rejected=errs, items=ok,
               note="Contexto qualitativo: não altera projeções, teses automáticas nem seleções.")
    fo.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return fo, rec


def load(book_dir, day, before=None):
    """Itens aceitos do dia, importados até `before` (sem antecipar informação a uma edição anterior)."""
    out = []
    for f in sorted(Path(book_dir, day).glob("CONTEXTO_*.json")):
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except Exception:   # noqa: BLE001
            continue
        if before is not None and _ts(r.get("imported_utc")) and _ts(r["imported_utc"]) > before:
            continue
        for it in r.get("items", []):
            out.append(dict(it, importado_utc=r["imported_utc"], registro=f.name))
    return out


def attach(doc, items):
    """Liga cada item ao jogo pela sigla da equipe (ou pelo nome do jogador no universo)."""
    for gm in doc["games"]:
        names = {pl["n"] for pl in gm["players"]}
        gm["contexto"] = [it for it in items if it.get("equipe") in (gm["an"], gm["hn"]) or it.get("jogador") in names]
    return doc
