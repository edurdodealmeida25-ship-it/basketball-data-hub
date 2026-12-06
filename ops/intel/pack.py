"""BDH · Inteligência esportiva — pacote de evidências para a IA (§18) e importação da interpretação estruturada.

Não há IA autorizada no GitHub Actions (nenhuma API paga nem assinatura nova sem aprovação). Por isso a rotina grava um
pacote compacto (BDH_<d>_<MODO>_INTEL_PACOTE_<stamp>.json) com os números já calculados pelo Python, o protocolo das 25
perguntas e o esquema de resposta. A interpretação é feita no Claude ou no ChatGPT e importada depois:

    python ops/intel/run.py importar --pack <PACOTE.json> --resposta <resposta.json> --out <pasta do dia>

A importação confere a estrutura (chaves existentes, classe válida, fontes citadas só entre as do pacote) e grava
BDH_<d>_<MODO>_INTEL_IA_<stamp>.json uma vez; a página passa a mostrar o texto da IA marcado como interpretação.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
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

INSTRUCTIONS = (
    "Você é o intérprete da camada de inteligência esportiva do BDH (NBA). Os números abaixo foram calculados em Python; não recalcule nem invente "
    "dados, notícias, tracking ou causalidade. Para cada item: (1) responda às perguntas 1–17 SÓ com a linha esportiva (sem olhar o bloco 'mercado'); "
    "(2) congele a conclusão esportiva; (3) só então responda 18–25 com o bloco 'mercado'. Analise Over e Under de forma simétrica; uma tese de Over "
    "rejeitada não vira Under automaticamente. Frequência histórica não é probabilidade calibrada. Sem evidência, escreva 'não é possível concluir'. "
    "Distinga dado observado, cálculo, interpretação e hipótese experimental. Cite em 'fontes' só chaves desta lista: " + ", ".join(SOURCES) + ". "
    "A classe integrada é uma de: " + "; ".join(INTEGRATED) + ". Ela não autoriza aposta.")

SCHEMA = {"protocol": PAR["protocol_version"], "pack_id": "<pack_id do pacote>", "interpreter": "<Claude|ChatGPT + versão>",
          "items": [{"key": "<thesis_id>", "sport": {str(i): "<resposta>" for i in range(1, 18)}, "sport_conclusion": "<texto>",
                     "levels_to_investigate": ["Over 12.5"], "market": {str(i): "<resposta>" for i in range(18, 26)},
                     "integrated_class": INTEGRATED[0], "evidence_for": ["..."], "evidence_against": ["..."],
                     "confirm_if": ["..."], "invalidate_if": ["..."], "sources": ["curva", "matriz"]}]}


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


def item(gm, pl, m, x, target):
    th = x["thesis"]
    mk = x.get("market") or {}
    sides = {}
    for s in ("Over", "Under"):
        t = th[s]
        sides[s] = dict(level=t.get("level"), classe=SPORT[t["cls"]], f_temporada=t.get("f"), f_L10=t.get("f10"), f_L5=t.get("f5"), n=t.get("n"),
                        ic90=[t.get("lo"), t.get("hi")], sinais=[f"[{f['w']}] {f['k']}: {f['t']}" for f in t["flags"]])
    W = x["identity"]["windows"]
    exc = x["exceptions"]
    return dict(
        key=f"{target}|{gm['id']}|{pl['pid']}|{m}", jogo=f"{gm['an']} @ {gm['hn']}", jogador=pl["n"], status=pl.get("status"), escalacao=pl.get("lineup"),
        metrica=ML[m], cobertura=pl.get("coverage"),
        linha_esportiva=dict(
            identidade=dict(temporada=W["temporada"], L10=W["L10"], L5=W["L5"], minutos=x["identity"]["minutes"]["temporada"],
                            estabilidade_minutos=x["identity"]["minutes_stability"], titular=x["identity"]["starter_rate"], tendencia=x["identity"]["trend"]["label"],
                            volume=x["identity"]["volume"]),
            niveis=dict(over=x["curve"]["over_level"], under=x["curve"]["under_level"], contexto=x["curve"]["context_zone"], atipico=x["curve"]["atypical_from"]),
            teses=sides,
            matriz=[dict(linha=r["title"], tipo=r["kind"], celulas={c["lab"]: dict(n=c["n"], **{f"f>{k}": v["f"] for k, v in c["lv"].items()}) for c in r["cells"]})
                    for r in x["matrix"]],
            hoje=x.get("today"),
            excecoes=dict(abaixo_do_over=[f"{e['d']} {e['v']} ({e['min']} min): {e['cls']}; " + "; ".join(f['t'] for f in e['f']) for e in exc["Over"]][:10],
                          acima_do_under=[f"{e['d']} {e['v']} ({e['min']} min): {e['cls']}; " + "; ".join(f['t'] for f in e['f']) for e in exc["Under"]][:10]),
            adversario=dict(relativa=x["opp"].get("rel"), semelhantes=(x["opp"].get("similar") or {}).get("txt"), h2h=x["opp"].get("h2h")),
            oportunidades=x.get("opportunity"), reacao=x["reaction"]["groups"],
            referencias=dict(v3=x["refs"].get("v3"), v3_min=x["refs"].get("v3_min"), v71_media=x["refs"].get("v71_mean"), v71_mediana=x["refs"].get("v71_med"),
                             v71_p_nos_niveis=x["refs"].get("v71_p_at"), selecao_v71=x["refs"].get("sel"), e1_min=pl.get("e1_min")),
            respostas_automaticas={k: v for k, v in x["answers"].items() if int(k) <= 17}),
        mercado=(dict(captura=mk.get("capture_utc"), tipo=mk.get("capture_kind"), linha=mk.get("line"), odd_over=mk.get("over"), odd_under=mk.get("under"),
                      sem_margem_over=mk.get("nv_over"), casas=[f"{b['book']} {b['line']} {b['over']}/{b['under']}" for b in mk.get("books", [])],
                      escada=[{k: z[k] for k in ("L", "f_over", "f10", "f5", "v71_over", "nv_over", "best_over", "best_under")} for z in mk.get("ladder", [])],
                      movimento=mk.get("movement"), desatualizada=mk.get("stale"),
                      lados={s: (mk.get("sides") or {}).get(s, {}).get("answers") for s in ("Over", "Under")},
                      classe_integrada={s: th[s].get("integrated") for s in ("Over", "Under")})
                 if mk.get("available") else "sem mercado gravado"))


def build(doc, max_per_game=8):
    target = doc["target_date"]
    items, priority = [], []
    for gm in doc["games"]:
        cand = []
        for pl in gm["players"]:
            for m, x in (pl.get("metrics") or {}).items():
                it = item(gm, pl, m, x, target)
                items.append(it)
                cand.append((_priority(x, pl), it["key"]))
        priority += [k for _, k in sorted(cand, key=lambda z: -z[0])[:max_per_game]]
    pid = f"{target}_{doc['mode']}_{doc['generated_utc'][:19].replace(':', '').replace('-', '')}"
    return dict(pack_id=pid, protocol=PAR["protocol_version"], params_hash=doc["params_hash"], target_date=target, mode=doc["mode"],
                generated_utc=doc["generated_utc"], instructions=INSTRUCTIONS, questions=QUESTIONS, response_schema=SCHEMA, sources=SOURCES,
                priority=priority, n_items=len(items), items=items,
                note="Universo completo da rodada. 'priority' = casos mais informativos por jogo para aprofundar primeiro (não é ranking de aposta).")


def validate(pack, resp):
    errs = []
    keys = {it["key"] for it in pack["items"]}
    if resp.get("protocol") != pack["protocol"]:
        errs.append(f"protocolo {resp.get('protocol')} ≠ {pack['protocol']}")
    if resp.get("pack_id") != pack["pack_id"]:
        errs.append(f"pack_id {resp.get('pack_id')} ≠ {pack['pack_id']}")
    ok = []
    for it in resp.get("items", []):
        e = []
        if it.get("key") not in keys:
            e.append("chave inexistente no pacote")
        if it.get("integrated_class") not in INTEGRATED:
            e.append(f"classe integrada inválida: {it.get('integrated_class')}")
        bad = [s for s in it.get("sources", []) if s not in SOURCES]
        if bad or not it.get("sources"):
            e.append(f"fontes inválidas ou ausentes: {bad}")
        miss = [str(i) for i in range(1, 18) if not str((it.get("sport") or {}).get(str(i), "")).strip()]
        if miss:
            e.append(f"perguntas esportivas sem resposta: {','.join(miss)}")
        if e:
            errs.append(f"{it.get('key')}: " + "; ".join(e))
        else:
            ok.append(it)
    return ok, errs


def import_response(pack_path, resp_path, out_dir, now=None):
    now = now or datetime.now(timezone.utc)
    pack = json.loads(Path(pack_path).read_text(encoding="utf-8"))
    resp = json.loads(Path(resp_path).read_text(encoding="utf-8"))
    ok, errs = validate(pack, resp)
    fo = Path(out_dir) / f"BDH_{pack['target_date']}_{pack['mode']}_INTEL_IA_{now:%Y%m%dT%H%M%SZ}.json"
    if fo.exists():
        raise SystemExit(f"{fo} já existe; nada foi sobrescrito")
    fo.write_text(json.dumps(dict(pack_id=pack["pack_id"], protocol=pack["protocol"], interpreter=resp.get("interpreter"), imported_utc=now.isoformat(),
                                  pack_file=Path(pack_path).name, accepted=len(ok), rejected=errs, items=ok), ensure_ascii=False, indent=1), encoding="utf-8")
    return fo, ok, errs


def merge_ai(doc, ia):
    """Coloca a interpretação importada em cada métrica (campo ai), sem tocar nos números."""
    by = {it["key"]: it for it in (ia or {}).get("items", [])}
    for gm in doc["games"]:
        for pl in gm["players"]:
            for m, x in (pl.get("metrics") or {}).items():
                k = f"{doc['target_date']}|{gm['id']}|{pl['pid']}|{m}"
                if k in by:
                    x["ai"] = dict(by[k], interpreter=ia.get("interpreter"), imported_utc=ia.get("imported_utc"))
    return doc


_ = METRICS
