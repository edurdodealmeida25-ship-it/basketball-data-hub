"""BDH — ponte com o agente de mercado e de banca (agente_mercado_portatil/, versão 0.1 de 04/12/2026). Camada EXPERIMENTAL.

Pedido do Eduardo (04/12): ligar o agente de mercado e de banca do FDH à rotina da NBA, ao lado do modelo. Nada aqui entra no
V3 nem no V7.1 (congelados em c75efdd) e nada muda as seleções, os cartões, a múltipla ou os limiares do BDH. Os limiares da banca
(agente_mercado_portatil/config/banca.json) são PROVISÓRIOS e não mudam até ~1 semana de CLV medido.

Fonte de odds: as coletas que o BDH JÁ grava na SportsGameOdds (BDH_<d>_PRELIMINAR_ODDSMANHA_*.json às 07h30 e
BDH_<d>_<T60|T30>_ODDS_RAW_*.json perto dos jogos). O agente só converte esses arquivos (fontes/sportsgameodds.py, modo arquivo):
0 requisições e 0 objetos a mais no plano gratuito. A coleta da manhã faz o papel da "abertura" e a do T-30 o do "fechamento".

Comandos:
  pre        (PRELIMINAR, T60, T30) exporta as seleções e as pernas da múltipla no formato de apostas do agente, faz a leitura do
             mercado e a banca, grava BDH_<d>_<MODO>_MERCADO_{APOSTAS,LEITURA,BANCA}_<stamp>.json e encaixa os blocos
             "Leitura do mercado" e "Banca e seleção" na página ENXUTO da edição, depois da lista de seleções.
  auditoria  (manhã seguinte; também chamado por routine.py como-foi) CLV da entrada contra o fechamento justo, CLV em pontos
             quando a linha andou, e ROI com × sem o filtro da banca. Registro só por acréscimo em mercado/ (branch de registros).

Uso: python ops/mercado_agente.py pre --day-dir records/reports/<d> --mode T60 [--page <ENXUTO.html>]
     python ops/mercado_agente.py auditoria --records records --day <ontem> --players <parquet>
"""
import argparse
import glob
import html
import json
import os
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
AG = HERE.parent / "agente_mercado_portatil"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(AG))
from agente_mercado import banca as B  # noqa: E402
from agente_mercado import nucleo as N  # noqa: E402
from agente_mercado.fontes import sportsgameodds as SG  # noqa: E402

SP = ZoneInfo("America/Sao_Paulo")
CFG = N.carregar_config(str(AG / "config" / "esportes.json"))
EC = N.cfg_esporte(CFG, "nba")
BC = B.config(str(AG / "config" / "banca.json"))
TIPO = dict(pts="pontos", reb="rebotes", ast="assistencias", fg3m="cestas_de_3", pra="pts_reb_ast")
ROT = dict(pontos="pontos", rebotes="rebotes", assistencias="assistências", cestas_de_3="cestas de 3", pts_reb_ast="pts + reb + ast")
BOOK = dict(fanduel="FanDuel", draftkings="DraftKings", betmgm="BetMGM", caesars="Caesars", espnbet="ESPN BET", bovada="Bovada",
            unibet="Unibet", pointsbet="PointsBet", williamhill="William Hill")
MODES = ("PRELIMINAR", "T60", "T30")
MERCADO_DIR = ("mercado",)          # na branch de registros: mercado/clv/nba/registro_clv.jsonl e mercado/avaliacao/<d>.json
e = lambda x: html.escape(str(x))   # noqa: E731


def name_key(s):
    try:
        import odds_compare as OC   # apelidos do BDH (Herb/Herbert Jones...)
        return OC.name_key(s)
    except Exception:   # noqa: BLE001
        return N.norm_nome(s)


def _stamp(p):
    m = re.search(r"_(\d{8}T\d{6}Z)\.", Path(p).name)
    return m.group(1) if m else ""


# ------------------------------------------------------------------ coletas já gravadas -> cotações do agente
def raw_files(day_dir, ate=None):
    """Coletas da SGO do dia (manhã + T-60/T-30), em ordem de horário; só as feitas até 'ate' (datetime UTC)."""
    fs = [Path(f) for f in glob.glob(str(Path(day_dir) / "BDH_*_PRELIMINAR_ODDSMANHA_*.json"))]
    fs += [Path(f) for f in glob.glob(str(Path(day_dir) / "BDH_*_ODDS_RAW_*.json"))]
    out = []
    for f in fs:
        try:
            ev, q = SG.ler_arquivo(f)
        except Exception:   # noqa: BLE001
            continue
        qt = N.t(q)
        if ev and qt and (ate is None or qt <= ate):
            out.append((qt, f, ev))
    return sorted(out, key=lambda x: x[0])


def cotacoes(day_dir, ate=None, files=None):
    fs = files if files is not None else raw_files(day_dir, ate)
    cs = []
    for qt, _, ev in fs:
        cs += SG.converter(ev, "nba", EC, N.iso(qt))
    return cs


# ------------------------------------------------------------------ exportador: seleções do BDH -> apostas do agente
def _evento(events, start, player):
    """Evento da SGO do jogo: começa a até 45 min do horário da seleção e tem o jogador."""
    k, best = name_key(player), None
    for ev in events:
        st = N.t((ev.get("status") or {}).get("startsAt"))
        if not st or abs((st - start).total_seconds()) > 45 * 60:
            continue
        for p in (ev.get("players") or {}).values():
            nm = p.get("name") or f"{p.get('firstName', '')} {p.get('lastName', '')}".strip()
            if name_key(nm) == k:
                return ev, nm
        best = best or ev
    return best, None


def _preco(cs, eid, jogador, mercado, sel, linha):
    """Melhor odd entre as casas na MESMA linha da seleção (casa, odd) ou (None, None)."""
    k = name_key(jogador)
    best = (None, None)
    for c in cs:
        if (c["evento_id"] == eid and c["mercado"] == mercado and c["selecao"] == sel and c.get("linha") == linha
                and name_key(c.get("jogador")) == k and (best[1] is None or c["odd"] > best[1])):
            best = (c["casa"], c["odd"])
    return best


def _aposta(d, r, origem, mode, last, cs_last, casa=None, odd=None):
    """Uma linha (seleção ou perna) -> aposta no formato do GUIA do agente."""
    tipo = TIPO.get(r["metric"], r["metric"])
    side = "over" if str(r["side"]).lower().startswith("over") else "under"
    line = float(r["line"])
    start = N.t(r["start_utc"])
    ev, nm = _evento(last[2], start, r["player"]) if last else (None, None)
    teams = (ev or {}).get("teams") or {}
    a = {"id": f"{d}|{r['game']}|prop:{tipo}|{r['player']}|{side}|{line:g}", "origem": origem, "modo": mode,
         "mandante": SG._nome_time(teams.get("home")) if ev else str(r["game"]).split("@")[-1],
         "visitante": SG._nome_time(teams.get("away")) if ev else str(r["game"]).split("@")[0],
         "evento_id": (ev or {}).get("eventID"), "fonte": SG.NOME if ev else None, "inicio_utc": N.iso(start),
         "jogo": r["game"], "tip": r.get("tip"), "mercado": f"prop:{tipo}", "jogador": nm or r["player"], "jogador_bdh": r["player"],
         "player_id": int(r["player_id"]), "metric": r["metric"], "selecao": side, "linha": line,
         "chance_modelo": round(float(r["chance"]), 4), "odd_min_bdh": float(r["odd_min"]) if r.get("odd_min") not in (None, "") else None,
         "melhor": str(r.get("best", "")).strip().lower() == "true"}   # melhor linha do cartão no SELECOES (desempate da tese, 12/12)
    if odd is None and ev is not None:
        casa, odd = _preco(cs_last, ev["eventID"], a["jogador"], a["mercado"], side, line)
    gen = N.t(r.get("generated_at_utc")) or (last[0] if last else None)
    if odd:
        a.update(odd=round(float(odd), 3), casa=casa, preco_coleta_utc=N.iso(last[0]))
        reg = max(x for x in (gen, last[0]) if x)
    else:
        a.update(odd=None, casa=None, estimada=True)
        reg = gen
    a["registrado_em_utc"] = N.iso(reg)
    return a


def exportar(day_dir, mode, now=None):
    """Apostas desta edição: seleções do BDH (SELECOES da edição) e, na manhã, as pernas da múltipla (na casa do bilhete).
    Preço = melhor odd entre as casas na mesma linha, na coleta mais recente até agora. Sem preço: linha estimada (condicional)."""
    import pandas as pd
    now = now or N.agora()
    day_dir = Path(day_dir)
    d = day_dir.name
    fs = raw_files(day_dir, now)
    last = fs[-1] if fs else None
    cs_last = cotacoes(day_dir, files=[last]) if last else []
    out = {}
    sels = sorted(day_dir.glob(f"BDH_{d}_{mode}_SELECOES_*.csv"), key=_stamp)
    sels = [f for f in sels if _stamp(f) <= now.strftime("%Y%m%dT%H%M%SZ")]
    if mode == "PRELIMINAR":
        try:
            import multipla as MP
            _, X = MP.official_file(day_dir)
        except Exception:   # noqa: BLE001
            X = pd.DataFrame()
        if len(X) and "escopo" in X:
            for r in X[X.escopo == "multipla"].to_dict("records"):
                a = _aposta(d, r, "multipla", mode, last, cs_last, r.get("book"), r.get("odd"))
                a["multi_id"] = r.get("multi_id")
                a = out.setdefault(a["id"], a)
                # a mesma perna pode estar na dupla e na tripla (12/12: Harden e Suggs); antes só a 1ª múltipla ficava com ela
                ids = a.setdefault("multi_ids", [])
                if r.get("multi_id") and r.get("multi_id") not in ids:
                    ids.append(r.get("multi_id"))
    if sels:
        S = pd.read_csv(sels[-1], dtype={"game_id": str})
        for r in S.to_dict("records"):
            a = _aposta(d, r, "selecao", mode, last, cs_last)
            out.setdefault(a["id"], a)
    return list(out.values())


def multiplas(apostas):
    """Dupla/tripla da manhã no formato do agente (pernas = ids das apostas)."""
    M = {}
    for a in apostas:
        if a.get("origem") != "multipla":
            continue
        for mid in a.get("multi_ids") or ([a["multi_id"]] if a.get("multi_id") else []):
            M.setdefault(mid, []).append(a)
    out = []
    for mid, ps in M.items():
        oc = 1.0
        for p in ps:
            oc *= p["odd"] or 0
        out.append({"id": mid, "pernas": [p["id"] for p in ps], "odd_combinada": round(oc, 3) if oc else None})
    return out


def _uniao(listas):
    """Junta as apostas das edições do dia: vale a primeira versão COM preço (a entrada); sem preço em nenhuma, a primeira."""
    out = {}
    for xs in listas:
        for a in xs:
            k = a["id"]
            if k not in out or (out[k].get("odd") is None and a.get("odd") is not None):
                out[k] = a
    return out


def apostas_do_dia(day_dir, ate=None):
    fs = sorted(Path(day_dir).glob("BDH_*_MERCADO_APOSTAS_*.json"), key=_stamp)
    if ate is not None:
        fs = [f for f in fs if _stamp(f) <= ate.strftime("%Y%m%dT%H%M%SZ")]
    U = _uniao(json.loads(f.read_text(encoding="utf-8")) for f in fs)
    return [a for a in U.values() if not a.get("inicio_utc") or not a.get("registrado_em_utc") or N.t(a["registrado_em_utc"]) < N.t(a["inicio_utc"])]


# ------------------------------------------------------------------ HTML (blocos no estilo do relatório enxuto)
def _pc(x, d=1):
    return "—" if x is None else f"{x * 100:+.{d}f}%".replace(".", ",")


def _p(x):
    return "—" if x is None else f"{x * 100:.0f}%"


def _o(x):
    return "—" if not x else f"{float(x):.2f}".replace(".", ",")


def _u(x):
    return "—" if not x else f"{x:g}".replace(".", ",")


def _pts(x):
    return "—" if x is None else f"{x:+g}".replace(".", ",")


def _base(m):
    f = m.get("fonte_chance")
    if f:
        return re.sub(r"^consenso de 1 casas$", "1 casa (sem consenso)", f)
    if str(m.get("motivo") or "").startswith("linha não cotada"):
        return "nossa linha não está nas casas"
    return m.get("motivo") or ""


def _desc(a):
    lado = "Mais de" if a.get("selecao") == "over" else "Menos de"
    tipo = str(a.get("mercado", "")).split(":", 1)[-1]
    ln = "" if a.get("linha") is None else f"{a['linha']:g}".replace(".", ",")
    return (f"<b>{e(a.get('jogador_bdh') or a.get('jogador'))}</b> <small>{lado} {e(ln)} {e(ROT.get(tipo, tipo))} · "
            f"{e(a.get('jogo', ''))} {e(a.get('tip') or '')}{' · múltipla ' + e(', '.join(a.get('multi_ids') or [a.get('multi_id') or ''])) if a.get('origem') == 'multipla' else ''}</small>")


SELO = {"mercado concorda": "var(--over)", "mercado contra": "#b42318", "neutro": "var(--warn)", "sem leitura": "var(--mu)"}
CSS = ("<style>.ag .selo{font-size:12px;font-weight:600;border-radius:999px;padding:2px 8px;color:#fff;white-space:nowrap}"
       ".ag tr.done td{opacity:.45}.ag .exp{display:inline-block;font:600 11px Inter,sans-serif;border:1px solid var(--warn);color:var(--warn);"
       "border-radius:999px;padding:2px 8px;margin-left:8px;vertical-align:4px}</style>")


def banca_dados(BN):
    """Decisão da banca por linha, para o relatório enxuto mostrar em cada jogador a stake e a odd "vale a partir de".
    Só exibição: lê o que B.selecionar já decidiu, não recalcula nada."""
    out = []
    for x in BN.get("apostas") or []:
        a = x.get("aposta") or {}
        if a.get("linha") is None:
            continue
        out.append(dict(n=a.get("jogador_bdh") or a.get("jogador"), m=a.get("metric"), s=a.get("selecao"), l=a.get("linha"),
                        dec=x.get("decisao"), u=x.get("stake_u"), om=x.get("odd_entrada_min"), odd=a.get("odd"),
                        casa=BOOK.get(a.get("casa"), a.get("casa")), mot=x.get("motivo"), orig=a.get("origem"),
                        g=a.get("jogo"), tip=a.get("tip"), multi=a.get("multi_id"),
                        multis=a.get("multi_ids") or ([a["multi_id"]] if a.get("multi_id") else []),
                        corr=x.get("motivo") == "exposição correlacionada", corr_com=x.get("correlacionada_com")))
    js = json.dumps(dict(apostas=out, stake_max=BC["STAKE_MAX_U"], kelly=BC["KELLY_FRACAO"], peso=BC["PESO_MODELO"],
                         valor_min=BC["VALOR_MIN"]), ensure_ascii=False).replace("</", "<\\/")
    return f"<script type='application/json' id='bdh-banca'>{js}</script>"


def html_blocos(L, BN, now):
    itens = L["itens"]
    ini = {i["chave"]: N.t(i["aposta"].get("inicio_utc")) for i in itens}
    done = lambda k: ini.get(k) is not None and ini[k] <= now   # noqa: E731
    sel = L["resumo"]["selos"]
    H = [CSS, "<section class='band ag' id='mercado' style='border-top:1px solid var(--ln)'>" + banca_dados(BN) + "<div class='wrap'>",
         "<h2>Leitura do mercado<span class='exp'>experimental</span></h2>",
         "<p class='lead' style='margin-top:6px'>Para cada seleção e perna da múltipla: a odd que a casa paga na nossa linha, a odd justa "
         "do mercado (consenso das casas americanas sem margem; o plano da SportsGameOdds não traz Pinnacle nem Betfair), o valor da nossa "
         "odd contra essa odd justa e para onde a linha andou desde a coleta das 07h30. Não muda o modelo nem as seleções.</p>",
         "<div class='figs'>" + "".join(f"<div class='fg'><b>{v}</b><span>{e(k)}</span></div>" for k, v in
                                         [("apostas lidas", len(itens))] + sorted(sel.items(), key=lambda x: -x[1])) + "</div>"]
    rows = []
    for i in sorted(itens, key=lambda i: (done(i["chave"]), ini.get(i["chave"]) or now)):
        a, m = i["aposta"], i["mercado_leitura"]
        casa = f"{_o(a.get('odd'))} <small>{e(BOOK.get(a.get('casa'), a.get('casa') or ''))}</small>" if a.get("odd") else "<small>sem preço na linha</small>"
        mov = m.get("movimento") or "—"
        if m.get("linha_principal_agora") is not None and m.get("linha_principal_agora") != a.get("linha"):
            mov += f" <small>(linha principal {_u(m['linha_principal_agora'])})</small>"
        rows.append(f"<tr class='{'done' if done(i['chave']) else ''}'><td>{_desc(a)}</td><td>{casa}</td><td>{_o(m.get('odd_justa_mercado'))}</td>"
                    f"<td>{_pc(m.get('valor_vs_mercado'))}</td><td>{mov}</td>"
                    f"<td><span class='selo' style='background:{SELO.get(m['selo'], 'var(--mu)')}'>{e(m['selo'])}</span></td>"
                    f"<td><small>{e(_base(m))}</small></td></tr>")
    H.append("<div class='tw' style='margin-top:14px'><table><thead><tr><th>Seleção</th><th>Odd da casa</th><th>Odd justa</th><th>Valor</th>"
             "<th>Movimento</th><th>Selo</th><th>Base da chance</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")
    r = BN["resumo"]
    H += ["<h2 style='margin-top:30px'>Banca e seleção<span class='exp'>experimental</span></h2>",
          f"<p class='lead' style='margin-top:6px'>Mistura a chance do modelo ({BC['PESO_MODELO'] * 100:.0f}%) com a do mercado "
          f"({(1 - BC['PESO_MODELO']) * 100:.0f}%), corta o que não tem pelo menos {BC['VALOR_MIN'] * 100:.0f}% de valor, define a stake por Kelly "
          f"{_u(BC['KELLY_FRACAO'])} (teto {BC['STAKE_MAX_U']:g} u) e aplica os limites por jogo e por dia. Limiares provisórios, revistos depois de "
          "cerca de 1 semana de CLV medido. Sem preço na nossa linha, a aposta fica condicional: só entra se a casa pagar a odd mínima.</p>",
          "<div class='figs'>" + "".join(f"<div class='fg'><b>{v}</b><span>{e(k)}</span></div>" for k, v in
                                          [("aprovadas", r["aprovadas"]), ("condicionais", r["condicionais"]),
                                           ("exposição", f"{r['exposicao_u']:g} u".replace(".", ",")),
                                           ("cortadas", sum(r["cortes"].values()))]) + "</div>"]
    rows = []
    ordem = {"aprovada": 0, "condicional": 1}
    for x in sorted(BN["apostas"], key=lambda x: (done(x["chave"]), ordem.get(x["decisao"], 2), -(x.get("ve_u") or 0))):
        a = x["aposta"]
        mot = x.get("motivo") or (f"entra se a casa pagar {_o(x.get('odd_entrada_min'))} ou mais" if x["decisao"] == "condicional" else "")
        cor = {"aprovada": "var(--over)", "condicional": "var(--warn)"}.get(x["decisao"], "var(--mu)")
        rows.append(f"<tr class='{'done' if done(x['chave']) else ''}'><td>{_desc(a)}</td>"
                    f"<td><span class='selo' style='background:{cor}'>{e(x['decisao'])}</span></td>"
                    f"<td>{_u(x.get('stake_u'))}</td><td>{e(x.get('confianca') or '')}</td>"
                    f"<td>{_p(x.get('chance_modelo'))} · {_p(x.get('chance_mercado'))} → <b>{_p(x.get('chance'))}</b></td>"
                    f"<td>{_pc(x.get('valor'))}</td><td><small>{e(mot)}</small></td></tr>")
    for m in BN.get("multiplas") or []:
        cor = "var(--over)" if m["decisao"] == "aprovada" else "var(--mu)"
        rows.append(f"<tr><td><b>Múltipla {e(m.get('id'))}</b> <small>{len(m.get('pernas') or [])} pernas · odd {_o(m.get('odd_combinada'))}</small></td>"
                    f"<td><span class='selo' style='background:{cor}'>{e(m['decisao'])}</span></td><td>{e(m.get('stake_u') or '—')}</td><td></td>"
                    f"<td>{_p(m.get('chance'))}</td><td>{_pc(m.get('valor'))}</td><td><small>{e(m.get('motivo') or '')}</small></td></tr>")
    H.append("<div class='tw' style='margin-top:14px'><table><thead><tr><th>Seleção</th><th>Decisão</th><th>Stake (u)</th><th>Conf.</th>"
             "<th>Chance: modelo · mercado → mistura</th><th>Valor</th><th>Motivo</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table></div>")
    H.append(f"<p class='note' style='margin-top:10px'>Agente de mercado {e(L.get('versao'))} e {e(BN.get('versao'))} · coletas da SportsGameOdds já "
             f"gravadas pelo BDH (0 objetos a mais) · gerado às {now.astimezone(SP):%H:%M} (Brasília).</p></div></section>")
    return "".join(H)


def inject(page, blk):
    """Encaixa os blocos na Visão geral do ENXUTO, logo depois da lista de seleções (antes das guias dos jogos)."""
    if "id='mercado'" in page:
        page = re.sub(r"<style>\.ag .*?</section>", "", page, count=1, flags=re.S)
    i = page.find('<div id="gpanes">')
    j = page.rfind("</div>", 0, i) if i >= 0 else -1
    return page[:j] + blk + page[j:] if j >= 0 else page + blk


# ------------------------------------------------------------------ pré-jogo
def cmd_pre(z, now=None):
    now = now or N.agora()
    day_dir = Path(z.day_dir)
    d, mode = day_dir.name, z.mode
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    novas = exportar(day_dir, mode, now)
    antes = apostas_do_dia(day_dir, now)
    U = _uniao([antes, novas])
    ap = [a for a in U.values() if not a.get("inicio_utc") or N.t(a["inicio_utc"]) > now or a["id"] in {x["id"] for x in antes}]
    fa = day_dir / f"BDH_{d}_{mode}_MERCADO_APOSTAS_{stamp}.json"
    fa.write_text(json.dumps(novas, ensure_ascii=False, indent=1), encoding="utf-8")
    fs = raw_files(day_dir, now)
    L = N.leitura(ap, cotacoes(day_dir, files=fs), EC, now)
    L["coletas"] = [f.name for _, f, _ in fs]
    BN = B.selecionar(L, multiplas(ap), BC)
    (day_dir / f"BDH_{d}_{mode}_MERCADO_LEITURA_{stamp}.json").write_text(json.dumps(L, ensure_ascii=False, indent=1), encoding="utf-8")
    (day_dir / f"BDH_{d}_{mode}_MERCADO_BANCA_{stamp}.json").write_text(json.dumps(BN, ensure_ascii=False, indent=1), encoding="utf-8")
    if z.page and Path(z.page).exists():
        p = Path(z.page)
        p.write_text(inject(p.read_text(encoding="utf-8"), html_blocos(L, BN, now)), encoding="utf-8")
    out = dict(mercado="ok", apostas_novas=len(novas), apostas_lidas=len(ap), com_preco=sum(1 for a in ap if a.get("odd")),
               coletas=len(fs), selos=L["resumo"]["selos"], banca=BN["resumo"], pagina=z.page or None)
    print(json.dumps(out, ensure_ascii=False))
    return out


# ------------------------------------------------------------------ auditoria (manhã seguinte)
def resultados(apostas, act):
    """{chave: ganhou | perdeu | devolvida} com o resultado real (quem não jogou = devolvida)."""
    import numpy as np
    out = {}
    if act is None or len(act) == 0:
        return out
    a = act.copy()
    a["player_id"] = a.player_id.astype("int64")
    for x in apostas:
        r = a[(a.player_id == int(x["player_id"])) & (a.minutes_numeric.fillna(0) > 0)]
        k = N.chave_aposta(x)
        if r.empty or x.get("metric") not in r:
            out[k] = "devolvida"
            continue
        v = float(r.iloc[0][x["metric"]])
        if not np.isfinite(v) or v == x["linha"]:
            out[k] = "devolvida"
        else:
            out[k] = "ganhou" if ((v > x["linha"]) == (x["selecao"] == "over")) else "perdeu"
    return out


def banca_do_dia(day_dir, apostas):
    """A decisão da banca que vale para cada aposta: a primeira tomada com a mesma entrada (odd e casa) antes do jogo."""
    kept = {a["id"]: a for a in apostas}
    dec = {}
    mult = {}
    for f in sorted(Path(day_dir).glob("BDH_*_MERCADO_BANCA_*.json"), key=_stamp):
        BN = json.loads(f.read_text(encoding="utf-8"))
        for x in BN["apostas"]:
            k = x["chave"]
            if k in kept and k not in dec and x["aposta"].get("odd") == kept[k].get("odd") and x["aposta"].get("casa") == kept[k].get("casa"):
                dec[k] = x
        for m in BN.get("multiplas") or []:
            mult.setdefault(m.get("id"), m)
    for k, a in kept.items():
        dec.setdefault(k, {"chave": k, "aposta": a, "decisao": "cortada", "motivo": "sem decisão da banca antes do jogo"})
    return {"versao": B.VERSAO, "apostas": list(dec.values()), "multiplas": list(mult.values())}


def _soma(avs):
    tot = {}
    for k in ("sem_filtro_1u", "com_filtro_1u", "com_filtro_stake"):
        n = sum(a[k]["n"] for a in avs)
        ap = sum(a[k]["apostado_u"] for a in avs)
        lu = sum(a[k]["lucro_u"] for a in avs)
        tot[k] = {"n": n, "apostado_u": round(ap, 2), "lucro_u": round(lu, 2), "roi": round(lu / ap, 3) if ap else None}
    return tot


def audit(records, day, act, no_ledger=False):
    rec = Path(records)
    day_dir = rec / "reports" / day
    ap = apostas_do_dia(day_dir)
    if not ap:
        return None
    R = N.clv(ap, cotacoes(day_dir), EC)
    R["data"] = day
    res = resultados(ap, act)
    BN = banca_do_dia(day_dir, ap)
    A = B.avaliar(BN, res, R)
    A["data"] = day
    base = rec.joinpath(*MERCADO_DIR)
    reg = base / "clv" / "nba" / "registro_clv.jsonl"
    avd = base / "avaliacao"
    if not no_ledger:
        N.registrar(str(reg), R, day)
        (base / "clv" / "nba").mkdir(parents=True, exist_ok=True)
        cf = base / "clv" / "nba" / f"clv_{day}.json"
        if not cf.exists():
            cf.write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
        avd.mkdir(parents=True, exist_ok=True)
        af = avd / f"{day}.json"
        if not af.exists():
            af.write_text(json.dumps(A, ensure_ascii=False, indent=1), encoding="utf-8")
    avs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(avd.glob("*.json"))] if avd.exists() else []
    if no_ledger or not any(a.get("data") == day for a in avs):
        avs = [a for a in avs if a.get("data") != day] + [A]
    acum = N.acumulado(str(reg)) if reg.exists() else {"dias": [], "geral": {"n": 0}, "pontos": {"n": 0}}
    if no_ledger or day not in acum["dias"]:
        prev = N.ler_json_ou_jsonl(str(reg)) if reg.exists() else []
        xs = [x for x in prev if x.get("data") != day] + [dict(l, data=day) for l in R["apostas"]]
        acum = {"dias": sorted({x["data"] for x in xs}), "geral": N._grupo([x.get("clv") for x in xs]),
                "pontos": N._grupo([x.get("clv_pontos") for x in xs])}
    return dict(clv=R, aval=A, banca=BN, res=res, acum=acum, acum_roi=_soma(avs), dias_roi=len(avs))


def _g(g, pts=False):
    if not g or not g.get("n"):
        return "—"
    if pts:
        return f"{g['n']}: {g['clv_medio']:+.2f} pts".replace(".", ",") + f" <small>({_p(g['taxa_positivos'])} a favor)</small>"
    return f"{g['n']}: <b>{_pc(g['clv_medio'])}</b> <small>({_p(g['taxa_positivos'])} positivos)</small>"


def _roi(x):
    return "—" if not x or not x.get("n") else f"{x['n']}: <b>{_pc(x['roi'])}</b> <small>({x['lucro_u']:+.2f} u em {x['apostado_u']:g} u)</small>".replace(".", ",")


def audit_html(X, day):
    import pandas as pd
    H = ["<h3 id='clv-agente'>CLV da entrada e banca (agente de mercado, experimental)</h3>",
         "<p class='mu'>Complementa a tabela acima. Lá a pergunta é se a linha da manhã foi melhor que a de fechamento, no consenso. Aqui é a nossa "
         "entrada: a melhor odd entre as casas na linha de cada seleção, no horário em que ela foi gravada, contra a chance justa no fechamento "
         "(última coleta até 60 min antes do jogo, consenso das casas sem margem). <b>CLV</b> = odd de entrada × chance justa no fechamento − 1. "
         "Quando a nossa linha sumiu do fechamento, vale o <b>CLV em pontos</b> (quanto a linha principal andou a nosso favor). "
         "<b>ROI com filtro</b> = só as apostas que a banca aprovou antes do jogo; sem filtro = todas, 1 u cada. Limiares provisórios.</p>"]
    if X is None:
        H.append(f"<p>Rodada de {pd.Timestamp(day):%d/%m}: o agente ainda não tinha apostas exportadas.</p>")
        return "".join(H)
    R, A, ac, ar = X["clv"], X["aval"], X["acum"], X["acum_roi"]
    s = R["resumo"]
    sit = ", ".join(f"{k}: {v}" for k, v in s["situacoes"].items())
    H.append("<div class='tw'><table><thead><tr><th></th><th class='n'>CLV médio (casos: % positivos)</th><th class='n'>CLV em pontos</th>"
             "<th class='n'>ROI sem filtro (1 u)</th><th class='n'>ROI com filtro (1 u)</th><th class='n'>ROI com filtro (stake)</th></tr></thead><tbody>"
             f"<tr><td>Rodada de {pd.Timestamp(day):%d/%m}</td><td class='n'>{_g(s['todas'])}</td><td class='n'>{_g(s['clv_em_pontos'], True)}</td>"
             f"<td class='n'>{_roi(A['sem_filtro_1u'])}</td><td class='n'>{_roi(A['com_filtro_1u'])}</td><td class='n'>{_roi(A['com_filtro_stake'])}</td></tr>"
             f"<tr><td>Acumulado ({len(ac['dias'])} rodada(s) com CLV, {X['dias_roi']} com ROI)</td><td class='n'>{_g(ac['geral'])}</td>"
             f"<td class='n'>{_g(ac['pontos'], True)}</td><td class='n'>{_roi(ar['sem_filtro_1u'])}</td><td class='n'>{_roi(ar['com_filtro_1u'])}</td>"
             f"<td class='n'>{_roi(ar['com_filtro_stake'])}</td></tr></tbody></table></div>")
    H.append(f"<p class='mu'>Situação no fechamento: {e(sit)}.</p>")
    dec = {x["chave"]: x for x in X["banca"]["apostas"]}
    rows = []
    for l in R["apostas"]:
        a, f = l["aposta"], l["fechamento"]
        x = dec.get(l["chave"], {})
        rows.append(f"<tr><td>{_desc(a)}</td><td class='n'>{_o(a.get('odd'))} <span class='mu'>{e(BOOK.get(a.get('casa'), a.get('casa') or ''))}</span></td>"
                    f"<td class='n'>{_o(f.get('odd_justa'))}</td><td class='n'>{_pc(l.get('clv'))}</td>"
                    f"<td class='n'>{_pts(l.get('clv_pontos'))}</td>"
                    f"<td>{e(x.get('decisao', '—'))}{' ' + e(x['stake_u']) + ' u' if x.get('stake_u') else ''}</td>"
                    f"<td>{e(X['res'].get(l['chave'], '—'))}</td><td class='mu'>{e(l.get('situacao') or '')}</td></tr>")
    H.append("<details><summary>Aposta por aposta</summary><div class='tw'><table><thead><tr><th>Seleção</th><th class='n'>Entrada</th>"
             "<th class='n'>Odd justa no fechamento</th><th class='n'>CLV</th><th class='n'>Pontos</th><th>Banca</th><th>Resultado</th><th>Fechamento</th>"
             f"</tr></thead><tbody>{''.join(rows)}</tbody></table></div></details>")
    if len(ac["dias"]) < 7:
        H.append("<p><b>Leitura:</b> amostra curta. Os limiares da banca só serão revistos depois de cerca de 1 semana de CLV medido.</p>")
    return "".join(H)


def audit_block(records, day, act, no_ledger=False):
    return audit_html(audit(records, day, act, no_ledger), day)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("pre")
    a.add_argument("--day-dir", required=True)
    a.add_argument("--mode", required=True, choices=MODES)
    a.add_argument("--page")
    a = sub.add_parser("auditoria")
    a.add_argument("--records", required=True)
    a.add_argument("--day", required=True)
    a.add_argument("--players", required=True)
    a.add_argument("--no-ledger", action="store_true")
    z = ap.parse_args()
    if z.cmd == "pre":
        cmd_pre(z)
    else:
        import pandas as pd
        import routine
        X = audit(z.records, z.day, routine.actuals(pd.read_parquet(z.players), z.day), z.no_ledger)
        print(json.dumps(None if X is None else dict(clv=X["clv"]["resumo"], roi=X["aval"]), ensure_ascii=False))


if __name__ == "__main__":
    main()
