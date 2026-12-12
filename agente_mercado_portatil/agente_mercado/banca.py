"""Agente de banca e seleção portátil (banca-portatil-0.1), derivado do agente de banca do FDH (fdh-banca-0.1, 04/12/2026).

Decide quais apostas sugeridas valem dinheiro e quanto, a partir da leitura do mercado (nucleo.leitura). Não muda o modelo.
  1. Chance de trabalho: p = PESO_MODELO × chance do modelo + (1 − PESO_MODELO) × chance justa do mercado.
     Sem leitura do mercado: chance do mercado = nossa odd sem uma margem padrão (MARGEM_PADRAO).
  2. Corte: valor = odd × p − 1 < VALOR_MIN; modelo sem valor (chance do modelo × odd < 1); selo "mercado contra"; sem chance.
  3. Stake: Kelly fracionado (KELLY_FRACAO) sobre BANCA_U, teto STAKE_MAX_U, piso STAKE_MIN_U, degraus STAKE_PASSO. Confiança A/B/C.
  4. Linha estimada (sem odd da casa): "condicional", entra só se a casa pagar pelo menos odd_entrada_min, stake fixa.
  5. Uma linha por tese (UMA_LINHA_POR_TESE; BDH, Eduardo 12/12): mesmo jogo, jogador, mercado e lado em linhas diferentes é a
     mesma tese. Só a melhor (aprovada antes de condicional, maior valor esperado, depois a melhor linha do motor) leva stake; as
     outras ficam "cortada" com motivo "exposição correlacionada" e correlacionada_com = chave da principal.
     Limites por jogo e por dia; escolha gulosa pelo valor esperado (stake × valor).
  6. Múltiplas: só com todas as pernas aprovadas e de JOGOS DIFERENTES (pernas do mesmo jogo são correlacionadas e o produto
     das chances engana); Kelly com KELLY_FRACAO_MULT e teto STAKE_MAX_MULT_U.
Limiares em config/banca.json. São PROVISÓRIOS: ajustar só depois de ~1 semana de CLV medido.
"""
import json
import os

from . import nucleo

VERSAO = "banca-portatil-0.1"
PADRAO = {"BANCA_U": 100.0, "PESO_MODELO": 0.4, "MARGEM_PADRAO": 0.045, "VALOR_MIN": 0.02, "EXIGE_VALOR_MODELO": True,
          "CORTA_MERCADO_CONTRA": True, "KELLY_FRACAO": 0.25, "STAKE_MIN_U": 0.25, "STAKE_MAX_U": 2.0, "STAKE_PASSO": 0.25,
          "STAKE_CONDICIONAL_U": 0.5, "ACEITA_CONDICIONAL": True, "MAX_APOSTAS_JOGO": 2, "EXPO_JOGO_U": 3.0, "MAX_APOSTAS_DIA": 10,
          "EXPO_DIA_U": 12.0, "UMA_LINHA_POR_TESE": True, "MULTIPLAS": True, "KELLY_FRACAO_MULT": 0.1, "STAKE_MAX_MULT_U": 0.5, "CONF_A_U": 1.5, "CONF_B_U": 0.75}


def config(caminho=None):
    c = dict(PADRAO)
    if caminho and os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            c.update({k: v for k, v in json.load(f).items() if k in PADRAO})
    return c


def _degrau(x, passo):
    return round(int(x / passo + 1e-9) * passo, 2)


def avaliar_item(it, C):
    a, m = it["aposta"], it.get("mercado_leitura") or {}
    pm, odd = a.get("chance_modelo"), a.get("odd")
    odd = float(odd) if odd else None
    d = {"chance_modelo": pm, "chance_mercado": m.get("chance_mercado"), "fonte_mercado": m.get("fonte_chance"), "selo_mercado": m.get("selo")}
    if pm is None:
        return {**d, "decisao": "cortada", "motivo": "sem chance do modelo"}
    estimada = bool(a.get("estimada")) or not odd
    pk = m.get("chance_mercado")
    if pk is None and not estimada:
        pk = min(0.99, (1 / odd) / (1 + C["MARGEM_PADRAO"]))
        d["fonte_mercado"] = "odd própria sem margem padrão"
    elif pk is None:
        pk = 0.5
        d["fonte_mercado"] = "linha provável (≈50%)"
    p = C["PESO_MODELO"] * pm + (1 - C["PESO_MODELO"]) * pk
    d["chance"] = nucleo.r(p)
    d["odd_entrada_min"] = nucleo.r((1 + C["VALOR_MIN"]) / p, 2) if p > 0 else None
    if C["CORTA_MERCADO_CONTRA"] and m.get("selo") == "mercado contra":
        return {**d, "decisao": "cortada", "motivo": "mercado contra"}
    if estimada:
        if not C["ACEITA_CONDICIONAL"]:
            return {**d, "decisao": "cortada", "motivo": "linha estimada sem preço"}
        return {**d, "decisao": "condicional", "stake_u": C["STAKE_CONDICIONAL_U"], "ve_u": None, "confianca": "C"}
    valor = odd * p - 1
    d.update({"valor": nucleo.r(valor), "valor_modelo": nucleo.r(odd * pm - 1)})
    if C["EXIGE_VALOR_MODELO"] and odd * pm < 1:
        return {**d, "decisao": "cortada", "motivo": "sem valor nem pelo modelo"}
    if valor < C["VALOR_MIN"]:
        return {**d, "decisao": "cortada", "motivo": "sem valor contra a odd justa"}
    f = valor / (odd - 1) if odd > 1 else 0
    st = _degrau(min(C["STAKE_MAX_U"], C["KELLY_FRACAO"] * f * C["BANCA_U"]), C["STAKE_PASSO"])
    d["kelly"] = nucleo.r(f, 4)
    if st < C["STAKE_MIN_U"]:
        return {**d, "decisao": "cortada", "motivo": "stake abaixo do mínimo"}
    conf = "A" if st >= C["CONF_A_U"] else ("B" if st >= C["CONF_B_U"] else "C")
    return {**d, "decisao": "aprovada", "stake_u": st, "ve_u": nucleo.r(st * valor), "confianca": conf}


def _jogo(it):
    e = it.get("evento") or {}
    a = it["aposta"]
    return e.get("evento_id") or f'{a.get("mandante")}|{a.get("visitante")}|{a.get("inicio_utc")}'


def selecionar(leitura, multiplas=None, C=None):
    C = C or config()
    A = []
    for it in leitura["itens"]:
        A.append({"chave": it["chave"], "jogo": _jogo(it), "aposta": it["aposta"], **avaliar_item(it, C)})
    por_jogo, dia_n, dia_u = {}, 0, 0.0
    cands = [x for x in A if x["decisao"] in ("aprovada", "condicional")]
    cands.sort(key=lambda x: (x["decisao"] != "aprovada", -(x.get("ve_u") or 0), not x["aposta"].get("melhor")))
    if C.get("UMA_LINHA_POR_TESE"):
        tese, resto = {}, []
        for x in cands:
            a = x["aposta"]
            t = (x["jogo"], a.get("jogador_bdh") or a.get("jogador"), a.get("mercado"), a.get("selecao"))
            if t in tese:
                x.update({"decisao": "cortada", "motivo": "exposição correlacionada", "correlacionada_com": tese[t],
                          "stake_u_antes_da_tese": x.get("stake_u"), "stake_u": None})
                continue
            tese[t] = x["chave"]
            resto.append(x)
        cands = resto
    for x in cands:
        j = por_jogo.setdefault(x["jogo"], [0, 0.0])
        st = x["stake_u"]
        motivo = None
        if j[0] + 1 > C["MAX_APOSTAS_JOGO"] or j[1] + st > C["EXPO_JOGO_U"] + 1e-9:
            motivo = "limite do jogo"
        elif dia_n + 1 > C["MAX_APOSTAS_DIA"] or dia_u + st > C["EXPO_DIA_U"] + 1e-9:
            motivo = "limite do dia"
        if motivo:
            x.update({"decisao": "cortada", "motivo": motivo, "stake_u_antes_do_limite": st, "stake_u": None})
            continue
        j[0] += 1
        j[1] += st
        dia_n += 1
        dia_u += st
    M = []
    if C["MULTIPLAS"]:
        idx = {x["chave"]: x for x in A}
        for m in multiplas or []:
            pernas = [idx.get(str(p)) for p in m.get("pernas", [])]
            r = {"id": m.get("id"), "pernas": m.get("pernas"), "odd_combinada": m.get("odd_combinada")}
            # perna "exposição correlacionada" passou na banca: só não leva stake simples porque outra linha da tese já leva
            ok = lambda p: p is not None and (p["decisao"] == "aprovada" or (p.get("motivo") == "exposição correlacionada" and p.get("valor") is not None))   # noqa: E731
            if not m.get("odd_combinada") or not all(ok(p) for p in pernas):
                M.append({**r, "decisao": "cortada", "motivo": "perna não aprovada ou sem odd"})
                continue
            if len({p["jogo"] for p in pernas}) < len(pernas):
                M.append({**r, "decisao": "cortada", "motivo": "pernas do mesmo jogo (correlacionadas)"})
                continue
            pc = 1.0
            for p in pernas:
                pc *= p["chance"]
            oc = float(m["odd_combinada"])
            v = oc * pc - 1
            f = v / (oc - 1) if oc > 1 else 0
            st = _degrau(min(C["STAKE_MAX_MULT_U"], C["KELLY_FRACAO_MULT"] * f * C["BANCA_U"]), C["STAKE_PASSO"])
            if v < C["VALOR_MIN"] or st < C["STAKE_MIN_U"] or dia_u + st > C["EXPO_DIA_U"] + 1e-9:
                M.append({**r, "decisao": "cortada", "chance": nucleo.r(pc), "valor": nucleo.r(v), "motivo": "sem valor, stake mínima ou limite do dia"})
                continue
            dia_u += st
            M.append({**r, "decisao": "aprovada", "chance": nucleo.r(pc), "valor": nucleo.r(v), "stake_u": st})
    res = {"apostas": len(A), "aprovadas": sum(1 for x in A if x["decisao"] == "aprovada"),
           "condicionais": sum(1 for x in A if x["decisao"] == "condicional"), "exposicao_u": round(dia_u, 2),
           "multiplas_aprovadas": sum(1 for m in M if m["decisao"] == "aprovada"), "cortes": {}}
    for x in A:
        if x["decisao"] == "cortada":
            res["cortes"][x["motivo"]] = res["cortes"].get(x["motivo"], 0) + 1
    return {"versao": VERSAO, "gerado_em_utc": nucleo.iso(nucleo.agora()), "config": C, "apostas": A, "multiplas": M, "resumo": res}


def _lucro(odd, res, stake):
    res = str(res or "").lower()
    if res in ("ganhou", "green", "win", "w"):
        return stake * (float(odd) - 1)
    if res in ("perdeu", "red", "loss", "l"):
        return -stake
    if res in ("devolvida", "push", "void", "anulada"):
        return 0.0
    return None


def avaliar(banca, resultados, clv=None):
    """resultados = {chave: 'ganhou'|'perdeu'|'devolvida'} ou lista de apostas com 'resultado'. Com × sem filtro."""
    if isinstance(resultados, list):
        resultados = {nucleo.chave_aposta(a): a.get("resultado") for a in resultados}
    cl = {x["chave"]: x.get("clv") for x in (clv or {}).get("apostas", [])}

    def grupo(xs, stake_de):
        n, ap, lu, cs = 0, 0.0, 0.0, []
        for x in xs:
            odd = x["aposta"].get("odd")
            l = _lucro(odd, resultados.get(x["chave"]), stake_de(x)) if odd else None
            if l is None:
                continue
            n += 1
            ap += stake_de(x)
            lu += l
            if cl.get(x["chave"]) is not None:
                cs.append(cl[x["chave"]])
        return {"n": n, "apostado_u": round(ap, 2), "lucro_u": round(lu, 2), "roi": nucleo.r(lu / ap) if ap else None,
                "clv_medio": nucleo.r(sum(cs) / len(cs)) if cs else None, "n_clv": len(cs)}
    todas = banca["apostas"]
    apr = [x for x in todas if x["decisao"] == "aprovada"]
    cort = {}
    for x in todas:
        if x["decisao"] == "cortada":
            cort.setdefault(x["motivo"], []).append(x)
    return {"versao": VERSAO, "sem_filtro_1u": grupo(todas, lambda x: 1.0), "com_filtro_1u": grupo(apr, lambda x: 1.0),
            "com_filtro_stake": grupo(apr, lambda x: x["stake_u"]),
            "cortadas_por_motivo_1u": {k: grupo(v, lambda x: 1.0) for k, v in cort.items()}}
