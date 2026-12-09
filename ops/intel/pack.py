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
    "24": "O que invalida a avaliação de mercado?", "25": "Qual é a conclusão integrada?",
    # INTEL-1.1 (§10): origem da divergência, respondidas na etapa 2 para cada tese relevante
    "26": "Qual mecanismo esportivo sustenta a leitura?", "27": "Qual informação pode estar sendo interpretada incorretamente pelo mercado?",
    "28": "Existe evidência de precificação inadequada ou apenas divergência?", "29": "O diferencial está nos dados, na interpretação, no contexto ou no preço?",
    "30": "Qual é a principal evidência contrária?", "31": "Como podemos verificar prospectivamente essa hipótese?"}

SOURCES = ["curva", "matriz", "excecoes", "identidade", "adversario", "oportunidades", "reacao", "refs_v3_v71", "e1", "disponibilidade", "mercado",
           "zonas", "adversarios_anteriores"]   # INTEL-1.2: zonas (pbp ESPN, descritivo) e calendário dos adversários anteriores

# INTEL-1.1: 14 (V7.1) e 15 (E1) saem da leitura esportiva e vão para a etapa 2 (comparação com motores e mercado), depois do congelamento
SPORT_Q = [str(i) for i in range(1, 14)] + ["16", "17"]
MARKET_Q = ["14", "15"] + [str(i) for i in range(18, 32)]
MECH = ["exposição", "oportunidade coletiva", "participação", "volume", "eficiência", "roteiro", "função", "redistribuição", "inconclusivo"]
DIRS = ["sobe", "cai", "estável", "incerto"]
COMP = ["exposicao", "oportunidade", "participacao", "eficiencia"]
TRI_DEC = ["aprofundar", "monitorar", "descartar"]
SIDES = ["Over", "Under", "nenhum"]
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
    "Este pacote também NÃO traz V3, V7.1 nem E1: a leitura esportiva é independente dos motores (a comparação vem na etapa 2). "
    "Pergunte sempre: o histórico usado representa o jogador que entra hoje? Use 'regime' (mudança de função), 'oportunidades' "
    "(exposição × oportunidade × participação × eficiência), 'redistribuicao' e 'contexto_qualitativo' quando houver; proxies são proxies. "
    "Em 'tese' registre, de forma estruturada, o que você antecipa (lado, nível, mecanismo principal, direção esperada de cada componente, "
    "condições, contradições, critérios de invalidação, evidências e dados ausentes): é isso que a auditoria confere depois do jogo. "
    "Em 'numeros' cite pelo menos 2 fatos do item pela chave exata de 'fatos' e com o mesmo valor; todo número citado no texto como média ou "
    "mediana é conferido automaticamente. Em 'fontes' use só: {src}. "
    "Depois dos itens, revise a lista compacta 'triagem' (casos não aprofundados, com a decisão automática) e devolva em 'triagem.excecoes' "
    "só os casos que merecem outra decisão (aprofundar, monitorar ou descartar), com lado, nível, mecanismo e motivo; os demais ficam com a "
    "decisão automática e contam como revisados em bloco se 'triagem.revisada' = true. Responda SOMENTE com um JSON no formato de 'response_schema'.")
INSTR_MARKET = (
    "ETAPA 2 — MOTORES E MERCADO (perguntas 14, 15 e 18–31). A interpretação esportiva de cada item já está congelada em 'esportiva_congelada' "
    "e NÃO pode ser alterada: compare-a primeiro com V3/V7.1/E1 ('motores') e depois com o mercado gravado. Divergência não é valor. "
    "Sem probabilidade confiável, não declare vantagem econômica. Avalie a linha REAL oferecida pela própria frequência dela ('linhas'), sem "
    "transportar a sustentação de um nível esportivo mais favorável. 'odd_consenso_fonte_nao_e_preco_*' é a referência da fonte (não é preço "
    "de nenhuma casa); 'melhor_atual_*' é o melhor preço de uma casa na ÚLTIMA captura válida, com 'casa_melhor_atual_*' e a idade da própria "
    "cotação ('idade_melhor_atual_*_min'); só entram cotações executáveis (idade própria dentro do limite, oferta não retirada: 'estado_oferta', 'cotacoes_fora_da_mesa'); "
    "'melhor_historico_dia_*' é só histórico (pode ter sido retirado) e 'linha_*_retirada' marca linha que "
    "sumiu da última captura. Sem margem só com os dois lados da mesma casa e linha. Veja 'idade_cotacao_min' (idade da captura no momento "
    "em que este pacote foi gerado). Não invente odds ou linhas alternativas não capturadas: ausência na coleta não é inexistência na casa. "
    "Indique a linha esportiva a buscar mesmo que nenhuma casa a ofereça. Use 'fatos' para odds, casas, horário e direção do movimento "
    "da linha (fatos.direcao_linha); toda odd citada no texto é conferida contra as odds do item, e comparações 'maior/menor que' também. "
    "Em 'numeros' cite pelo menos 2 fatos pela chave exata. 'classe_integrada' é uma de: {cls}. Ela não autoriza aposta. "
    "Responda SOMENTE com um JSON no formato de 'response_schema'.")

SCHEMA_SPORT = {"etapa": "esporte", "protocol": PAR["protocol_version"], "pack_id": "<pack_id do pacote>", "pack_sha256": "<pack_sha256 do pacote, copiado exatamente>", "interpreter": "<Claude|ChatGPT + versão>",
                "interpretado_utc": "<horário em que a interpretação foi feita, ISO 8601>",
                "items": [{"key": "<key do item>", "respostas": {q: "<resposta própria>" for q in SPORT_Q}, "conclusao_esportiva": "<texto>",
                           "niveis_investigar": ["Over 12.5"], "a_favor": ["..."], "contra": ["..."], "confirmar_se": ["..."], "invalidar_se": ["..."],
                           "tese": {"lado": "|".join(SIDES), "nivel": 12.5, "mecanismo_principal": "|".join(MECH),
                                    "direcoes": {c: "|".join(DIRS) for c in COMP}, "condicoes_necessarias": ["..."], "contradicoes": ["..."],
                                    "criterios_invalidacao": ["..."], "evidencias": ["..."], "dados_ausentes": ["..."],
                                    "riscos_componentes": ["opcional: componentes que podem falhar, entre " + "|".join(COMP + ["roteiro"])]},
                           "numeros": [{"fato": "mediana_temporada", "valor": 14.0}], "fontes": ["curva", "matriz"]}],
                "triagem": {"revisada": True, "excecoes": [{"key": "<key da triagem>", "decisao": "|".join(TRI_DEC), "lado": "|".join(SIDES), "nivel": 20.5,
                                                             "mecanismo": "|".join(MECH), "motivo": "<uma frase própria>"}]}}
SCHEMA_MARKET = {"etapa": "mercado", "protocol": PAR["protocol_version"], "pack_id": "<pack_id do pacote de mercado>", "pack_sha256": "<pack_sha256 do pacote, copiado exatamente>", "interpreter": "<Claude|ChatGPT + versão>",
                 "items": [{"key": "<key do item>", "respostas": {q: "<resposta própria>" for q in MARKET_Q}, "classe_integrada": INTEGRATED[0],
                            "linha_acompanhar": "Over 12.5 a partir de 1.90 (ou 'nenhuma')", "invalidar_se": ["..."],
                            "origem": {"diferencial": "dados|interpretação|contexto|preço|nenhum", "precificacao": "evidência de erro de preço|apenas divergência|sem divergência"},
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
    rv = pl.get("regime_view") or {}
    if rv:
        F["regime_inicio"], F["regime_jogos"], F["minutos_mediana_regime"] = rv.get("start"), rv.get("n_post"), rv.get("min_post_med")
    F["escalacao"] = _lineup_status(pl)
    F["status_boletim"] = pl.get("status")
    return {k: v for k, v in F.items() if v is not None}


def motor_facts(pl, x):
    """Referências dos motores (V3/V7.1/E1): só na etapa 2, depois da leitura esportiva congelada."""
    r = x["refs"]
    F = dict(v3=r.get("v3"), v3_min=r.get("v3_min"), v71_media=r.get("v71_mean"), v71_mediana=r.get("v71_med"), e1_min=pl.get("e1_min"))
    return {k: v for k, v in F.items() if v is not None}


def market_facts(mk, use_utc=None):
    """Fatos de mercado do item. Preço de casa = só o da ÚLTIMA captura válida (atual), com casa e idade da cotação; o melhor do dia
    fica à parte como histórico; a odd de consenso da fonte é referência e nunca é apresentada como preço de casa."""
    F = {}
    if not mk.get("available"):
        return F
    F.update(linha_principal=mk.get("line"), odd_consenso_fonte_nao_e_preco_over=mk.get("cons_over", mk.get("over")),
             odd_consenso_fonte_nao_e_preco_under=mk.get("cons_under", mk.get("under")),
             odd_justa_fonte_over=mk.get("fair_over"), odd_justa_fonte_under=mk.get("fair_under"), sem_margem_over_mesma_casa=mk.get("nv_over"),
             casas_na_linha=mk.get("books_same_line"), casas=mk.get("n_books"), captura_utc=mk.get("capture_utc"),
             desatualizada=bool(mk.get("stale")), estado_oferta=mk.get("offer_state"),
             cotacoes_fora_da_mesa=mk.get("n_excluded"))   # INTEL-1.2: vencidas, retiradas ou de idade desconhecida (só histórico)
    if use_utc is not None and mk.get("capture_utc"):
        F["idade_captura_min"] = F["idade_cotacao_min"] = round((use_utc - pd_ts(mk["capture_utc"])).total_seconds() / 60)
        F["desatualizada"] = F["idade_cotacao_min"] > PAR["market"]["stale_minutes"]
    mv = mk.get("movement") or {}
    if mv:
        F.update(linha_inicial_bdh=mv.get("first_line"), odd_consenso_inicial_over=mv.get("first_cons_over", mv.get("first_over")),
                 odd_consenso_inicial_under=mv.get("first_cons_under", mv.get("first_under")), captura_inicial_utc=mv.get("first_utc"))
        d = (mv.get("last_line") or 0) - (mv.get("first_line") or 0)
        F["direcao_linha"] = "subiu" if d > 0 else ("caiu" if d < 0 else "estável")
    else:
        F["direcao_linha"] = "sem movimento medido (uma captura)"

    def _age(utc):
        try:
            return None if use_utc is None or not utc else round((use_utc - pd_ts(utc)).total_seconds() / 60)
        except Exception:   # noqa: BLE001
            return None
    for z in mk.get("ladder", []):
        L = z["L"]
        F[f"melhor_atual_over_{L}"], F[f"melhor_atual_under_{L}"] = z.get("best_over"), z.get("best_under")
        F[f"casa_melhor_atual_over_{L}"], F[f"casa_melhor_atual_under_{L}"] = z.get("best_over_book"), z.get("best_under_book")
        F[f"idade_melhor_atual_over_{L}_min"], F[f"idade_melhor_atual_under_{L}_min"] = z.get("best_over_age"), z.get("best_under_age")
        if z.get("hist_over") is not None and z.get("hist_over") != z.get("best_over"):
            F[f"melhor_historico_dia_over_{L}"], F[f"captura_historico_over_{L}"] = z["hist_over"], z.get("hist_over_utc")
        if z.get("hist_under") is not None and z.get("hist_under") != z.get("best_under"):
            F[f"melhor_historico_dia_under_{L}"], F[f"captura_historico_under_{L}"] = z["hist_under"], z.get("hist_under_utc")
        if not z.get("in_last", True):
            F[f"linha_{L}_retirada"] = True
    for b in mk.get("books", []):
        F[f"{b['book']}_over_{b['line']}"], F[f"{b['book']}_under_{b['line']}"] = b.get("over"), b.get("under")
        F[f"{b['book']}_idade_over_{b['line']}_min"] = _age(b.get("upd_over")) if b.get("over") else None
        F[f"{b['book']}_idade_under_{b['line']}_min"] = _age(b.get("upd_under")) if b.get("under") else None
    return {k: v for k, v in F.items() if v is not None}


def _key(target, gm, pl, m):
    return f"{target}|{gm['id']}|{pl['pid']}|{m}"


def sport_item(gm, pl, m, x, target):
    th = x["thesis"]
    sides = {}
    for s in ("Over", "Under"):
        t = th[s]
        sides[s] = dict(nivel=t.get("level"), classe_automatica=SPORT[t["cls"]], f_temporada=t.get("f"), f_L10=t.get("f10"), f_L5=t.get("f5"), n=t.get("n"),
                        ic90=[t.get("lo"), t.get("hi")], sinais=[f"[{f['w']}] {f['k']}: {f['t']}" for f in t["flags"] if f["w"] != "M"])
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
        oportunidades=dict(coletivas=x.get("opportunity"), individuais={k: v for k, v in (pl.get("opps") or {}).items() if k != "labels"}), reacao=x["reaction"]["groups"],
        regime=dict(mudancas=(pl.get("regime") or {}).get("changes"), antes_depois=((pl.get("regime_view") or {}).get("metrics") or {}).get(m),
                    inicio=(pl.get("regime_view") or {}).get("start"), vigencia=(pl.get("regime_view") or {}).get("current")),
        redistribuicao=[dict(ausente=z["n"], situacao=z.get("situacao"), jogos_sem=z.get("n_without"), este_jogador=next((r for r in z["rows"] if r["pid"] == pl["pid"]), None))
                        for z in (gm["teams"].get(str(pl["tid"])) or {}).get("redistribution", [])],
        dependencia_componentes=(pl.get("combo_dep") or {}).get(m) if x.get("combo") else None,
        adversarios_anteriores=x.get("agenda"),
        zonas=zone_view(pl, m),
        contexto_qualitativo=[c for c in (gm.get("contexto") or []) if c.get("jogador") in (None, "", pl["n"]) and c.get("equipe") in (None, "", gm["an"] if pl["tid"] == gm["away"] else gm["hn"])])


ZONE_METRICS = {"pts": None, "pr": None, "pa": None, "pra": None, "fg3m": ("c3_a", "c3_b", "ab3")}


def zone_view(pl, m):
    """Zonas e compatibilidade com a defesa de hoje (INTEL-1.2): só para métricas de arremesso; descritivo, sem multiplicador."""
    if m not in ZONE_METRICS or not pl.get("zonas"):
        return None
    c = (pl["zonas"] or {}).get("compat")
    if not c:
        return dict(txt=((pl["zonas"].get("perfil") or {}).get("txt") or "sem perfil de zonas suficiente"))
    keep = ZONE_METRICS[m]
    rows = [{k: r[k] for k in ("lbl", "share_jogador", "share_l10", "fg_jogador", "fg_liga", "defesa_freq_rel", "defesa_eff_pp", "defesa_n", "leitura", "rank")}
            for r in c["zonas"] if keep is None or r["z"] in keep]
    tags = (pl["zonas"].get("perfil") or {}).get("rotulos_espn")
    return dict(compat=rows, txt=c["txt"], rotulos_espn=tags, fonte="pbp ESPN até a véspera; rótulos = texto da jogada, não tracking")


def market_item(gm, pl, m, x, target, frozen, use_utc=None):
    mk = x.get("market") or {}
    th = x["thesis"]
    motores = dict(motor_facts(pl, x), selecao_v71=x["refs"].get("sel"), v71_p_nos_niveis=x["refs"].get("v71_p_at"),
                   sinais_motor=[f"{s}: {f['t']}" for s in ("Over", "Under") for f in th[s]["flags"] if f["w"] in ("M", "E")])
    base = dict(key=_key(target, gm, pl, m), jogo=f"{gm['an']} @ {gm['hn']}", inicio_utc=gm["start_utc"], jogador=pl["n"], metrica=ML[m],
                esportiva_congelada=frozen, niveis_automaticos={s: th[s].get("level") for s in ("Over", "Under")}, motores=motores)
    sf = {k: v for k, v in sport_facts(pl, x).items() if "media" in k or k in ("escalacao", "status_boletim", "nivel_over", "nivel_under")}
    sf.update(motor_facts(pl, x))
    if not mk.get("available"):
        return dict(base, fatos=sf, mercado="sem mercado gravado até a geração deste pacote (ausência na coleta não é inexistência na casa)")
    return dict(base, fatos=dict(sf, **market_facts(mk, use_utc)), mercado=dict(
        captura=dict(utc=mk.get("capture_utc"), tipo=mk.get("capture_kind"), arquivo=mk.get("file"), capturas_no_dia=mk.get("n_caps")),
        linhas=[{k: z.get(k) for k in ("L", "main", "in_last", "f_over", "f10", "f5", "push", "n", "v71_over", "nv_over", "best_over", "best_over_book", "best_over_age",
                                       "best_under", "best_under_book", "best_under_age", "hist_over", "hist_over_book", "hist_over_utc", "hist_under",
                                       "hist_under_book", "hist_under_utc", "books", "books_hist", "ctx_today", "eval_over", "eval_under", "dist_over", "dist_under")}
                for z in mk.get("ladder", [])],
        movimento=mk.get("movement"), origem=mk.get("origin"),
        lados={s: {k: (mk.get("sides") or {}).get(s, {}).get(k) for k in ("line", "requirement", "f_hist", "p_house", "v71", "v71_sem_devolucao", "div_pp", "odd", "chase_recent", "offered",
                                                                      "exec_line", "exec_odd", "exec_book", "exec_age_min", "scenarios")}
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


def triage_row(gm, pl, m, x, target, dec):
    """Linha compacta da triagem (só esporte): poucos números, decisão automática e razões."""
    th, W = x["thesis"], x["identity"]["windows"]
    rv = ((pl.get("regime_view") or {}).get("metrics") or {}).get(m) or {}
    side = lambda s: None if th[s].get("level") is None else [th[s]["level"], th[s].get("f"), th[s]["cls"]]   # noqa: E731
    return [_key(target, gm, pl, m), pl["n"], m, (W.get("temporada") or {}).get("n"), (W.get("temporada") or {}).get("med"), (W.get("L10") or {}).get("med"),
            side("Over"), side("Under"), rv.get("d_total"), dec["decision"], "; ".join(dec["why"][:3])]


def build_sport(doc, max_per_game=None, skip=None, force=None, decided=None):
    """Pacote ESPORTE: só a linha esportiva (sem mercado nem motores). Universo inteiro triado (ops/intel/triage.py):
    'aprofundar' → itens completos; 'triagem' → lista compacta para revisão por exceção; 'sem leitura' → listado com motivo.
    skip = thesis_ids mantidos desde a edição anterior que já têm interpretação (não são reinterpretados).
    force = casos que a IA pediu para aprofundar numa edição anterior (entram como itens completos)."""
    import triage as TR
    target, skip, force = doc["target_date"], skip or set(), force or set()
    decided = decided or TR.run(doc)
    if max_per_game is not None:   # compatibilidade: limite explícito de itens por jogo
        TR.T["deep_per_game"] = max_per_game
    total, kept = 0, []
    items, rows, none = [], [], []
    for gm, pl, m, x in _iter(doc):
        total += 1
        k = _key(target, gm, pl, m)
        d = decided.get(k) or dict(decision="sem leitura", reason="não triado", why=[])
        if k in skip:
            kept.append(k)
            continue
        if k in force and d["decision"] != "sem leitura":
            d = dict(d, decision="aprofundar", reason="pedido de aprofundamento da IA em edição anterior")
        if d["decision"] == "aprofundar":
            items.append(sport_item(gm, pl, m, x, target))
        elif d["decision"] == "triagem":
            rows.append(triage_row(gm, pl, m, x, target, d))
        else:
            none.append([k, pl["n"], m, d["reason"]])
    for gm in doc["games"]:   # jogadores sem métricas (cobertura insuficiente) também ficam listados
        for pl in gm["players"]:
            if not pl.get("metrics"):
                none.append([f"{target}|{gm['id']}|{pl['pid']}|*", pl["n"], "*", pl.get("coverage") or "sem dados"])
    cov = TR.coverage(decided)
    cov.update(itens_completos=len(items), linhas_triagem=len(rows), mantidas_sem_reinterpretar=len(kept))
    stamp = edition_stamp(doc)
    pk = dict(etapa="esporte", pack_id=f"{target}_{doc['mode']}_{stamp}_ESPORTE", protocol=PAR["protocol_version"], params_hash=doc["params_hash"],
              target_date=target, mode=doc["mode"], edition_stamp=stamp, kind=doc.get("kind"), sport_hash=doc.get("sport_hash"),
              generated_utc=doc["generated_utc"], instructions=INSTR_SPORT.format(src=", ".join(SOURCES)),
              questions={q: QUESTIONS[q] for q in SPORT_Q}, response_schema=SCHEMA_SPORT, sources=SOURCES, n_universo=total, n_items=len(items),
              mantidas_sem_reinterpretar=kept, cobertura=cov, items=items,
              triagem=dict(colunas=["key", "jogador", "métrica", "jogos", "mediana_temporada", "mediana_L10", "over[nível,freq,classe]", "under[nível,freq,classe]",
                                    "variação_no_regime", "decisão_automática", "razões"], linhas=rows),
              sem_leitura=dict(colunas=["key", "jogador", "métrica", "motivo"], linhas=none),
              legenda_oportunidades=dict(observado="min, FGA, 2PA, 3PA, FTA, AST, REB, OREB/DREB, TS%, 3P%",
                                         derivado="fga_share = parcela dos FGA da equipe em quadra; tsa_pm = tentativas por 36",
                                         proxy="reb_cap/oreb_cap/dreb_cap = captura de rebotes em quadra; ast_rate = assistência por cesta dos companheiros em quadra",
                                         indisponivel="assistências potenciais, passes, chances de rebote individuais, tipos de jogada (fonte de tracking inacessível)"),
              note="Triagem esportiva de todo o universo (sem mercado nem motores). Itens completos = casos de maior escore esportivo de cada jogo; "
                   "triagem = revisão por exceção; sem leitura = motivo explícito. Não é ranking de aposta.")
    # INTEL-1.1: o hash cobre os itens completos E a lista compacta de triagem (a revisão por exceção também é interpretada)
    pk["pack_sha256"] = _sha(dict(items=items, triagem=rows))
    blob = json.dumps(dict(i=items, t=rows), default=str).split('"')
    assert not (MARKET_KEYS & set(blob)), "campo de mercado ou de motor no pacote esportivo"
    return pk


MARKET_KEYS = {"mk", "market", "mercado", "nv_over", "odd", "odd_over", "best_over", "p_house", "integrated",
               "v3", "v3_min", "v71_media", "v71_mediana", "e1_min", "selecao_v71", "v71_p_nos_niveis", "sel"}


def build_market(doc, sport_rec, refresh=None, now=None):
    """Pacote MOTORES + MERCADO: interpretação esportiva congelada (registro gravado) + V3/V7.1/E1 + coletas da casa.
    Com refresh, relê as coletas gravadas até AGORA (antes do início de cada jogo): a cotação usada é a mais recente disponível e a idade
    é medida no momento da geração deste pacote (uma importação nova nunca transforma cotação antiga em atual)."""
    target = doc["target_date"]
    now = now or datetime.now(timezone.utc)
    fz = {it["key"]: dict(conclusao=it["conclusao_esportiva"], niveis=it.get("niveis_investigar"), invalidar_se=it.get("invalidar_se"), tese=it.get("tese"),
                          registro=it.get("registro") or sport_rec["record_file"], importada_utc=it.get("importada_utc") or sport_rec["imported_utc"],
                          interpretado_utc=it.get("interpretado_utc") or sport_rec.get("interpretado_utc"))
          for it in sport_rec["items"]}
    refreshed = refresh(set(fz)) if refresh is not None else None   # run.apply_market com as coletas até agora
    items = [market_item(gm, pl, m, x, target, fz[_key(target, gm, pl, m)], now) for gm, pl, m, x in _iter(doc) if _key(target, gm, pl, m) in fz]
    stamp = edition_stamp(doc)
    pk = dict(etapa="mercado", pack_id=f"{target}_{doc['mode']}_{stamp}_MERCADO", sport_pack_id=sport_rec["pack_id"], sport_pack_sha256=sport_rec.get("pack_sha256"),
              sport_record=sport_rec["record_file"],
              protocol=PAR["protocol_version"], target_date=target, mode=doc["mode"], edition_stamp=stamp, kind=doc.get("kind"),
              horarios=dict(edicao_esportiva_utc=doc["generated_utc"], congelamento_esportivo_utc=doc.get("sport_frozen_utc"),
                            interpretacao_esportiva_utc=sport_rec.get("interpretado_utc"), importacao_esportiva_utc=sport_rec.get("imported_utc"),
                            pacote_mercado_utc=now.isoformat(), coletas_relidas=bool(refreshed), coletas=(refreshed or doc.get("market_info") or {}).get("files")),
              generated_utc=now.isoformat(), instructions=INSTR_MARKET.format(cls="; ".join(INTEGRATED)),
              questions={q: QUESTIONS[q] for q in MARKET_Q}, response_schema=SCHEMA_MARKET, sources=SOURCES, n_items=len(items), items=items)
    pk["pack_sha256"] = _sha(dict(items=items, gerado=pk["generated_utc"]))   # pacotes de mercado da mesma edição compartilham o pack_id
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
        odds = [v for k, v in F.items() if isinstance(v, (int, float)) and ("odd" in k or "melhor_" in k or "_over_" in k or "_under_" in k) and "idade" not in k]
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
    Q = list(pack.get("questions") or (SPORT_Q if etapa == "esporte" else MARKET_Q))   # o pacote define suas perguntas (INTEL-1.0 ou 1.1)
    v11 = pack.get("protocol", "") >= "INTEL-1.1"
    if resp.get("protocol") != pack["protocol"]:
        errs.append(f"protocolo {resp.get('protocol')} ≠ {pack['protocol']}")
    if resp.get("etapa") != etapa:
        errs.append(f"etapa '{resp.get('etapa')}' ≠ '{etapa}'")
    if resp.get("pack_id") != pack["pack_id"]:
        errs.append(f"pack_id {resp.get('pack_id')} ≠ {pack['pack_id']} (edição diferente)")
    # INTEL-1.1: a resposta fica presa ao pacote exato interpretado (pacotes de mercado da mesma edição compartilham o pack_id).
    # Pacotes INTEL-1.0 não exigem o hash (compatibilidade, sem reclassificar registros antigos).
    if v11 and pack.get("pack_sha256") and resp.get("pack_sha256") != pack["pack_sha256"]:
        errs.append(f"pack_sha256 {resp.get('pack_sha256')} ≠ {pack['pack_sha256']} (outro pacote ou hash ausente)")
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
            if v11:
                e += check_tese(it.get("tese"), P[k])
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
        if etapa == "esporte" and v11 and it.get("tese"):
            tz = it["tese"]
            text += " " + " ".join(map(str, [*(tz.get("condicoes_necessarias") or []), *(tz.get("contradicoes") or []), *(tz.get("evidencias") or [])]))
        e += check_text(P[k], text, etapa)
        if e:
            errs.append(f"{k} ({P[k]['jogador']} · {P[k]['metrica']}): " + "; ".join(e))
        else:
            ok.append(it)
    return ok, errs


def _steps(it):
    """Níveis .5 possíveis do item (curva esportiva): qualquer degrau entre 0,5 e o máximo observado + 2."""
    F = it.get("fatos") or {}
    top = max([v for k, v in F.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and ("media" in k or "nivel" in k)] + [10])
    return {k + 0.5 for k in range(0, int(top * 3) + 3)}


def check_tese(tz, it):
    """Tese estruturada (INTEL-1.1, §11): o que a auditoria confere depois do jogo."""
    e = []
    if not isinstance(tz, dict):
        return ["'tese' ausente (lado, nível, mecanismo, direções, condições, contradições, invalidação, evidências, dados ausentes)"]
    lado = tz.get("lado")
    if lado not in SIDES:
        e.append(f"tese.lado '{lado}' inválido ({'/'.join(SIDES)})")
    if lado in ("Over", "Under"):
        try:
            nv = float(tz.get("nivel"))
            if nv not in _steps(it):
                e.append(f"tese.nivel {nv} não é um degrau .5 plausível do item")
        except (TypeError, ValueError):
            e.append("tese.nivel ausente ou não numérico")
        for f in ("condicoes_necessarias", "criterios_invalidacao", "evidencias"):
            if not tz.get(f):
                e.append(f"tese.{f} vazio")
    if tz.get("mecanismo_principal") not in MECH:
        e.append(f"tese.mecanismo_principal '{tz.get('mecanismo_principal')}' inválido")
    dr = tz.get("direcoes") or {}
    bad = {c: dr.get(c) for c in COMP if dr.get(c) not in DIRS}
    if bad:
        e.append(f"tese.direcoes inválidas ou ausentes: {bad} (use {'/'.join(DIRS)})")
    if "dados_ausentes" not in tz:
        e.append("tese.dados_ausentes ausente (use [] se não houver)")
    return e


def validate_triage(pack, resp):
    """Revisão por exceção da triagem: chaves da lista compacta, decisões e lados válidos, motivo próprio, sem mercado."""
    T = resp.get("triagem")
    if not isinstance(T, dict) or not (pack.get("triagem") or {}).get("linhas"):
        return None, []
    rows = {r[0]: r for r in pack["triagem"]["linhas"]}
    ok, errs, seen = [], [], set()
    for x in T.get("excecoes") or []:
        k, e = x.get("key"), []
        if k not in rows:
            errs.append(f"triagem {k}: chave fora da lista de triagem")
            continue
        if k in seen:
            errs.append(f"triagem {k}: duplicada")
            continue
        seen.add(k)
        if x.get("decisao") not in TRI_DEC:
            e.append(f"decisão '{x.get('decisao')}' inválida")
        if x.get("lado") not in SIDES:
            e.append(f"lado '{x.get('lado')}' inválido")
        if x.get("lado") in ("Over", "Under"):
            try:
                if float(x.get("nivel")) % 1 != 0.5:
                    e.append("nível deve ser degrau .5")
            except (TypeError, ValueError):
                e.append("nível ausente")
        if x.get("mecanismo") not in MECH:
            e.append(f"mecanismo '{x.get('mecanismo')}' inválido")
        mo = str(x.get("motivo") or "").strip()
        if len(mo) < 15:
            e.append("motivo curto ou ausente")
        if MARKET_WORDS.search(mo):
            e.append("motivo cita mercado")
        if e:
            errs.append(f"triagem {k} ({rows[k][1]} · {rows[k][2]}): " + "; ".join(e))
        else:
            ok.append(dict(x, jogador=rows[k][1], metrica=rows[k][2], automatica=rows[k][9]))
    return dict(revisada=bool(T.get("revisada")), n_lista=len(rows), excecoes=ok), errs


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
    tri, terrs = validate_triage(pack, resp) if pack.get("etapa") == "esporte" else (None, [])
    errs = errs + terrs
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
    rsha = hashlib.sha256(raw.encode()).hexdigest()[:16]
    P = {it["key"]: it for it in pack["items"]}
    items = []
    for it in ok:
        p, br = P[it["key"]], BR.get(it["key"]) or {}
        start = pd_ts(p["inicio_utc"])
        temporal = "reconstruído" if pack.get("kind") == "reconstruído" else ("prospectivo" if now < start else "pós-início (não entra na auditoria pré-jogo)")
        F = p.get("fatos") or {}
        ctx = dict(niveis={s: (br.get("sides") or {}).get(s, {}).get("level") for s in ("Over", "Under")},
                   preco=None if etapa == "esporte" else dict(linha=F.get("linha_principal"), captura_utc=F.get("captura_utc"),
                                                               melhor_atual_over=F.get(f"melhor_atual_over_{F.get('linha_principal')}"),
                                                               casa_over=F.get(f"casa_melhor_atual_over_{F.get('linha_principal')}"),
                                                               melhor_atual_under=F.get(f"melhor_atual_under_{F.get('linha_principal')}"),
                                                               casa_under=F.get(f"casa_melhor_atual_under_{F.get('linha_principal')}"),
                                                               consenso_fonte_nao_e_preco=[F.get("odd_consenso_fonte_nao_e_preco_over", F.get("odd_consenso_over")),
                                                                                           F.get("odd_consenso_fonte_nao_e_preco_under", F.get("odd_consenso_under"))],
                                                               idade_cotacao_min=F.get("idade_cotacao_min", F.get("minutos_desde_captura"))))
        if ctx["preco"]:
            ctx["preco"].update(price_age_at_import(F, pack.get("generated_utc"), now))
        items.append(dict(it, record_id=br.get("record_id"), interpretation_id=f"{rsha}:{it['key']}", temporal=temporal, inicio_utc=p["inicio_utc"], jogador=p["jogador"], metrica=p["metrica"], **ctx))
    rec = dict(etapa=etapa, pack_id=pack["pack_id"], pack_sha256=pack.get("pack_sha256"), resposta_sha256=hashlib.sha256(raw.encode()).hexdigest()[:16],
               protocol=pack["protocol"], target_date=target, mode=mode, edition_stamp=stamp, kind=pack.get("kind"), sport_pack_id=pack.get("sport_pack_id"),
               sport_record=pack.get("sport_record"), interpreter=resp.get("interpreter"), imported_utc=now.isoformat(), pack_file=Path(pack_path).name,
               record_file=fo.name, accepted=len(items), rejected=errs, items=items, interpretado_utc=resp.get("interpretado_utc"),
               horarios=dict(edicao_utc=pack.get("generated_utc") if etapa == "esporte" else (pack.get("horarios") or {}).get("edicao_esportiva_utc"),
                             pacote_utc=pack.get("generated_utc"), interpretacao_utc=resp.get("interpretado_utc"), importacao_utc=now.isoformat()),
               triagem=tri, cobertura=pack.get("cobertura"))
    fo.write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return fo, rec


def price_age_at_import(F, pack_utc, now):
    """INTEL-1.2: idade de CADA cotação (melhor atual da linha principal) no pacote e na importação. Cotação que passa do limite
    entre a geração do pacote e a importação (ou de idade desconhecida) não é executável na importação: fica só como histórico."""
    ln = F.get("linha_principal")
    gap = (now - pd_ts(pack_utc)).total_seconds() / 60 if pack_utc else None
    out = {}
    for sd in ("over", "under"):
        a = F.get(f"idade_melhor_atual_{sd}_{ln}_min")
        ai = None if a is None or gap is None else round(a + gap)
        out[f"idade_{sd}_no_pacote_min"], out[f"idade_{sd}_na_importacao_min"] = a, ai
        out[f"executavel_{sd}_na_importacao"] = (None if F.get(f"melhor_atual_{sd}_{ln}") is None else
                                                bool(ai is not None and 0 <= ai <= PAR["market"]["book_stale_minutes"]))
    return out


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
    dk = doc.get("kind") or "prospectivo"
    cur, prev = {}, {}
    for r in recs or []:
        if (r.get("kind") or "prospectivo") != dk:   # INTEL-1.2: interpretação de reconstrução nunca entra no prospectivo (nem o contrário)
            continue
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

