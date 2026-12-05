"""Núcleo do agente de mercado portátil (mercado-portatil-0.1), derivado do agente de mercado do FDH (fdh-mercado-0.1, 04/12/2026).

Não depende de esporte nem de fonte. Trabalha com COTAÇÕES NORMALIZADAS, uma por casa, mercado, linha e seleção:

    {"fonte": "the_odds_api", "casa": "pinnacle", "evento_id": "...", "esporte": "nba",
     "mandante": "Atlanta Hawks", "visitante": "Philadelphia 76ers", "inicio_utc": "2026-12-05T00:10:00Z",
     "mercado": "moneyline" | "spread" | "total" | "team_total_home" | "team_total_away" | "prop:<tipo>",
     "jogador": null | "Joel Embiid", "selecao": "home" | "away" | "draw" | "over" | "under",
     "linha": null | 227.5 | -1.5,     (spread: linha do ponto de vista da seleção; total/prop: a linha)
     "odd": 1.98, "capturado_em_utc": "2026-12-04T14:15:40Z"}

O que faz:
  1. Chance justa (sem margem) de cada lado: casa afiada (Pinnacle / Betfair Exchange) se tiver todos os lados do mercado, senão o
     consenso (média das casas sem margem).
  2. Leitura de uma aposta: chance justa, odd justa, valor da nossa odd contra o mercado, movimento desde a primeira captura
     (chance na mesma linha ou, se a linha sumiu, a linha principal em pontos) e um selo (mercado concorda / neutro / contra).
  3. CLV: odd de entrada × chance justa no fechamento − 1 (fechamento = última captura antes do início, dentro da janela do
     esporte). Se a linha mudou e a nossa não é mais cotada: CLV em PONTOS (quanto a linha andou a nosso favor) e, só se
     prob_por_ponto estiver configurado, um CLV aproximado.
  4. Registro só de acréscimo, encadeado por hash.
"""
import datetime as dt
import glob
import hashlib
import json
import os
import re
import statistics
import unicodedata

VERSAO = "mercado-portatil-0.1"
PADRAO_ESPORTE = {"janela_fechamento_min": 60, "valor_contra": -0.05, "mov_limiar": 0.02, "afiadas": ["pinnacle", "betfair_ex_eu", "betfair-ex"],
                  "prob_por_ponto": {}, "fuso": "America/Sao_Paulo"}
ODD_MIN_VALIDA = 1.011           # 1.01 costuma ser preço morto (Betfair sem liquidez)
SOBRERRODA_MIN, SOBRERRODA_MAX = 0.97, 1.25   # soma das chances implícitas fora disso = mercado quebrado, ignora


# ---------------------------------------------------------------- utilidades
def t(s):
    if not s:
        return None
    if isinstance(s, dt.datetime):
        return s if s.tzinfo else s.replace(tzinfo=dt.timezone.utc)
    s = str(s).strip().replace(" ", "T")
    if len(s) == 16:
        s += ":00"
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    if "+" not in s[10:] and "-" not in s[10:]:
        s += "+00:00"
    s = re.sub(r"\.\d+(?=[+-])", "", s)
    try:
        return dt.datetime.fromisoformat(s)
    except ValueError:
        return None


def iso(x):
    return x.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if x else None


def agora():
    return dt.datetime.now(dt.timezone.utc)


def r(x, d=3):
    return None if x is None else (round(x, d) + 0.0)


def _na_selecao(mercado, sel, ln_ref):
    """Linha de referência (spread = do mandante) mostrada do ponto de vista da seleção."""
    if ln_ref is None:
        return None
    return (-ln_ref + 0.0) if (mercado == "spread" and sel == "away") else ln_ref


def norm_nome(s):
    """'Embiid, Joel' -> 'joel embiid'; tira acento, pontuação e sufixos Jr./III."""
    if not s:
        return ""
    s = str(s)
    if "," in s:
        a, b = s.split(",", 1)
        s = f"{b.strip()} {a.strip()}"
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", " ", s)
    return " ".join(s.split())


def mesmo_time(a, b):
    a, b = norm_nome(a), norm_nome(b)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    # apelido igual ("hawks"), desde que tenha 4+ letras
    ua, ub = a.split()[-1], b.split()[-1]
    return ua == ub and len(ua) >= 4


def carregar_config(caminho):
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def cfg_esporte(config, esporte):
    c = dict(PADRAO_ESPORTE)
    c.update((config or {}).get(esporte, {}))
    return c


def ler_json_ou_jsonl(p):
    if not p or not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        txt = f.read().strip()
    if not txt:
        return []
    if txt[0] == "[" or (txt[0] == "{" and "\n{" not in txt):
        d = json.loads(txt)
        if isinstance(d, dict):
            for k in ("apostas", "itens", "cotacoes"):
                if isinstance(d.get(k), list):
                    return d[k]
            return [d]
        return d
    return [json.loads(l) for l in txt.splitlines() if l.strip()]


# ---------------------------------------------------------------- capturas (snapshots)
def pasta_snaps(base, esporte):
    return os.path.join(base, "snapshots", esporte)


def salvar_captura(cotacoes, base, esporte, quando=None, meta=None):
    """Grava uma captura em <base>/snapshots/<esporte>/<AAAA-MM-DD UTC do início>/<stamp>.jsonl. Devolve os caminhos."""
    q = quando or agora()
    stamp = q.strftime("%Y%m%dT%H%M%SZ")
    por_dia = {}
    for c in cotacoes:
        c = dict(c)
        if not c.get("capturado_em_utc"):
            c["capturado_em_utc"] = iso(q)
        c.setdefault("esporte", esporte)
        ini = t(c.get("inicio_utc"))
        por_dia.setdefault(ini.strftime("%Y-%m-%d") if ini else "sem_data", []).append(c)
    out = []
    for dia, cs in por_dia.items():
        d = os.path.join(pasta_snaps(base, esporte), dia)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"{stamp}.jsonl")
        with open(p, "a", encoding="utf-8") as f:
            for c in cs:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
        out.append(p)
    if meta:
        os.makedirs(os.path.join(base, "consumo"), exist_ok=True)
        with open(os.path.join(base, "consumo", f"{esporte}.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"capturado_em_utc": iso(q), **meta}, ensure_ascii=False) + "\n")
    return out


def carregar_capturas(base, esporte, dias=None):
    """Lista de cotações de todas as capturas (dias = lista de 'AAAA-MM-DD' UTC; None = tudo)."""
    raiz = pasta_snaps(base, esporte)
    arqs = []
    if dias:
        for d in dias:
            arqs += glob.glob(os.path.join(raiz, d, "*.jsonl"))
    else:
        arqs = glob.glob(os.path.join(raiz, "*", "*.jsonl"))
    out = []
    for a in sorted(arqs):
        with open(a, encoding="utf-8") as f:
            for l in f:
                l = l.strip()
                if l:
                    try:
                        out.append(json.loads(l))
                    except ValueError:
                        pass
    return out


class Eventos:
    """Índice das capturas: evento -> lista de capturas [(instante, [cotações])] em ordem."""

    def __init__(self, cotacoes):
        self.ev = {}
        tmp = {}
        for c in cotacoes:
            if not c.get("odd") or c["odd"] < ODD_MIN_VALIDA:
                continue
            k = (c.get("fonte"), c.get("evento_id"))
            e = self.ev.setdefault(k, {"fonte": c.get("fonte"), "evento_id": c.get("evento_id"), "mandante": c.get("mandante"),
                                       "visitante": c.get("visitante"), "inicio": t(c.get("inicio_utc"))})
            ini = t(c.get("inicio_utc"))
            if ini:
                e["inicio"] = ini       # o último horário informado vale
            tmp.setdefault(k, {}).setdefault(c.get("capturado_em_utc"), []).append(c)
        for k, por in tmp.items():
            caps = sorted(((t(q), cs) for q, cs in por.items() if t(q)), key=lambda x: x[0])
            # capturas a menos de 60 s uma da outra viram uma só
            junt = []
            for q, cs in caps:
                if junt and (q - junt[-1][0]).total_seconds() < 60:
                    junt[-1] = (junt[-1][0], junt[-1][1] + cs)
                else:
                    junt.append((q, cs))
            self.ev[k]["caps"] = junt

    def achar(self, aposta, tolerancia_h=6):
        """Evento da aposta: pelo evento_id (e fonte, se dada) ou por mandante/visitante + horário."""
        eid = aposta.get("evento_id")
        if eid:
            for (f, e), v in self.ev.items():
                if e == eid and (not aposta.get("fonte") or aposta["fonte"] == f):
                    return v
        man, vis, ini = aposta.get("mandante"), aposta.get("visitante"), t(aposta.get("inicio_utc"))
        cands = []
        for v in self.ev.values():
            if mesmo_time(man, v["mandante"]) and mesmo_time(vis, v["visitante"]):
                dif = abs((v["inicio"] - ini).total_seconds()) / 3600 if (ini and v["inicio"]) else 0
                if dif <= tolerancia_h:
                    cands.append((dif, -len(v.get("caps", [])), v))
        cands.sort(key=lambda x: (x[0], x[1]))
        return cands[0][2] if cands else None


# ---------------------------------------------------------------- chance sem margem
def linha_ref(c):
    """Linha que junta os lados de um mesmo mercado: spread no ponto de vista do mandante; total/prop a própria linha."""
    ln = c.get("linha")
    if ln is None:
        return None
    if c["mercado"] == "spread" and c["selecao"] == "away":
        return -float(ln)
    return float(ln)


def grupos(cotacoes):
    """{(mercado, jogador, linha_ref): {casa: {selecao: odd}}}"""
    out = {}
    for c in cotacoes:
        if c.get("selecao") not in ("home", "away", "draw", "over", "under"):
            continue
        k = (c["mercado"], norm_nome(c.get("jogador")) or None, linha_ref(c))
        out.setdefault(k, {}).setdefault(c["casa"], {})[c["selecao"]] = c["odd"]
    return out


def lados_esperados(mercado, lados):
    if mercado == "moneyline":
        return {"home", "away", "draw"} if "draw" in lados else {"home", "away"}
    if mercado == "spread":
        return {"home", "away"}
    return {"over", "under"}


def sem_margem(odds):
    """Método proporcional: {selecao: odd} -> {selecao: chance}. None se o mercado estiver incompleto ou quebrado."""
    imp = {s: 1 / o for s, o in odds.items() if o and o >= ODD_MIN_VALIDA}
    tot = sum(imp.values())
    if not imp or not (SOBRERRODA_MIN <= tot <= SOBRERRODA_MAX):
        return None
    return {s: v / tot for s, v in imp.items()}


def chance_justa(grupo, selecao, afiadas):
    """grupo = {casa: {selecao: odd}}. Devolve (chance, fonte, melhor_odd, n_casas)."""
    if not grupo:
        return None, None, None, 0
    melhor = max((g.get(selecao) or 0) for g in grupo.values()) or None
    porcasa = {}
    for casa, g in grupo.items():
        esp = lados_esperados_grupo(g)
        if not esp.issubset(g.keys()):
            continue
        p = sem_margem({s: g[s] for s in esp})
        if p and selecao in p:
            porcasa[casa] = p[selecao]
    for a in afiadas:
        if a in porcasa:
            return porcasa[a], a, melhor, len(porcasa)
    if porcasa:
        return statistics.mean(porcasa.values()), f"consenso de {len(porcasa)} casas", melhor, len(porcasa)
    return None, None, melhor, 0


def lados_esperados_grupo(g):
    ks = set(g)
    if ks & {"over", "under"}:
        return {"over", "under"}
    return {"home", "away", "draw"} if "draw" in ks else {"home", "away"}


def linha_principal(cotacoes, mercado, jogador, lado_ref, afiadas):
    """Linha mais equilibrada (chance perto de 50%) do mercado, preferindo a casa afiada. lado_ref: 'over' ou 'home'."""
    G = grupos(cotacoes)
    melhores = {}
    for (m, j, ln), grupo in G.items():
        if m != mercado or j != (norm_nome(jogador) or None) or ln is None:
            continue
        for casa, g in grupo.items():
            p = sem_margem(g) if lados_esperados_grupo(g).issubset(g) else None
            if p and lado_ref in p:
                d = abs(p[lado_ref] - 0.5)
                if casa not in melhores or d < melhores[casa][0]:
                    melhores[casa] = (d, ln)
    for a in afiadas:
        if a in melhores:
            return melhores[a][1]
    if melhores:
        return statistics.median(v[1] for v in melhores.values())
    return None


# ---------------------------------------------------------------- apostas
SEL = {"mais": "over", "over": "over", "acima": "over", "menos": "under", "under": "under", "abaixo": "under",
       "mandante": "home", "casa": "home", "home": "home", "visitante": "away", "fora": "away", "away": "away",
       "empate": "draw", "draw": "draw"}
MERC = {"moneyline": "moneyline", "ml": "moneyline", "h2h": "moneyline", "vencedor": "moneyline",
        "spread": "spread", "handicap": "spread", "spreads": "spread",
        "total": "total", "totals": "total", "over_under": "total",
        "team_total_home": "team_total_home", "total_mandante": "team_total_home",
        "team_total_away": "team_total_away", "total_visitante": "team_total_away"}


def normalizar_aposta(a, evento=None):
    """Aceita a aposta no formato do projeto de destino e devolve (mercado, jogador, selecao, linha)."""
    m = str(a.get("mercado", "")).strip().lower()
    m = MERC.get(m, m)
    if m.startswith("prop") and ":" not in m and a.get("tipo_prop"):
        m = f"prop:{a['tipo_prop']}"
    if m == "team_total" and a.get("time") and evento:
        m = "team_total_home" if mesmo_time(a["time"], evento["mandante"]) else "team_total_away"
    s = str(a.get("selecao", "")).strip()
    sel = SEL.get(s.lower())
    if not sel and evento and s:
        if mesmo_time(s, evento["mandante"]):
            sel = "home"
        elif mesmo_time(s, evento["visitante"]):
            sel = "away"
    ln = a.get("linha")
    ln = None if ln in (None, "") else float(ln)
    return m, a.get("jogador"), sel, ln


def chave_aposta(a):
    if a.get("id"):
        return str(a["id"])
    return "|".join(str(a.get(k)) for k in ("mandante", "visitante", "inicio_utc", "mercado", "jogador", "selecao", "linha"))


def _ref_da_selecao(sel, ln, mercado):
    """(lado de referência da linha principal, linha_ref da aposta)"""
    if mercado == "spread":
        return "home", (ln if sel == "home" else -ln)
    return "over", ln


def _favor_pontos(mercado, sel, ln_ref_aposta, ln_ref_agora):
    """Quantos pontos a linha andou A NOSSO FAVOR (positivo = pegamos linha melhor que a atual)."""
    if ln_ref_agora is None or ln_ref_aposta is None:
        return None
    if mercado == "spread":
        # linha_ref = handicap do mandante. Quem joga mandante quer handicap maior (+); se o mercado foi para -7 e pegamos -5,5: +1,5
        d = ln_ref_aposta - ln_ref_agora
        return d if sel == "home" else -d
    d = ln_ref_agora - ln_ref_aposta       # total subiu depois que pegamos over = a favor
    return d if sel == "over" else -d


def ler(evento, aposta, ec, ate=None):
    """Leitura de mercado de uma aposta com as capturas até 'ate' (padrão: todas antes do início)."""
    mercado, jogador, sel, ln = normalizar_aposta(aposta, evento)
    out = {"mercado": mercado, "jogador": jogador, "selecao": sel, "linha": ln}
    if not evento:
        return {**out, "capturas": 0, "selo": "sem leitura", "motivo": "evento não encontrado nas capturas"}
    if not sel:
        return {**out, "capturas": 0, "selo": "sem leitura", "motivo": "seleção não reconhecida"}
    lim = ate or evento["inicio"]
    caps = [c for c in evento.get("caps", []) if (not lim or c[0] <= lim) and (not evento["inicio"] or c[0] < evento["inicio"])]
    out["capturas"] = len(caps)
    if not caps:
        return {**out, "selo": "sem leitura", "motivo": "sem captura antes do jogo"}
    lado_ref, lr = _ref_da_selecao(sel, ln, mercado) if ln is not None else (None, None)
    k = (mercado, norm_nome(jogador) or None, lr)
    g0, g1 = grupos(caps[0][1]).get(k), grupos(caps[-1][1]).get(k)
    p0 = chance_justa(g0, sel, ec["afiadas"])[0]
    p1, fonte, melhor, ncasas = chance_justa(g1, sel, ec["afiadas"])
    out.update({"primeira_utc": iso(caps[0][0]), "ultima_utc": iso(caps[-1][0]), "chance_abertura": r(p0), "chance_mercado": r(p1),
                "fonte_chance": fonte, "casas_com_preco": ncasas, "odd_justa_mercado": r(1 / p1, 2) if p1 else None, "odd_melhor_agora": melhor})
    mov = None
    if p0 is not None and p1 is not None and len(caps) > 1:
        dp = p1 - p0
        out["delta_chance"] = r(dp)
        mov = "a favor" if dp >= ec["mov_limiar"] else ("contra" if dp <= -ec["mov_limiar"] else "estável")
    if lado_ref:
        pr0 = linha_principal(caps[0][1], mercado, jogador, lado_ref, ec["afiadas"])
        pr1 = linha_principal(caps[-1][1], mercado, jogador, lado_ref, ec["afiadas"])
        out["linha_principal_abertura"], out["linha_principal_agora"] = _na_selecao(mercado, sel, pr0), _na_selecao(mercado, sel, pr1)
        fp = _favor_pontos(mercado, sel, lr, pr1)
        out["pontos_a_favor_vs_principal"] = r(fp, 2)
        if mov is None and pr0 is not None and pr1 is not None and pr0 != pr1 and len(caps) > 1:
            # ex.: over, principal 225.5 -> 228.5: quem pegou 225.5 ganhou 3 pontos = o mercado foi para o nosso lado
            andou = _favor_pontos(mercado, sel, pr0, pr1)
            mov = "a favor" if andou > 0 else "contra"
    out["movimento"] = mov or ("só 1 captura" if len(caps) == 1 else "estável")
    odd = aposta.get("odd")
    if odd and p1:
        out["valor_vs_mercado"] = r(float(odd) * p1 - 1)
    v = out.get("valor_vs_mercado")
    if mov == "contra" or (v is not None and v <= ec["valor_contra"]):
        out["selo"] = "mercado contra"
    elif mov == "a favor" or (v is not None and v >= 0):
        out["selo"] = "mercado concorda"
    else:
        out["selo"] = "neutro" if p1 is not None else "sem leitura"
    if p1 is None and lr is not None:
        out["motivo"] = "linha não cotada agora (ver linha_principal_agora)"
    return out


def leitura(apostas, cotacoes, config_esp, ate=None):
    E = Eventos(cotacoes)
    itens = []
    for a in apostas:
        ev = E.achar(a)
        l = ler(ev, a, config_esp, ate)
        itens.append({"chave": chave_aposta(a), "aposta": a, "evento": _ev_resumo(ev), "mercado_leitura": l})
    sel = {}
    for i in itens:
        s = i["mercado_leitura"]["selo"]
        sel[s] = sel.get(s, 0) + 1
    return {"versao": VERSAO, "gerado_em_utc": iso(agora()), "itens": itens, "resumo": {"apostas": len(itens), "selos": sel}}


def _ev_resumo(ev):
    if not ev:
        return None
    return {"fonte": ev["fonte"], "evento_id": ev["evento_id"], "mandante": ev["mandante"], "visitante": ev["visitante"],
            "inicio_utc": iso(ev["inicio"]), "capturas": len(ev.get("caps", []))}


# ---------------------------------------------------------------- fechamento e CLV
def fechamento(evento, aposta, ec):
    mercado, jogador, sel, ln = normalizar_aposta(aposta, evento)
    if not evento or not evento["inicio"]:
        return {"situacao": "evento não encontrado"}
    caps = [c for c in evento.get("caps", []) if c[0] < evento["inicio"]]
    if not caps:
        return {"situacao": "sem captura antes do jogo"}
    q, cs = caps[-1]
    mins = (evento["inicio"] - q).total_seconds() / 60
    if mins > ec["janela_fechamento_min"]:
        return {"situacao": "sem captura de fechamento", "min_antes": round(mins)}
    ent = t(aposta.get("registrado_em_utc"))
    if ent and q <= ent:
        return {"situacao": "sem captura depois da entrada", "min_antes": round(mins)}
    lado_ref, lr = _ref_da_selecao(sel, ln, mercado) if ln is not None else (None, None)
    g = grupos(cs).get((mercado, norm_nome(jogador) or None, lr))
    p, fonte, melhor, n = chance_justa(g, sel, ec["afiadas"])
    casa = aposta.get("casa")
    odd_casa = (g or {}).get(casa, {}).get(sel) if casa else None
    out = {"min_antes": round(mins), "capturado_utc": iso(q)}
    if p is not None:
        return {**out, "situacao": "ok", "chance": r(p), "fonte": fonte, "odd_justa": r(1 / p, 3),
                "odd_fechamento_casa": odd_casa, "odd_fechamento_melhor": melhor}
    if lado_ref:
        pr = linha_principal(cs, mercado, jogador, lado_ref, ec["afiadas"])
        fp = _favor_pontos(mercado, sel, lr, pr)
        o = {**out, "situacao": "linha mudou", "linha_principal_fechamento": _na_selecao(mercado, sel, pr), "pontos_a_favor": r(fp, 2)}
        ppp = (ec.get("prob_por_ponto") or {}).get("prop" if mercado.startswith("prop:") else
                                                    ("team_total" if mercado.startswith("team_total") else mercado))
        if fp is not None and ppp and pr is not None:
            pp, fonte, _, _ = chance_justa(grupos(cs).get((mercado, norm_nome(jogador) or None, pr)), sel, ec["afiadas"])
            if pp is not None:
                o.update({"chance_aprox": r(min(0.99, max(0.01, pp + fp * ppp))),
                          "fonte": f"{fonte} na linha principal, {ppp:+.3f} de chance por ponto (aproximado)"})
        return o
    return {**out, "situacao": "mercado sem preço no fechamento"}


def clv(apostas, cotacoes, config_esp):
    E = Eventos(cotacoes)
    linhas = []
    for a in apostas:
        ev = E.achar(a)
        fe = fechamento(ev, a, config_esp)
        odd = a.get("odd")
        it = {"chave": chave_aposta(a), "aposta": a, "evento": _ev_resumo(ev), "fechamento": fe, "situacao": fe.get("situacao")}
        if odd and fe.get("chance"):
            it["clv"] = r(float(odd) * fe["chance"] - 1)
            if fe.get("odd_fechamento_casa"):
                it["clv_mesma_casa"] = r(float(odd) / fe["odd_fechamento_casa"] - 1)
        elif odd and fe.get("chance_aprox"):
            it["clv_aprox"] = r(float(odd) * fe["chance_aprox"] - 1)
        if fe.get("pontos_a_favor") is not None:
            it["clv_pontos"] = fe["pontos_a_favor"]
        if not odd:
            it["situacao"] = "aposta sem odd (linha estimada)"
        linhas.append(it)
    return {"versao": VERSAO, "gerado_em_utc": iso(agora()), "apostas": linhas, "resumo": resumo_clv(linhas)}


def _grupo(vs):
    vs = [v for v in vs if v is not None]
    if not vs:
        return {"n": 0}
    return {"n": len(vs), "clv_medio": r(statistics.mean(vs)), "clv_mediano": r(statistics.median(vs)),
            "positivos": sum(1 for v in vs if v > 0), "taxa_positivos": r(sum(1 for v in vs if v > 0) / len(vs))}


def resumo_clv(linhas):
    por_m = {}
    for l in linhas:
        m = normalizar_aposta(l["aposta"])[0]
        m = "prop" if m.startswith("prop:") else m
        por_m.setdefault(m, []).append(l.get("clv"))
    sit = {}
    for l in linhas:
        sit[l["situacao"]] = sit.get(l["situacao"], 0) + 1
    return {"todas": _grupo([l.get("clv") for l in linhas]), "por_mercado": {k: _grupo(v) for k, v in por_m.items()},
            "clv_em_pontos": _grupo([l.get("clv_pontos") for l in linhas]), "situacoes": sit}


def registrar(caminho, R, data):
    """Acrescenta ao registro (jsonl encadeado por hash) as apostas com CLV, sem duplicar (data, chave)."""
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    velhas = ler_json_ou_jsonl(caminho) if os.path.exists(caminho) else []
    ja = {(x.get("data"), x.get("chave")) for x in velhas}
    ant = (velhas[-1].get("integridade") or {}).get("hash_registro") if velhas else None
    n = 0
    with open(caminho, "a", encoding="utf-8") as fo:
        for l in R["apostas"]:
            if l.get("clv") is None and l.get("clv_pontos") is None:
                continue
            if (data, l["chave"]) in ja:
                continue
            y = {"versao": VERSAO, "data": data, "registrado_em_utc": R["gerado_em_utc"], **l}
            corpo = json.dumps(y, ensure_ascii=False, sort_keys=True)
            y["integridade"] = {"hash_linha_anterior": ant, "hash_registro": hashlib.sha256(((ant or "") + corpo).encode()).hexdigest()}
            ant = y["integridade"]["hash_registro"]
            fo.write(json.dumps(y, ensure_ascii=False) + "\n")
            n += 1
    return n


def acumulado(caminho):
    xs = ler_json_ou_jsonl(caminho)
    return {"dias": sorted({x["data"] for x in xs}), "geral": _grupo([x.get("clv") for x in xs]),
            "pontos": _grupo([x.get("clv_pontos") for x in xs])}
