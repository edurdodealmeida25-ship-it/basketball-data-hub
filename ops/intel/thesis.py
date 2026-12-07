"""BDH · Inteligência esportiva — motor de teses (§14), protocolo de perguntas (§15) e classificação integrada (§17).

Cálculo determinístico e simétrico: Over e Under são avaliados cada um com seu próprio nível de sustentação; uma tese de
Over rejeitada nunca vira Under automaticamente. As respostas automáticas são frases montadas a partir dos números do
dossiê (sem interpretação livre); a interpretação da IA entra depois, pelo pacote de evidências (ops/intel/pack.py).
"""
from __future__ import annotations


from history import ML, PAR, band, jf, level_stats

SPORT = {"A": "Padrão robusto", "B": "Padrão condicional", "C": "Padrão contrário ao contexto atual", "D": "Contradição material",
         "E": "Sinal experimental", "F": "Inconclusivo"}
INTEGRATED = ["Tese fundamentada para investigação", "Tese condicional", "Sinal experimental", "Alerta ou contradição material", "Inconclusiva"]
PRE_KINDS = ("pré-jogo", "pré-jogo*")


def _side_f(cell_lv, side):
    if not cell_lv or cell_lv.get("f") is None:
        return None
    return cell_lv["f"] if side == "Over" else 1 - cell_lv["f"]


def pct(x):
    return "—" if x is None else f"{100 * x:.0f}%"


def n1(x, d=1):
    return "—" if x is None else f"{x:.{d}f}".replace(".", ",")


def today_cell(row_title, now):
    """Qual célula da matriz corresponde à condição conhecida HOJE (antes do jogo)."""
    return now.get(row_title)


def classify_side(x, m, side, now):
    """x = dossiê da métrica; now = condições atuais. Devolve classe A–F, nível, flags separados e frase de conclusão."""
    T = PAR["thesis"]
    cv = x["curve"]
    L = cv["over_level"] if side == "Over" else cv["under_level"]
    flags = []
    if now.get("status") == "out":
        return dict(side=side, level=L, cls="F", flags=[dict(k="disponibilidade", t="fora pelo boletim oficial", w="F")], f=None)
    if L is None:
        why = (f"amostra de {cv['n']} jogos (< {PAR['curve']['min_n']})" if cv["n"] < PAR["curve"]["min_n"] else
               f"nenhum degrau com ≥ {pct(PAR['curve']['over_sustained'])} do lado {'Over' if side == 'Over' else 'Under'}")
        return dict(side=side, level=None, cls="F", flags=[dict(k="sustentação", t=why, w="F")], f=None)
    st = next(s for s in cv["steps"] if s["L"] == L)
    fs = st["f"] if side == "Over" else 1 - st["f"]
    f10 = None if st["f10"] is None else (st["f10"] if side == "Over" else 1 - st["f10"])
    f5 = None if st["f5"] is None else (st["f5"] if side == "Over" else 1 - st["f5"])
    # D — contradições materiais
    if f5 is not None and st["n5"] >= 5 and f5 <= T["l5_contradiction"]:
        flags.append(dict(k="fase recente", t=f"L5 {pct(f5)} do lado da tese ({st['k5'] if side == 'Over' else st['n5'] - st['k5']}/{st['n5']}) contra {pct(fs)} na temporada", w="D"))
    v71 = now.get("v71", {}).get(m) or {}
    pv = v71.get("p_at", {}).get(str(L))
    if pv is not None:
        ps = pv if side == "Over" else 1 - pv
        if ps < 0.5:   # INTEL-1.1: comparação posterior com o motor (w="M"), não entra na classe esportiva
            flags.append(dict(k="V7.1", t=f"V7.1 dá {pct(ps)} para {side} {n1(L)} (média {n1(v71.get('mean'))})", w="M"))
    tr = x["identity"]["trend"]["label"]
    if "também presente" in tr:
        d5 = x["identity"]["windows"]
        up = (d5["L5"] or {}).get("mean", 0) > (d5["temporada"] or {}).get("mean", 0)
        if (side == "Over" and not up) or (side == "Under" and up):
            # minutos/volume persistentes contra a tese = contradição; eficiência/participação oscila mais = dependência (B)
            w = "D" if ("minutos" in tr or "volume" in tr) else "B"
            flags.append(dict(k="tendência", t=f"mudança recente contra a tese ({tr})", w=w))
    # C — condição necessária ausente hoje (características conhecidas antes do jogo)
    for row in x["matrix"]:
        if row["kind"] not in PRE_KINDS:
            continue
        lab = today_cell(row["title"], now.get("cells", {}))
        if lab is None:
            continue
        c = next((c for c in row["cells"] if c["lab"] == lab), None)
        if not c:
            continue
        f = _side_f(c["lv"].get(str(L)), side)
        if c["n"] >= T["cell_min_n"] and f is not None and f < T["cell_fail"]:
            flags.append(dict(k=row["title"], t=f"hoje: {lab} — {pct(f)} em {c['n']} jogos ({c['band']})", w="C"))
        elif c["n"] >= T["cell_min_n"] and f is not None and f < fs - T["today_drop"]:
            flags.append(dict(k=row["title"], t=f"hoje: {lab} — {pct(f)} em {c['n']} jogos, abaixo dos {pct(fs)} gerais ({c['band']})", w="B"))
    pm, mm = now.get("proj_min"), (x["identity"]["minutes"]["temporada"] or {}).get("med")
    # exposição esportiva: minutos do regime vigente (mudança de função/minutos detectada só com dados até a véspera)
    rm = now.get("regime_min")
    if rm is not None and mm:
        r = rm / mm
        if side == "Over" and r < T["minutes_ok"]:
            flags.append(dict(k="exposição", t=f"regime atual: {n1(rm, 0)} min (mediana desde a mudança) contra {n1(mm, 0)} na temporada", w="C"))
        if side == "Under" and r > 2 - T["minutes_ok"]:
            flags.append(dict(k="exposição", t=f"regime atual: {n1(rm, 0)} min (mediana desde a mudança) contra {n1(mm, 0)} na temporada", w="C"))
    if pm is not None and mm:   # comparação posterior com o V3 (não entra na classe esportiva)
        r = pm / mm
        if (side == "Over" and r < T["minutes_ok"]) or (side == "Under" and r > 2 - T["minutes_ok"]):
            flags.append(dict(k="V3 minutos", t=f"V3 projeta {n1(pm, 0)} min contra mediana de {n1(mm, 0)}", w="M"))
    # B — dependência de roteiro (circunstâncias realizadas) e de disponibilidade
    for row in x["matrix"]:
        if row["kind"] != "realizado" or row["title"].startswith("Minutos"):
            continue
        for c in row["cells"]:
            f = _side_f(c["lv"].get(str(L)), side)
            if c["n"] >= T["cell_min_n"] and f is not None and f < T["cell_fail"]:
                flags.append(dict(k=row["title"], t=f"{c['lab']}: {pct(f)} em {c['n']} jogos", w="B"))
    if now.get("status") in ("questionable", "doubtful", "probable"):
        flags.append(dict(k="disponibilidade", t=f"boletim: {now['status']}", w="B"))
    if f10 is not None and f10 < 0.6:
        flags.append(dict(k="L10", t=f"L10 {pct(f10)} do lado da tese", w="B"))
    # E — dependência de mecanismo não validado
    e1 = now.get("e1_min")
    if e1 is not None and pm is not None and abs(e1 - pm) >= T["e1_min_delta"]:
        flags.append(dict(k="E1", t=f"E1 (experimental) projeta {n1(e1, 0)} min × V3 {n1(pm, 0)}", w="E"))
    for mate in now.get("mates_out", []):
        row = next((r for r in x["matrix"] if r["title"].startswith(f"Com {mate}")), None)
        if row:
            c = next(c for c in row["cells"] if c["lab"] == "ausente")
            if c["n"] < T["cell_min_n"]:
                flags.append(dict(k="companheiro ausente", t=f"sem {mate} hoje; só {c['n']} jogos sem ele (redistribuição não validada)", w="E"))
    order = "DCEB"
    cls = next((w for w in order if any(f["w"] == w for f in flags)), "A")
    if cls == "A" and not (fs >= PAR["curve"]["over_sustained"] and (f10 is None or f10 >= 0.6)):
        cls = "B"
    lo, hi = (st["lo"], st["hi"]) if side == "Over" else (jf(1 - st["hi"], 3), jf(1 - st["lo"], 3))   # IC do lado da tese
    return dict(side=side, level=L, cls=cls, flags=flags, f=jf(fs, 3), f10=jf(f10, 3), f5=jf(f5, 3), n=st["n"], lo=lo, hi=hi)


def answers_sport(x, m, now, th):
    """Perguntas 1–17 respondidas com os números do dossiê (respostas automáticas; a IA interpreta por cima)."""
    I, cv = x["identity"], x["curve"]
    S = I["windows"]["temporada"] or {}
    L5 = I["windows"]["L5"] or {}
    mins = I["minutes"]["temporada"] or {}
    o, u = th["Over"], th["Under"]

    def row(title_start):
        return next((r for r in x["matrix"] if r["title"].startswith(title_start)), None)

    def cells_txt(r, L, side):
        if not r or L is None:
            return "sem dados"
        return "; ".join(f"{c['lab']} {pct(_side_f(c['lv'].get(str(L)), side))} ({c['n']} j)" for c in r["cells"])
    Lo, Lu = o["level"], u["level"]
    ref = Lo if Lo is not None else Lu
    sd = "Over" if Lo is not None else "Under"
    exc = x.get("exceptions", {}).get("Over") or []
    expl = sum(1 for e in exc if e["cls"] == "atípico explicado")
    fac = {}
    for e in exc:
        for f in e["f"]:
            fac[f["k"]] = fac.get(f["k"], 0) + 1
    opp = x.get("opp", {})
    sim = opp.get("similar") or {}
    lay = opp.get("rel")
    A = {}
    A[1] = (f"{n1(S.get('mean'))} {ML[m]} por jogo em {S.get('n', 0)} jogos (mediana {n1(S.get('med'))}, faixa 10–90% {n1(S.get('q10'))}–{n1(S.get('q90'))}); "
            f"L5 {n1(L5.get('mean'))}; {n1(mins.get('mean'), 0)} min ({I['minutes_stability']}). Tendência: {I['trend']['label']}.") if S else "Sem jogos na amostra."
    A[2] = (f"Sustenta Over até {n1(Lo)} ({pct(o.get('f'))}) e Under a partir de {n1(Lu)} ({pct(u.get('f'))}); "
            f"zona de contexto {('–'.join(n1(v) for v in cv['context_zone'])) if cv['context_zone'] else '—'}; "
            f"produção atípica a partir de {n1(cv['atypical_from'])}.") if cv["n"] else "Sem jogos."
    A[3] = cells_txt(row("Resultado"), ref, sd)
    A[4] = cells_txt(row("Placar final ("), ref, sd)
    A[5] = cells_txt(row("Adversário em"), ref, sd)
    mt = [r for r in x["matrix"] if r["title"].startswith("Com ")]
    A[6] = ("Minutos: " + cells_txt(row("Minutos"), ref, sd) + ". Titularidade: " + cells_txt(row("Titularidade"), ref, sd) +
            (". " + " | ".join(r["title"] + ": " + cells_txt(r, ref, sd) for r in mt) if mt else ". Sem companheiro relevante identificado."))
    v = I["volume"]
    A[7] = (f"Volume ({v['col']}): temporada {n1(v['season'])}, L10 {n1(v['l10'])}, L5 {n1(v['l5'])}. {I['trend']['driver']}")
    A[8] = (f"{len(exc)} jogos abaixo de {n1(Lo)}: {expl} com fator observado ({', '.join(f'{k} {c}' for k, c in sorted(fac.items(), key=lambda z: -z[1]))})."
            if Lo is not None and exc else ("Nenhum jogo abaixo do nível de Over." if Lo is not None else "Sem nível de Over sustentado."))
    A[9] = ((f"Defesa: {lay}. " if lay else "") + (sim.get("txt") or "Sem jogadores semelhantes contra esta defesa."))
    cond = []
    if now.get("regime_min") is not None:
        cond.append(f"regime atual {n1(now['regime_min'], 0)} min (mediana da temporada {n1(mins.get('med'), 0)})")
    for k, lab in (now.get("cells") or {}).items():
        cond.append(f"{k}: {lab}")
    A[10] = "; ".join(cond) if cond else "Condições atuais indisponíveis."
    contra = [f["t"] for s in ("Over", "Under") for f in th[s]["flags"] if f["w"] in ("C", "D", "E")]
    A[11] = "; ".join(contra) if contra else "Nenhuma circunstância contrária identificada nos dados disponíveis."
    A[12] = (f"Sim: Under {n1(Lu)} sustentado em {pct(u['f'])} ({u.get('n')} j), classe {SPORT[u['cls']]}." if Lu is not None
             else "Não há sustentação própria para Under (nenhum degrau com ≥ 70% abaixo).")
    lv = [f"Over {n1(Lo)}" if Lo is not None else None, f"Under {n1(Lu)}" if Lu is not None else None]
    A[13] = ", ".join(z for z in lv if z) or "Nenhum nível sustentado."
    v71 = now.get("v71", {}).get(m) or {}
    sel = now.get("sel", {}).get(m)
    A[14] = ((f"V7.1 média {n1(v71.get('mean'))}, mediana {n1(v71.get('median'))}; " if v71 else "V7.1 sem projeção deste jogador. ") +
             (f"seleção do V7.1: {sel['side']} {n1(sel['line'])} ({pct(sel['chance'])})." if sel else "sem seleção do V7.1 nesta métrica."))
    e1 = now.get("e1_min")
    A[15] = (f"E1 (experimental) projeta {n1(e1, 0)} min (V3 {n1(now.get('proj_min'), 0)})." if e1 is not None else
             "E1 ainda não disponível nesta edição (entra no T-30/T-15 com a escalação).")
    lim = []
    if I.get("mixed_seasons"):
        lim.append("amostra inclui a temporada anterior")
    if cv["n"] < 20:
        lim.append(f"amostra de {cv['n']} jogos ({band(cv['n'])})")
    if I.get("starter_n", 0) < cv["n"]:
        lim.append(f"titularidade conhecida em {I.get('starter_n', 0)} de {cv['n']} jogos")
    lim.append("frequência histórica não é probabilidade calibrada; janelas e contextos se sobrepõem; sem tracking nem tempo à frente/atrás")
    A[16] = "; ".join(lim) + "."
    A[17] = (f"Over {n1(Lo)}: {SPORT[o['cls']]}" if Lo is not None else "Over: sem nível") + " · " + (f"Under {n1(Lu)}: {SPORT[u['cls']]}" if Lu is not None else "Under: sem nível")
    return {str(k): v for k, v in A.items()}


def integrate(th_side, mk, hist_at_line):
    """Classe integrada (§17) depois de congelar a tese esportiva e cruzar com o mercado.
    A casa só "confirma o campo" da tese quando oferece o nível esportivo (Over: linha ≤ nível; Under: linha ≥ nível).
    Linha fora do nível = a casa pede outra coisa: a tese fica inconclusiva para o mercado (não é alerta nem vira o outro lado)."""
    T = PAR["market"]
    cls = th_side["cls"]
    if cls == "F":
        return "Inconclusiva", ["leitura esportiva inconclusiva"]
    if cls == "D":
        return "Alerta ou contradição material", [f["t"] for f in th_side["flags"] if f["w"] == "D"]
    if not mk or mk.get("line") is None:
        return "Inconclusiva", ["sem mercado da casa para este jogador/métrica"]
    L, line, side = th_side["level"], mk["line"], th_side["side"]
    offered = line <= L if side == "Over" else line >= L
    if not offered:
        f = hist_at_line
        return "Inconclusiva", [f"a casa não oferece o nível esportivo: linha {line} × nível {L} "
                                f"(nessa linha o lado {side} tem {pct(f)} no histórico; exige produção {mk.get('requirement', '?')})"]
    if mk.get("div_pp") is not None and abs(mk["div_pp"]) >= T["divergence_alert_pp"]:
        return "Alerta ou contradição material", [f"V7.1 × casa sem margem divergem {mk['div_pp'] * 100:+.0f} p.p. (≥ 15) na linha {line}"]
    if cls == "E":
        return "Sinal experimental", [x["t"] for x in th_side["flags"] if x["w"] == "E"]
    if cls in ("B", "C"):
        return "Tese condicional", [x["t"] for x in th_side["flags"] if x["w"] in "BC"]
    if mk.get("stale"):
        return "Tese condicional", ["cotação desatualizada"]
    return "Tese fundamentada para investigação", [f"padrão robusto e a casa oferece {side} {line}, dentro do nível esportivo {L} (histórico {pct(hist_at_line)})"]


def hist_freq_at(vals, line, side):
    s = level_stats(vals, line)
    return s["f_over"] if side == "Over" else s["f_under"], s
