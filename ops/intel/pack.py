"""BDH · Inteligência esportiva — pacotes para a IA (§18) em duas etapas, validação e registro da interpretação.

Não há IA autorizada no GitHub Actions. A rotina grava pacotes compactos que podem ser interpretados no Claude ou no ChatGPT:

  1. PACOTE_ESPORTE (perguntas 1–17): só a linha esportiva, sem nenhum campo de mercado.
     A resposta importada é validada e congelada em records/intel/<d>/IA_ESPORTE_<MODO>_<edição>__<importação>.json.
  2. PACOTE_MERCADO (perguntas 18–25): gerado na importação da etapa 1, com a interpretação esportiva congelada + coletas da casa.
     A resposta vai para IA_MERCADO_... do mesmo jeito.

A validação confere protocolo, etapa, edição (pack_id), intérprete, chaves, duplicidades, perguntas obrigatórias, respostas
repetitivas, fontes e números (fatos citados, média × mediana, odds citadas e comparações, direção da linha, escalação esperada
× confirmada). Nada é sobrescrito; interpretação de uma edição nunca é associada automaticamente a outra.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from history import METRICS, ML, PAR
from thesis import INTEGRATED, SPORT

QUESTIONS = {
    "1": "Qual é seu comportamento habitual?", "2": "Quais níveis costuma alcançar?", "3": "A linha bate ganhando e perdendo?",
    "4": "Bate em jogos equilibrados e elásticos?", "5": "Bate contra defesas fortes e permissivas?", "6": "Depende de minutos, função ou companheiros específicos?",
    "7": "Depende de volume ou eficiência acima do habitual?", "8": "Por que não alcançou o nível em outros jogos?", "9": "Qual é a influência relativa do adversário?",
    "10": "O próximo jogo apresenta as condições necessárias?", "11": "Quais circunstâncias podem contrariar a tese?", "12": "Existe sustentação própria para o Under?",
    "13": "Quais níveis esportivos merecem investigação?", "14": "O V7.1 concorda ou contradiz a tese?", "15": "O E1 altera a interpretação?",
    "16": "Quais são as limitações e incertezas?", "17": "Qual é a conclusão esportiva?",
    "18": "A casa oferece os níveis identificados?", "19": "A linha principal exige produção habitual ou atípica?", "20": "A casa aparenta reagir excessivamente à fase recente?",
    "21": "Existe explicação esportiva para a divergência?", "22": "As casas concordam e a cotação está atualizada?", "23": "Qual linha e preço merecem acompanhamento?",
    "24": "O que invalida a avaliação de mercado?", "25": "Qual é a conclusão integrada?"}

SOURCES = ["curva", "matriz", "excecoes", "identidade", "adversario", "oportunidades", "reacao", "refs_v3_v71", "e1", "disponibilidade", "mercado"]

SPORT_Q = [str(i) for i in range(1, 18)]
MARKET_Q = [str(i) for i in range(18, 26)]
FILLER = {"idem", "ver acima", "vide acima", "n/a", "na", "-", "—", "nada", "mesmo que acima", "igual", "sem comentários", "ok"}
MIN_CHARS = 25
MARKET_WORDS = re.compile(r"\bodds?\b|linha da casa|sem margem|\bmercado\b|bookmaker|cota[cç][aã]o|\bcasas? de aposta|\bvig\b|\bCLV\b", re.I)

INSTR_SPORT = (
    "ETAPA 1 — INTERPRETAÇÃO ESPORTIVA (perguntas 1–17). Você é o intérprete da camada de inteligência esportiva do BDH (NBA). "
    "Este pacote NÃO contém preços: não procure nem cite odds, linhas de casas ou mercado. Os números foram calculados em Python; "
    "não recalcule, não invente dados, notícias, tracking ou causalidade. Para cada item responda às 17 perguntas com conteúdo próprio "
    "daquele jogador (respostas repetidas, genéricas ou 'idem' são rejeitadas). Analise Over e Under de forma simétrica; rejeitar o Over "
    "não cria Under. Frequência histórica não é probabilidade calibrada. Sem evidência, escreva 'não é possível concluir' e diga por quê. "
    "Diferencie média de mediana, escalação 'esperada' de 'confirmada' (use o campo fatos.escalacao) e dado observado de hipótese. "
    "Em 'numeros' cite pelo menos 2 fatos do item pela chave exata de 'fatos' e com o mesmo valor; todo número citado no texto como média ou "
    "mediana é conferido automaticamente. Em 'fontes' use só: {src}. Responda SOMENTE com um JSON no formato de 'response_schema'.")
INSTR_MARKET = (
    "ETAPA 2 — MERCADO (perguntas 18–25). A interpretação esportiva de cada item já está congelada em 'esportiva_congelada' e NÃO pode ser "
    "alterada: compare-a com o mercado gravado. Divergência não é valor. Sem probabilidade confiável, não declare vantagem econômica. "
    "Indique a linha esportiva a buscar mesmo que nenhuma casa a ofereça. Use 'fatos' para odds, casas, horário e direção do movimento "
    "da linha (fatos.direcao_linha); toda odd citada no texto é conferida contra as odds do item, e comparações 'maior/menor que' também. "
    "Em 'numeros' cite pelo menos 2 fatos pela chave exata. 'classe_integrada' é uma de: {cls}. Ela não autoriza aposta. "
    "Responda SOMENTE com um JSON no formato de 'response_schema'.")

SCHEMA_SPORT = {"etapa": "esporte", "protocol": PAR["protocol_version"], "pack_id": "<pack_id do pacote>", "interpreter": "<Claude|ChatGPT + versão>",
                "items": [{"key": "<key do item>", "respostas": {q: "<resposta própria>" for q in SPORT_Q}, "conclusao_esportiva": "<texto>",
                           "niveis_investigar": ["Over 12.5"], "a_favor": ["..."], "contra": ["..."], "confirmar_se": ["..."], "invalidar_se": ["..."],
                           "numeros": [{"fato": "mediana_temporada", "valor": 14.0}], "fontes": ["curva", "matriz"]}]}
SCHEMA_MARKET = {"etapa": "mercado", "protocol": PAR["protocol_version"], "pack_id": "<pack_id do pacote de mercado>", "interpreter": "<Claude|ChatGPT + versão>",
                 "items": [{"key": "<key do item>", "respostas": {q: "<resposta própria>" for q in MARKET_Q}, "classe_integrada": INTEGRATED[0],
                            "linha_acompanhar": "Over 12.5 a partir de 1.90 (ou 'nenhuma')", "invalidar_se": ["..."],
                            "numeros": [{"fato": "linha_principal", "valor": 14.5}], "fontes": ["mercado", "curva"]}]}



def _priority(x, pl):
    th = x["thesis"]
    mk = x.get("market") or {}
    score = 0
    for s in ("Over", "Under"):
        c = th[s]["cls"]
        score += {"A": 3, "B": 2, "C": 2, "D": 3, "E": 2, "F": 0}[c]
        if th[s].get("integrated") in ("Tese fundamentada para investigação", "Alerta ou contradição material"):
            score += 3
    if mk.get("available"):
        score += 2
    if x["refs"].get("sel"):
        score += 2
    if not pl.get("projected"):
        score += 1
    return score


def _lineup_status(pl):
    s = str(pl.get("lineup") or "")
    if not s:
        return "não publicada"
    return "confirmada" if "confirm" in s.lower() else "esperada"


def sport_facts(pl, x):
    """Números de referência do item (só esporte). A validação confere contra eles."""
    F = {}
    for w, lab in (("temporada", "temporada"), ("L10", "L10"), ("L5", "L5")):
        z = x["identity"]["windows"].get(w) or {}
        F[f"media_{lab}"], F[f"mediana_{lab}"], F[f"jogos_{lab}"] = z.get("mean"), z.get("med"), z.get("n")
    mi = x["identity"]["minutes"].get("temporada") or {}
    F["minutos_media_temporada"], F["minutos_mediana_temporada"] = mi.get("mean"), mi.get("med")
    for s in ("Over", "Under"):
        t = x["thesis"][s]
        k = s.lower()
        F[f"nivel_{k}"], F[f"f_{k}_temporada"], F[f"f_{k}_L10"], F[f"f_{k}_L5"], F[f"n_{k}"] = t.get("level"), t.get("f"), t.get("f10"), t.get("f5"), t.get("n")
    r = x["refs"]
    F.update(v3=r.get("v3"), v3_min=r.get("v3_min"), v71_media=r.get("v71_mean"), v71_mediana=r.get("v71_med"), e1_min=pl.get("e1_min"))
    F["escalacao"] = _lineup_status(pl)
    F["status_boletim"] = pl.get("status")
    return {k: v for k, v in F.items() if v is not None}


def market_facts(mk):
    F = {}
    if not mk.get("available"):
        return F
    F.update(linha_principal=mk.get("line"), odd_over=mk.get("over"), odd_under=mk.get("under"), sem_margem_over=mk.get("nv_over"),
             casas_na_linha=mk.get("books_same_line"), casas=mk.get("n_books"), captura_utc=mk.get("capture_utc"), minutos_desde_captura=mk.get("age_min"),
             desatualizada=bool(mk.get("stale")))
    mv = mk.get("movement") or {}
    if mv:
        F.update(linha_inicial_bdh=mv.get("first_line"), odd_over_inicial=mv.get("first_over"), odd_under_inicial=mv.get("first_under"),
                 captura_inicial_utc=mv.get("first_utc"))
        d = (mv.get("last_line") or 0) - (mv.get("first_line") or 0)
        F["direcao_linha"] = "subiu" if d > 0 else ("caiu" if d < 0 else "estável")
    else:
        F["direcao_linha"] = "sem movimento medido (uma captura)"
    for z in mk.get("ladder", []):
        L = z["L"]
        F[f"melhor_over_{L}"], F[f"melhor_under_{L}"] = z.get("best_over"), z.get("best_under")
    for b in mk.get("books", []):
        F[f"{b['book']}_over_{b['line']}"], F[f"{b['book']}_under_{b['line']}"] = b.get("over"), b.get("under")
    return {k: v for k, v in F.items() if v is not None}


def _key(target, gm, pl, m):
    return f"{target}|{gm['id']}|{pl['pid']}|{m}"


def sport_item(gm, pl, m, x, target):
    th = x["thesis"]
    sides = {}
    for s in ("Over", "Under"):
        t = th[s]
        sides[s] = dict(nivel=t.get("level"), classe_automatica=SPORT[t["cls"]], f_temporada=t.get("f"), f_L10=t.get("f10"), f_L5=t.get("f5"), n=t.get("n"),
                        ic90=[t.get("lo"), t.get("hi")], sinais=[f"[{f['w']}] {f['k']}: {f['t']}" for f in t["flags"]])
    exc = x["exceptions"]
    exf = lambda arr: [f"{e['d']} {e['v']} ({e['min']} min): {e['cls']}; " + "; ".join(f['t'] for f in e['f']) for e in arr][:8]   # noqa: E731
    return dict(
        key=_key(target, gm, pl, m), jogo=f"{gm['an']} @ {gm['hn']}", inicio_utc=gm["start_utc"], jogador=pl["n"], metrica=ML[m], cobertura=pl.get("coverage"),
        fatos=sport_facts(pl, x),
        identidade=dict(janelas=x["identity"]["windows"], estabilidade_minutos=x["identity"]["minutes_stability"], titular=x["identity"]["starter_rate"],
                        tendencia=x["identity"]["trend"]["label"], volume=x["identity"]["volume"]),
        curva=dict(over=x["curve"]["over_level"], under=x["curve"]["under_level"], contexto=x["curve"]["context_zone"], atipico=x["curve"]["atypical_from"]),
        teses_automaticas=sides,
        matriz=[dict(linha=r["title"], tipo=r["kind"], celulas={c["lab"]: dict(n=c["n"], **{f"f>{k}": v["f"] for k, v in c["lv"].items()}) for c in r["cells"]})
                for r in x["matrix"]],
        hoje=x.get("today"), excecoes=dict(abaixo_do_over=exf(exc["Over"]), acima_do_under=exf(exc["Under"])),
        adversario=dict(relativa=x["opp"].get("rel"), semelhantes=(x["opp"].get("similar") or {}).get("txt"), h2h=x["opp"].get("h2h")),
        oportunidades=x.get("opportunity"), reacao=x["reaction"]["groups"],
        referencias=dict(selecao_v71=x["refs"].get("sel"), v71_p_nos_niveis=x["refs"].get("v71_p_at")))


def market_item(gm, pl, m, x, target, frozen):
    mk = x.get("market") or {}
    th = x["thesis"]
    base = dict(key=_key(target, gm, pl, m), jogo=f"{gm['an']} @ {gm['hn']}", inicio_utc=gm["start_utc"], jogador=pl["n"], metrica=ML[m],
                esportiva_congelada=frozen, niveis_automaticos={s: th[s].get("level") for s in ("Over", "Under")})
    if not mk.get("available"):
        return dict(base, fatos={k: v for k, v in sport_facts(pl, x).items() if "media" in k or k == "escalacao"}, mercado="sem mercado gravado nesta edição")
    sf = {k: v for k, v in sport_facts(pl, x).items() if "media" in k or k in ("escalacao", "status_boletim", "nivel_over", "nivel_under")}
    return dict(base, fatos=dict(sf, **market_facts(mk)), mercado=dict(
        escada=[{k: z[k] for k in ("L", "f_over", "f10", "f5", "push", "v71_over", "nv_over", "best_over", "best_under", "books")} for z in mk.get("ladder", [])],
        movimento=mk.get("movement"), e1_min=pl.get("e1_min"),
        lados={s: {k: (mk.get("sides") or {}).get(s, {}).get(k) for k in ("line", "requirement", "f_hist", "p_house", "v71", "div_pp", "odd", "chase_recent", "offered")}
               for s in ("Over", "Under")},
        classe_integrada_automatica={s: th[s].get("integrated") for s in ("Over", "Under")}))


def _sha(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def edition_stamp(doc):
    return doc.get("edition_stamp") or doc["generated_utc"][:19].replace(":", "").replace("-", "") + "Z"


def _iter(doc):
    for gm in doc["games"]:
        for pl in gm["players"]:
            for m, x in (pl.get("metrics") or {}).items():
                yield gm, pl, m, x


def build_sport(doc, max_per_game=6, skip=None):
    """Pacote ESPORTE: só a linha esportiva (sem nenhum campo de mercado), casos prioritários de cada jogo.
    skip = thesis_ids mantidos desde a edição anterior que já têm interpretação (não são reinterpretados)."""
    target, skip = doc["target_date"], skip or set()
    total, kept = 0, []
    by_game = {}
    for gm, pl, m, x in _iter(doc):
        total += 1
        k = _key(target, gm, pl, m)
        if k in skip:
            kept.append(k)
            continue
        by_game.setdefault(gm["id"], []).append((_priority(x, pl), gm, pl, m, x))
    items = []
    for gid, c in by_game.items():
        for _, gm, pl, m, x in sorted(c, key=lambda z: -z[0])[:max_per_game]:
            items.append(sport_item(gm, pl, m, x, target))
    stamp = edition_stamp(doc)
    pk = dict(etapa="esporte", pack_id=f"{target}_{doc['mode']}_{stamp}_ESPORTE", protocol=PAR["protocol_version"], params_hash=doc["params_hash"],
              target_date=target, mode=doc["mode"], edition_stamp=stamp, kind=doc.get("kind"), sport_hash=doc.get("sport_hash"),
              generated_utc=doc["generated_utc"], instructions=INSTR_SPORT.format(src=", ".join(SOURCES)),
              questions={q: QUESTIONS[q] for q in SPORT_Q}, response_schema=SCHEMA_SPORT, sources=SOURCES, n_universo=total, n_items=len(items),
              mantidas_sem_reinterpretar=kept, items=items,
              note="Casos mais informativos de cada jogo (não é ranking de aposta). O universo completo está na aba Inteligência e no INTEL.json.gz.")
    pk["pack_sha256"] = _sha(pk["items"])
    assert not any(MARKET_KEYS & set(json.dumps(i, default=str).split('"')) for i in items), "campo de mercado no pacote esportivo"
    return pk


MARKET_KEYS = {"mk", "market", "mercado", "nv_over", "odd", "odd_over", "best_over", "p_house", "integrated"}


def build_market(doc, sport_rec):
    """Pacote MERCADO: interpretação esportiva congelada (registro gravado) + coletas da casa da mesma edição."""
    target = doc["target_date"]
    fz = {it["key"]: dict(conclusao=it["conclusao_esportiva"], niveis=it.get("niveis_investigar"), invalidar_se=it.get("invalidar_se"),
                          registro=it.get("registro") or sport_rec["record_file"], importada_utc=it.get("importada_utc") or sport_rec["imported_utc"])
          for it in sport_rec["items"]}
    items = [market_item(gm, pl, m, x, target, fz[_key(target, gm, pl, m)]) for gm, pl, m, x in _iter(doc) if _key(target, gm, pl, m) in fz]
    stamp = edition_stamp(doc)
    pk = dict(etapa="mercado", pack_id=f"{target}_{doc['mode']}_{stamp}_MERCADO", sport_pack_id=sport_rec["pack_id"], sport_record=sport_rec["record_file"],
              protocol=PAR["protocol_version"], target_date=target, mode=doc["mode"], edition_stamp=stamp, kind=doc.get("kind"),
              generated_utc=datetime.now(timezone.utc).isoformat(), instructions=INSTR_MARKET.format(cls="; ".join(INTEGRATED)),
              questions={q: QUESTIONS[q] for q in MARKET_Q}, response_schema=SCHEMA_MARKET, sources=SOURCES, n_items=len(items), items=items)
    pk["pack_sha256"] = _sha(pk["items"])
    return pk


# ------------------------------------------------------------------ validação
NUM = r"(\d+(?:[.,]\d+)?)"
# o número precisa vir no mesmo trecho: não atravessa vírgula, '|' ou parênteses nem outra estatística ('pela mediana, dispersão 5,22')
RX_MEAN = re.compile(r"\b(média|mediana)\b(?:(?!\b(?:dispers\w*|desvio|amplitude|intervalo|IC)\b)[^0-9.;,|()]){0,40}?(?<![VvEe])" + NUM, re.I)   # ignora 'V7.1', 'E1'
RX_MIN_CTX = re.compile(r"\bmin(?:utos?)?\b[^0-9;|]{0,4}\(?\s*$", re.I)   # '28 min (mediana 24)': a mediana é de minutos


def _tol(val):
    """Tolerância pela precisão citada: '24' cobre 23,5–24,5; '23,6' cobre ±0,05."""
    dec = len(re.split(r"[.,]", val)[1]) if re.search(r"[.,]", val) else 0
    return 0.5 * 10 ** -dec + 0.001

RX_ODD = re.compile(r"(?<![\d.,])([1-9][.,]\d{2,3})(?![\d])")
RX_CMP = re.compile(r"([1-9][.,]\d{2,3})\s*(?:é\s+|está\s+)?(maior|melhor|superior|acima|menor|pior|inferior|abaixo)\s+(?:que|do que|de)\s+(?:a\s+|o\s+)?(?:odd\s+|preço\s+)?(?:de\s+)?([1-9][.,]\d{2,3})", re.I)
RX_DIR = re.compile(r"linha[^.;]{0,30}?\b(subiu|caiu|desceu|recuou|baixou|aumentou|estável|manteve|parada)\b", re.I)
RX_CONF = re.compile(r"(escala[cç][aã]o|titularidade|quinteto|titular)[^.;]{0,25}?\bconfirmad[oa]s?\b|\bconfirmad[oa]s?\b[^.;]{0,12}(como\s+)?titular", re.I)


def _f(s):
    return float(str(s).replace(",", "."))


def _num_ok(fact, v):
    if isinstance(fact, bool) or not isinstance(fact, (int, float)):
        return str(fact).strip().lower() == str(v).strip().lower()
    try:
        v = float(v)
    except (TypeError, ValueError):
        return False
    if abs(fact - v) <= 0.051:
        return True
    return 0 <= fact <= 1 and abs(fact * 100 - v) <= 0.6   # proporção citada em %


def check_text(it, text, etapa):
    """Conferências numéricas automáticas do texto livre contra os fatos do item."""
    F = it.get("fatos") or {}
    e = []
    num = {k: v for k, v in F.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
    mins = {k: v for k, v in num.items() if "minutos" in k}
    means = {k: v for k, v in num.items() if "media" in k and "mediana" not in k and k not in mins}
    meds = {k: v for k, v in num.items() if "mediana" in k and k not in mins}
    for m in RX_MEAN.finditer(text):
        kind, val = m.group(1), m.group(2)
        x, tol = _f(val), _tol(val)
        if RX_MIN_CTX.search(text[max(0, m.start() - 12):m.start()]):   # estatística de minutos: confere com os campos de minutos
            mown = {k: v for k, v in mins.items() if ("mediana" in k) == (kind.lower() == "mediana")}
            if mown and not any(abs(x - v) <= tol for v in mown.values()):
                e.append(f"'{kind} {val}' (minutos) não confere com nenhuma {kind.lower()} de minutos do item")
            continue
        own, other = (means, meds) if kind.lower() == "média" else (meds, means)
        if own and not any(abs(x - v) <= tol for v in own.values()):
            if any(abs(x - v) <= tol for v in other.values()):
                e.append(f"'{kind} {val}' é o valor da {'mediana' if kind.lower() == 'média' else 'média'} (média × mediana trocadas)")
            elif x > 3:   # números pequenos costumam ser diferenças, não a própria média
                e.append(f"'{kind} {val}' não confere com nenhuma {kind.lower()} do item")
    if RX_CONF.search(text) and F.get("escalacao") != "confirmada":
        e.append(f"texto diz escalação/titularidade confirmada, mas o dado é '{F.get('escalacao', 'não publicada')}'")
    if etapa == "mercado":
        odds = [v for k, v in F.items() if isinstance(v, (int, float)) and ("odd" in k or "melhor_" in k or "_over_" in k or "_under_" in k)]
        for o in RX_ODD.findall(text):
            x = _f(o)
            if 1.0 < x < 10 and odds and not any(abs(x - v) <= 0.006 for v in odds):
                e.append(f"odd {o} não está entre as odds gravadas do item")
        for a, rel, b in RX_CMP.findall(text):
            x, y = _f(a), _f(b)
            up = rel.lower() in ("maior", "melhor", "superior", "acima")
            if (up and not x > y) or (not up and not x < y):
                e.append(f"comparação incorreta: {a} {rel} que {b}")
        d = F.get("direcao_linha")
        for w in RX_DIR.findall(text):
            w = w.lower()
            said = "subiu" if w in ("subiu", "aumentou") else "caiu" if w in ("caiu", "desceu", "recuou", "baixou") else "estável"
            if d and said != d and not d.startswith("sem movimento"):
                e.append(f"direção da linha: texto diz '{w}', o registro diz '{d}'")
            if d and d.startswith("sem movimento") and said != "estável":
                e.append(f"direção da linha: texto diz '{w}', mas só há uma captura")
    elif MARKET_WORDS.search(text):
        e.append(f"interpretação esportiva cita mercado ('{MARKET_WORDS.search(text).group(0)}')")
    return e


def validate(pack, resp):
    """Confere protocolo, etapa, pacote, intérprete, chaves, duplicidades, perguntas, repetição, fontes e números."""
    errs = []
    etapa = pack.get("etapa")
    Q = SPORT_Q if etapa == "esporte" else MARKET_Q
    if resp.get("protocol") != pack["protocol"]:
        errs.append(f"protocolo {resp.get('protocol')} ≠ {pack['protocol']}")
    if resp.get("etapa") != etapa:
        errs.append(f"etapa '{resp.get('etapa')}' ≠ '{etapa}'")
    if resp.get("pack_id") != pack["pack_id"]:
        errs.append(f"pack_id {resp.get('pack_id')} ≠ {pack['pack_id']} (edição diferente)")
    if not str(resp.get("interpreter") or "").strip() or str(resp.get("interpreter", "")).startswith("<"):
        errs.append("intérprete não informado")
    if errs:
        return [], errs
    P = {it["key"]: it for it in pack["items"]}
    seen, ok = set(), []
    R = resp.get("items") or []
    # preenchimento repetitivo entre itens: mesma resposta à mesma pergunta em mais da metade dos itens
    rep, U = set(), list({it.get("key"): it for it in reversed(R) if it.get("key") in P}.values())
    if len(U) >= 3:
        for q in Q:
            c = Counter(str((it.get("respostas") or {}).get(q, "")).strip().lower() for it in U)
            t, n = c.most_common(1)[0]
            if t and n > max(2, len(U) / 2):
                rep.add(q)
    for it in R:
        k, e = it.get("key"), []
        if k not in P:
            errs.append(f"{k}: chave inexistente no pacote")
            continue
        if k in seen:
            errs.append(f"{k}: item duplicado na resposta")
            continue
        seen.add(k)
        A = it.get("respostas") or {}
        miss = [q for q in Q if len(str(A.get(q, "")).strip()) < MIN_CHARS or str(A.get(q, "")).strip().lower() in FILLER]
        if miss:
            e.append(f"perguntas sem resposta efetiva (vazias, curtas ou 'idem'): {','.join(miss)}")
        c = Counter(str(v).strip().lower() for v in A.values() if str(v).strip())
        if c and c.most_common(1)[0][1] >= 3:
            e.append("a mesma resposta repetida em 3 ou mais perguntas")
        if rep:
            e.append(f"resposta idêntica à de outros itens nas perguntas {','.join(sorted(rep, key=int))} (preenchimento repetitivo)")
        extra = [q for q in A if q not in Q]
        if extra:
            e.append(f"perguntas fora desta etapa: {','.join(extra)}")
        bad = [s for s in it.get("fontes", []) if s not in SOURCES]
        if bad or not it.get("fontes"):
            e.append(f"fontes inválidas ou ausentes: {bad}")
        F = P[k].get("fatos") or {}
        nums = it.get("numeros") or []
        if len(nums) < 2:
            e.append("cite pelo menos 2 fatos em 'numeros'")
        for nmr in nums:
            f = nmr.get("fato")
            if f not in F:
                e.append(f"fato '{f}' não existe no item")
            elif not _num_ok(F[f], nmr.get("valor")):
                e.append(f"fato '{f}': citado {nmr.get('valor')}, registro {F[f]}")
        if etapa == "esporte":
            if len(str(it.get("conclusao_esportiva", "")).strip()) < MIN_CHARS:
                e.append("conclusão esportiva ausente")
            for f in ("a_favor", "contra", "invalidar_se"):
                if not it.get(f):
                    e.append(f"'{f}' vazio")
            text = " ".join([*map(str, A.values()), str(it.get("conclusao_esportiva", "")), *map(str, it.get("a_favor", [])), *map(str, it.get("contra", []))])
        else:
            if it.get("classe_integrada") not in INTEGRATED:
                e.append(f"classe integrada inválida: {it.get('classe_integrada')}")
            if not str(it.get("linha_acompanhar", "")).strip():
                e.append("'linha_acompanhar' vazio (use 'nenhuma' se for o caso)")
            for bad_k in ("conclusao_esportiva", "niveis_investigar"):
                if bad_k in it:
                    e.append(f"'{bad_k}' não pode ser alterado na etapa de mercado")
            text = " ".join([*map(str, A.values()), str(it.get("linha_acompanhar", ""))])
        e += check_text(P[k], text, etapa)
        if e:
            errs.append(f"{k} ({P[k]['jogador']} · {P[k]['metrica']}): " + "; ".join(e))
        else:
            ok.append(it)
    return ok, errs


# ------------------------------------------------------------------ registro da interpretação
def _book_records(book_dir, target, mode, stamp):
    f = Path(book_dir) / target / f"TESES_{mode}_{stamp}.jsonl.gz"
    if not f.exists():
        return {}
    import gzip
    with gzip.open(f, "rt", encoding="utf-8") as fh:
        return {r["thesis_id"]: r for r in map(json.loads, fh)}


def import_response(pack_path, resp_path, book_dir, now=None):
    """Valida e grava a interpretação (uma vez, nunca sobrescreve) em records/intel/<d>/IA_<ETAPA>_<MODO>_<edição>__<importação>.json.
    Cada item fica ligado à edição, ao pacote (hash), ao registro do livro, aos lados/níveis/preços e ao horário efetivo da importação."""
    now = now or datetime.now(timezone.utc)
    pack = json.loads(Path(pack_path).read_text(encoding="utf-8"))
    raw = Path(resp_path).read_text(encoding="utf-8")
    resp = json.loads(raw)
    ok, errs = validate(pack, resp)
    target, mode, stamp, etapa = pack["target_date"], pack["mode"], pack["edition_stamp"], pack["etapa"]
    d = Path(book_dir) / target
    d.mkdir(parents=True, exist_ok=True)
    fo = d / f"IA_{etapa.upper()}_{mode}_{stamp}__{now:%Y%m%dT%H%M%SZ}.json"
    if fo.exists() and resp_path and any(json.loads(f.read_text(encoding="utf-8")).get("resposta_sha256") == hashlib.sha256(raw.encode()).hexdigest()[:16]
                                         for f in d.glob("IA_*.json")):
        raise SystemExit(f"{fo} já existe; nada foi sobrescrito")
    while fo.exists():   # outra resposta importada no mesmo segundo: novo arquivo, nunca sobrescreve
        now = now + timedelta(seconds=1)
        fo = d / f"IA_{etapa.upper()}_{mode}_{stamp}__{now:%Y%m%dT%H%M%SZ}.json"
    BR = _book_records(book_dir, target, mode, stamp)
    P = {it["key"]: it for it in pack["items"]}
    items = []
    for it in ok:
        p, br = P[it["key"]], BR.get(it["key"]) or {}
        start = pd_ts(p["inicio_utc"])
        temporal = "reconstruído" if pack.get("kind") == "reconstruído" else ("prospectivo" if now < start else "pós-início (não entra na auditoria pré-jogo)")
        F = p.get("fatos") or {}
        ctx = dict(niveis={s: (br.get("sides") or {}).get(s, {}).get("level") for s in ("Over", "Under")},
                   preco=None if etapa == "esporte" else dict(linha=F.get("linha_principal"), odd_over=F.get("odd_over"), odd_under=F.get("odd_under"),
                                                               captura_utc=F.get("captura_utc")))
        items.append(dict(it, record_id=br.get("record_id"), temporal=temporal, inicio_utc=p["inicio_utc"], jogador=p["jogador"], metrica=p["metrica"], **ctx))
    rec = dict(etapa=etapa, pack_id=pack["pack_id"], pack_sha256=pack.get("pack_sha256"), resposta_sha256=hashlib.sha256(raw.encode()).hexdigest()[:16],
               protocol=pack["protocol"], target_date=target, mode=mode, edition_stamp=stamp, kind=pack.get("kind"), sport_pack_id=pack.get("sport_pack_id"),
               sport_record=pack.get("sport_record"), interpreter=resp.get("interpreter"), imported_utc=now.isoformat(), pack_file=Path(pack_path).name,
               record_file=fo.name, accepted=len(items), rejected=errs, items=items)
    fo.write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return fo, rec


def pd_ts(s):
    return datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(timezone.utc)


def load_ia(book_dir, target):
    """Todas as interpretações gravadas do dia (todas as versões, em ordem de importação)."""
    out = []
    for f in sorted(Path(book_dir, target).glob("IA_*.json"), key=lambda p: p.name.split("__")[-1]):
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except Exception:   # noqa: BLE001
            pass
    return out


def merge_ai(doc, recs):
    """Interpretações da MESMA edição entram como 'ai' (esporte + mercado, última importação de cada etapa).
    Interpretações de edições anteriores NÃO são associadas: aparecem como 'ai_prev', rotuladas com a edição de origem."""
    target, stamp = doc["target_date"], edition_stamp(doc)
    cur, prev = {}, {}
    for r in recs or []:
        for it in r.get("items", []):
            v = dict(it, etapa=r["etapa"], interpreter=r.get("interpreter"), imported_utc=r.get("imported_utc"), edicao=f"{r['mode']} {r['edition_stamp']}",
                     registro=r.get("record_file"))
            if r["mode"] == doc["mode"] and r["edition_stamp"] == stamp:
                cur.setdefault(it["key"], {})[r["etapa"]] = v
            elif r["edition_stamp"] < stamp:
                prev.setdefault(it["key"], {})[r["etapa"]] = v
    for gm, pl, m, x in _iter(doc):
        k = _key(target, gm, pl, m)
        x.pop("ai", None)
        x.pop("ai_prev", None)
        if k in cur:
            x["ai"] = cur[k]
        elif k in prev:
            x["ai_prev"] = prev[k]
    return doc


_ = METRICS

