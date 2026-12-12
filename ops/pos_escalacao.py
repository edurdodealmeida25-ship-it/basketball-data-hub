"""BDH · Edição pós-escalação (pedido do Eduardo de 11/12/2026 para o site FDH).

Quando a NBA confirma os titulares (~30 min antes do jogo), recalcula minutos, projeções e chances dos jogadores dos jogos com
escalação confirmada e grava uma edição nova da página (BDH_<d>_POSESC_ENXUTO_<carimbo>.html), que o site importa como a mais
recente. Cada jogo ganha `escalacao` e cada seleção/jogador que mudou ganha `mudou_escalacao`.

Recálculo (regras em ops/pos_escalacao.json):
- ausência confirmada (inativo na escalação ou fora no boletim): minutos e arremessos redistribuídos pelos jogos da equipe sem o
  jogador na temporada (ops/leitura.com_sem: encolhimento para o padrão com poucos jogos; n_jogos informado);
- titular novo (titular hoje, titular em < 40% dos últimos jogos): minutos = média dele como titular na temporada (cache ESPN de
  titulares do E1), encolhida para o modelo congelado do E1 quando há poucos jogos; produção = taxa por minuto do V3;
- titular habitual que vai para o banco: minutos do modelo congelado do E1; produção pela taxa por minuto do V3;
- jogador em dúvida que joga: projeção normal (o V3 não descontava a dúvida);
- chance: escada do motor deslocada pela variação da projeção (aproximação).
Seleção que deixa de passar na regra (chance ≥ 55%, odd ≥ 1,30, odd × chance ≥ 1) fica com efeito "saiu" e o motivo; seleção que
passa a entrar recebe nova_por_escalacao. Jogo sem escalação confirmada mantém a projeção e recebe status "provavel"/"pendente".

O que NÃO faz: não grava SELECOES, banca, stakes nem múltipla; não muda V3/V7.1. A seleção oficial do dia continua a pré-escalação.
Registro próprio: BDH_<d>_POSESC_REGISTRO_<carimbo>.json (auditoria separada). Sem marcação individual (sem tracking).

Uso: python ops/pos_escalacao.py --day-dir records/reports/<d> --rec-dir <registro> --records records
                                 --players <players.parquet> --teams <teams.parquet> [--now ISO]
"""
from __future__ import annotations

import argparse
import copy
import glob
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE / "intel"))
import leitura as LT  # noqa: E402

CFG = json.loads((HERE / "pos_escalacao.json").read_text(encoding="utf-8"))
MET = ("pts", "reb", "ast", "fg3m")
BRT = timezone(timedelta(hours=-3))
_ST = re.compile(r"(\d{8}T\d{6}Z)")


def _stamp(f):
    m = _ST.search(str(f))
    return m.group(1) if m else ""


def _dt(st):
    return datetime.strptime(st, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)


def hhmm(t):
    return t.astimezone(BRT).strftime("%Hh%M")


def latest(day_dir, pat, now):
    fs = [f for f in glob.glob(str(Path(day_dir) / pat)) if _stamp(f) and _dt(_stamp(f)) <= now and not re.search(r"_(RADAR|PREVIA)_", f)]
    return sorted(fs, key=_stamp)[-1] if fs else None


# ------------------------------------------------------------------ titulares históricos (cache ESPN do E1)
def starter_minutes(p, S, target):
    """{player_id: (n_jogos_titular, média_min_titular)} na temporada atual até a véspera."""
    if S is None or S.empty:
        return {}
    b = p[(p.mins > 0) & (p.game_date < pd.Timestamp(target)) & (p.season_label == p.season_label.max())][["game_date", "team_id", "player_id", "mins"]]
    b = b.merge(S, on=["game_date", "team_id", "player_id"], how="inner")
    b = b[b.starter.astype(str) == "True"]
    return {int(k): (int(len(g)), float(g.mins.mean())) for k, g in b.groupby("player_id")}


# ------------------------------------------------------------------ recálculo de um jogador
def recalcula(ctx, x, tid, esc_t, out_ids, e1, st_hist, doubt0, banco_e1=True, no_motor=frozenset()):
    """x = entrada do search (n, t, mn, m{metric:{v3, lad}}). Devolve dict com minutos/projeções depois e o motivo, ou None."""
    C = CFG
    pid = ctx.pid(x["n"], x.get("t"))
    mn = x.get("mn")
    if pid is None or mn is None:
        return None
    if pid in out_ids:
        return dict(pid=pid, fora=True, min_antes=mn, min_depois=0.0, proj={m: (v.get("v3"), 0.0) for m, v in (x.get("m") or {}).items()},
                    motivo=out_ids[pid], n_jogos=None)
    tit = pid in esc_t["titulares"]
    E = e1.get(pid, {})
    st_rec = E.get("st_rec")
    motivo, n_j = [], None
    rate = True
    if tit and st_rec is not None and st_rec <= C["titular_novo"]["st_rec_max"]:
        n, mh = st_hist.get(pid, (0, None))
        base = E.get("e1_min", mn)
        k = C["titular_novo"]["encolhimento_k"]
        md = (n * mh + k * base) / (n + k) if n >= C["titular_novo"]["min_jogos_titular"] and mh else base
        motivo.append(f"titular hoje (titular em {100 * st_rec:.0f}% dos últimos jogos); "
                      + (f"média de {LT.n1(mh)} min nos {n} jogos como titular" if n >= C["titular_novo"]["min_jogos_titular"] and mh else "minutos do modelo do E1 (poucos jogos como titular)"))
        n_j = n
    elif banco_e1 and not tit and st_rec is not None and st_rec >= C["rebaixado"]["st_rec_min"]:
        md = E.get("e1_min", mn)
        motivo.append(f"fora do quinteto hoje (titular em {100 * st_rec:.0f}% dos últimos jogos); minutos do modelo do E1")
    else:
        md, rate = mn, False
    # redistribuição pelas ausências confirmadas (só quando a titularidade não foi o motor da mudança)
    dmet = {}
    redis_ids = [a for a in out_ids if a not in no_motor]   # contagem única: o V7.1 já redistribuiu quem estava fora no boletim
    if not rate and redis_ids:
        dmin = 0.0
        for aid in redis_ids:
            for m in (x.get("m") or {}):
                r = LT.com_sem(ctx, tid, pid, aid, m)
                if r["mensuravel"]:
                    dmet[m] = dmet.get(m, 0.0) + r["ajustado"]["m"]
                    if m == next(iter(x["m"])):
                        dmin += r["ajustado"]["mins"]
                        n_j = (n_j or 0) + r["n_sem"]
        if dmet:
            md = mn + dmin
            motivo.append("sem " + ", ".join(ctx.names.get(a, str(a)) for a in redis_ids) + f" ({n_j} jogos da equipe sem ele(s) na temporada, com encolhimento)")
    if not rate and out_ids and not redis_ids:
        motivo.append("ausências já embutidas na projeção do motor (fora no boletim)")
    if pid in doubt0:
        motivo.append(f"estava {doubt0[pid]} no boletim e está na escalação: projeção normal")
    proj = {}
    for m, v in (x.get("m") or {}).items():
        v3 = v.get("v3")
        if v3 is None:
            continue
        if rate:
            proj[m] = (v3, v3 * md / mn if mn else v3)
        else:
            proj[m] = (v3, v3 + dmet.get(m, 0.0))
    return dict(pid=pid, fora=False, min_antes=mn, min_depois=float(md), proj=proj, motivo="; ".join(motivo), n_jogos=n_j, titular=tit)


def mudou(r):
    C = CFG["mudanca_min"]
    if r is None:
        return False
    if r["fora"] or "projeção normal" in r["motivo"]:
        return True
    if abs(r["min_depois"] - r["min_antes"]) >= C["minutos"]:
        return True
    return any(a and abs(b - a) / max(a, 0.5) >= C["projecao_rel"] for a, b in r["proj"].values())


def chance_lado(lad, line, side, delta, c0=None):
    over0, over1 = LT.interp_over(lad, line), LT.interp_over(lad, line - delta)
    if over0 is None:
        return None, None
    a = c0 if c0 is not None else (over0 if side == "Over" else 1 - over0)
    b = a + (over1 - over0) * (1 if side == "Over" else -1)
    return a, float(min(max(b, 0.0), 1.0))


def passa(ch, odd):
    R = CFG["regra"]
    return ch is not None and ch >= R["chance_min"] and odd is not None and odd >= R["odd_min_casa"] and (not R["exige_valor"] or odd * ch >= 1)


def efeito_pick(pk, r, lad):
    side, L, m = pk["side"], float(pk["line"]), pk["m"]
    odd = LT.num(pk.get("odd"))
    if r["fora"]:
        return dict(minutos_antes=r["min_antes"], minutos_depois=0.0, projecao_antes=pk.get("v3"), projecao_depois=0.0,
                    chance_antes=round((pk.get("prob") or 0) / 100, 3), chance_depois=0.0, odd_min_nova=None, efeito="saiu",
                    motivo=f"{pk['n']} fora: {r['motivo']}")
    a, d = r["proj"].get(m, (pk.get("v3"), pk.get("v3")))
    c0 = (pk.get("prob") or 0) / 100
    _, c1 = chance_lado(lad, L, side, (d or 0) - (a or 0), c0)
    if c1 is None:
        c1 = c0
    E = CFG["efeito_pp"]
    other = 1 - c1
    if other >= CFG["regra"]["chance_min"]:
        ef = "inverte"
    elif not passa(c1, odd):
        ef = "saiu"
    elif c1 - c0 >= E:
        ef = "reforça"
    elif c0 - c1 >= E:
        ef = "enfraquece"
    else:
        ef = "neutro"
    mot = r["motivo"] + (f". Com a escalação a chance fica {100 * c1:.0f}%: deixa de passar na regra (≥ 55%, odd × chance ≥ 1)" if ef == "saiu" else "")
    mot += (f". Com a escalação o lado oposto passa a {100 * other:.0f}%" if ef == "inverte" else "")
    return dict(minutos_antes=round(r["min_antes"], 1), minutos_depois=round(r["min_depois"], 1), projecao_antes=round(a, 1) if a is not None else None,
                projecao_depois=round(d, 1) if d is not None else None, chance_antes=round(c0, 3), chance_depois=round(c1, 3),
                odd_min_nova=round(1 / c1, 2) if c1 > 0 else None, efeito=ef, motivo=mot.strip("; "), n_jogos=r.get("n_jogos"))


# ------------------------------------------------------------------ edição
def build(D, ctx, esc, esc_name, esc_time, e1, st_hist, status0, now):
    """Aplica a escalação a D (cópia da última edição do dia). Devolve D novo e o registro."""
    D = copy.deepcopy(D)
    reg, jog = [], []
    lads = {(s["n"], m): v.get("lad") for s in D.get("search", []) for m, v in (s.get("m") or {}).items()}
    games_abs = {}
    for g in D.get("games", []):
        if g.get("started"):
            continue   # jogo iniciado: mantém o retrato herdado (ver herdar)
        tids = {ab: ctx.ab2id.get(ab) for ab in (g["away"], g["home"])}
        sts = [esc.get(t, {}).get("status") for t in tids.values()]
        status = "confirmada" if all(s == "Confirmed" for s in sts) else ("provavel" if all(s in ("Confirmed", "Expected") for s in sts) else "pendente")
        blk = dict(status=status, hora=hhmm(esc_time) if esc_time else None, fonte="NBA (escalações oficiais) + boletim oficial", arquivo=esc_name,
                   titulares={ab: [esc[t]["nomes"].get(pid, ctx.names.get(pid, str(pid))) for pid in esc[t]["titulares"]] for ab, t in tids.items() if t in esc},
                   fora=[], ganham_minutos=[])
        g["escalacao"] = blk
        if status != "confirmada":
            continue
        gname = f"{g['away']} @ {g['home']}"
        R = {}
        no_motor = frozenset(pid for pid, s in ctx.status.items() if s == "out")
        g_abs = games_abs.setdefault(g["id"], {})
        unica = bool(CFG.get("contagem_unica"))
        R_alt = {}
        for ab, tid in tids.items():
            t = esc[tid]
            out = {pid: "inativo na escalação" for pid in t["inativos"]}
            for pid, s in ctx.status.items():
                if s == "out" and (tid, pid) in ctx.mpg.index:
                    out.setdefault(pid, "fora no boletim")
            out = {pid: why for pid, why in out.items() if (tid, pid) in ctx.mpg.index and ctx.mpg[(tid, pid)] >= CFG["relevante_min_mpg"]}
            g_abs[tid] = {pid: pid not in no_motor for pid in out}   # redistribuição nova (só auditoria): novo = o motor não sabia
            blk["fora"] += [dict(jogador=ctx.names.get(pid, t["nomes"].get(pid, str(pid))), time=ab, motivo=why) for pid, why in out.items()]
            doubt0 = {pid: {"questionable": "questionável", "doubtful": "duvidoso"}[s] for pid, s in status0.items() if s in ("questionable", "doubtful")}
            for x in (s for s in D.get("search", []) if s.get("g") == gname and s.get("t") == ab):
                nm_ = no_motor if unica else frozenset()
                r = recalcula(ctx, x, tid, t, out, e1, st_hist, doubt0, no_motor=nm_)
                rb = recalcula(ctx, x, tid, t, out, e1, st_hist, doubt0, banco_e1=False, no_motor=nm_)   # variante auditada: banco mantém o V3
                ra = recalcula(ctx, x, tid, t, out, e1, st_hist, doubt0, no_motor=frozenset() if unica else no_motor)   # a outra contagem
                if ra is not None:
                    R_alt[x["n"]] = ra
                if r is not None:
                    jog.append(dict(jogo=g["id"], jogador=x["n"], pid=r["pid"], time=ab, fora=r["fora"], min_antes=r["min_antes"],
                                    min_completo=round(r["min_depois"], 2), min_sem_e1=round(rb["min_depois"], 2) if rb else None,
                                    **{("min_contagem_dupla" if unica else "min_contagem_unica"): round(ra["min_depois"], 2) if ra else None},
                                    proj={m: dict(antes=a, completo=round(b, 2), sem_e1=round(rb["proj"][m][1], 2) if rb and m in rb["proj"] else None)
                                          for m, (a, b) in r["proj"].items() if a is not None}))
                if not mudou(r):
                    continue
                R[x["n"]] = r
                pm = r["proj"].get("pts") or next(iter(r["proj"].values()), (None, None))
                x["mudou_escalacao"] = dict(minutos_antes=round(r["min_antes"], 1), minutos_depois=round(r["min_depois"], 1),
                                            projecao_antes=round(pm[0], 1) if pm[0] is not None else None,
                                            projecao_depois=round(pm[1], 1) if pm[1] is not None else None,
                                            mercados={m: dict(antes=round(a, 1), depois=round(b, 1)) for m, (a, b) in r["proj"].items() if a is not None},
                                            efeito="saiu" if r["fora"] else "neutro", motivo=r["motivo"], n_jogos=r.get("n_jogos"))
                if not r["fora"] and r["min_depois"] - r["min_antes"] >= CFG["ganha_minutos_min"]:
                    blk["ganham_minutos"].append(dict(jogador=x["n"], time=ab, min_antes=round(r["min_antes"], 1), min_depois=round(r["min_depois"], 1),
                                                      motivo=r["motivo"], n_jogos=r.get("n_jogos")))
        blk["ganham_minutos"].sort(key=lambda z: -(z["min_depois"] - z["min_antes"]))
        # seleções existentes
        for pk in g["picks"]:
            r = R.get(pk["n"])
            if r is None:
                continue
            me = efeito_pick(pk, r, lads.get((pk["n"], pk["m"])))
            ra = R_alt.get(pk["n"])
            ma = efeito_pick(pk, ra, lads.get((pk["n"], pk["m"]))) if ra is not None else me
            me["chance_contagem_unica" if unica else "chance_contagem_dupla"] = me["chance_depois"]
            me["chance_contagem_dupla" if unica else "chance_contagem_unica"] = ma["chance_depois"]
            pk["mudou_escalacao"] = me
            if me["efeito"] != "neutro" and "leitura" in pk:
                (pk["leitura"]["fatores"] if me["efeito"] == "reforça" else pk["leitura"]["contra"]).insert(0, "Escalação: " + me["motivo"])
        # novas por escalação (linha real de uma casa, coleta recente)
        nv = novas(ctx, g, D, R, lads, now)
        for pk in nv:   # a outra contagem para a mesma linha (auditoria única × dupla)
            me, ra = pk["mudou_escalacao"], R_alt.get(pk["n"])
            alt = me["chance_antes"]
            if ra is not None and pk["m"] in ra["proj"]:
                a_, d_ = ra["proj"][pk["m"]]
                _, c = chance_lado(lads.get((pk["n"], pk["m"])), float(pk["line"]), pk["side"], (d_ or 0) - (a_ or 0), me["chance_antes"])
                alt = round(c, 3) if c is not None else alt
            me["chance_contagem_unica" if unica else "chance_contagem_dupla"] = me["chance_depois"]
            me["chance_contagem_dupla" if unica else "chance_contagem_unica"] = alt
        g["picks"] += nv
        for pk in g["picks"]:
            if "mudou_escalacao" in pk or pk.get("nova_por_escalacao"):
                me = pk.get("mudou_escalacao", {})
                reg.append(dict(jogo=g["id"], sigla=f"{g['away']}@{g['home']}", jogador=pk["n"], pid=ctx.pid(pk["n"], pk.get("t")), mk=pk["m"],
                                lado=pk["side"], linha=pk["line"], odd=pk.get("odd"), nova=bool(pk.get("nova_por_escalacao")), **me))
    # redistribuição por desfalque com soma fechada (ops/desfalque.py): SÓ AUDITORIA. Substitui (não soma) a redistribuição da edição:
    # o ajuste é medido contra o motor e registrado em ajuste_desfalque; chance, seleção, banca e stakes não mudam.
    try:
        import desfalque as DF
        D["_desfalque"] = DF.ajustar(D, ctx, {k: v for k, v in games_abs.items() if v}, lads, "escalação confirmada")
    except Exception as ex:   # noqa: BLE001
        print("::warning::pós-escalação: redistribuição por desfalque", repr(ex))
    D["meta"]["kind"] = f"Pós-escalação · {hhmm(now)}"
    D["meta"]["gen"] = hhmm(now)
    D["meta"]["pos_escalacao"] = dict(versao=CFG["versao"], gerada_utc=now.isoformat(timespec="seconds"), escalacao=esc_name,
                                      nota="Projeções e chances recalculadas com a escalação confirmada. A seleção oficial, a banca, as stakes e a "
                                           "múltipla continuam as da última edição pré-escalação; esta edição tem registro e auditoria próprios.")
    D["_jogadores"] = jog
    return D, reg


def novas(ctx, g, D, R, lads, now):
    O = ctx.offers
    if O is None or O.empty or not R:
        return []
    import odds_compare as OC
    have = {(p["n"], p["m"], p["side"]) for p in g["picks"]}
    out = []
    for name, r in R.items():
        if r["fora"]:
            continue
        x = next((s for s in D["search"] if s["n"] == name), None)
        o = O[O.key == OC.name_key(name)]
        for m, (a, d) in r["proj"].items():
            om = o[o.metric == m]
            if om.empty or a is None:
                continue
            Lc = om.groupby("line").book.nunique().sort_values().index[-1]
            for side in ("Over", "Under"):
                if (name, m, side) in have:
                    continue
                c0, c1 = chance_lado(lads.get((name, m)), Lc, side, d - a)
                ob = om[(om.line == Lc) & (om.side == side)]
                if c1 is None or ob.empty:
                    continue
                best = ob.sort_values("odd").iloc[-1]
                if passa(c1, float(best.odd)) and not passa(c0, float(best.odd)):
                    out.append(dict(n=name, t=x.get("t"), o=x.get("o"), side=side, line=float(Lc), m=m, txt=f"{'Mais' if side == 'Over' else 'Menos'} de {LT.n1(Lc)} {LT.MLBL.get(m, m)}",
                                    odd=f"{best.odd:.2f}".replace(".", ","), prob=round(100 * c1), v3=round(d, 1), med=None, mn=round(r["min_depois"], 1),
                                    l10=[], h2h=[], why=[f"Escalação: {r['motivo']}. Projeção {LT.n1(a)} → {LT.n1(d)}; chance na linha {100 * c0:.0f}% → {100 * c1:.0f}%."],
                                    chips=["Nova por escalação"], rank=[], sim=None, ln=[], casa=str(best.book), origem="escalacao",
                                    nova_por_escalacao=True,
                                    mudou_escalacao=dict(minutos_antes=round(r["min_antes"], 1), minutos_depois=round(r["min_depois"], 1),
                                                         projecao_antes=round(a, 1), projecao_depois=round(d, 1), chance_antes=round(c0, 3),
                                                         chance_depois=round(c1, 3), odd_min_nova=round(1 / c1, 2), efeito="reforça",
                                                         motivo=r["motivo"], n_jogos=r.get("n_jogos"))))
    out.sort(key=lambda p: -p["prob"])
    return out[:CFG["novas"]["max_por_jogo"]]


def herdar(D, day_dir, target, cur_name):
    """Jogos iniciados: mantém o bloco da última edição pós-escalação anterior ao início (nunca recalcula depois)."""
    prev = {}
    st = _stamp(cur_name)
    for f in sorted(glob.glob(str(Path(day_dir) / f"BDH_{target}_POSESC_ENXUTO_*.html")), key=_stamp):
        if st and _stamp(f) >= st:
            continue
        try:
            P, _, _ = LT.read_D(Path(f).read_text(encoding="utf-8"))
        except Exception:   # noqa: BLE001
            continue
        for g in P.get("games", []):
            if not g.get("started") and "escalacao" in g:
                prev[g["id"]] = g
    for i, g in enumerate(D.get("games", [])):
        if g.get("started") and g["id"] in prev:
            D["games"][i] = dict(prev[g["id"]], started=True, ed=prev[g["id"]].get("ed", ""))


# ------------------------------------------------------------------ auditoria (decisão do Eduardo de 12/12: só informação e auditoria)
def auditar(day_dir, day, p, ledger):
    """Última edição pós-escalação antes do início de cada jogo × resultado real.
    1) erro de minutos e de projeção: projeção normal × recálculo completo × recálculo sem a regra do E1 (banco mantém o V3);
    2) calibração: acerto real das seleções novas e das reforçadas (e demais efeitos) contra a chance mostrada depois do recálculo."""
    fs = sorted(glob.glob(str(Path(day_dir) / f"BDH_{day}_POSESC_REGISTRO_*.json")), key=_stamp)
    if not fs:
        return None
    J, I = {}, {}
    for f in fs:   # cada registro só traz jogos ainda por começar: o último que trouxe o jogo é o último pré-jogo
        R = json.loads(Path(f).read_text(encoding="utf-8"))
        for x in R.get("jogadores", []):
            J[(x["jogo"], x["pid"])] = x
        for x in R.get("itens", []):
            I[(x["jogo"], x["jogador"], x["mk"], x["lado"], x["linha"])] = x
    q = p[(p.game_date == pd.Timestamp(day))]
    real = {int(r.player_id): r for r in q.itertuples()}
    rows = []
    for x in J.values():
        r = real.get(int(x["pid"])) if x.get("pid") is not None else None
        if r is None:
            continue
        rows.append(dict(target_date=day, tipo="minutos", jogo=x["jogo"], jogador=x["jogador"], mk="min", antes=x["min_antes"], completo=x["min_completo"],
                         sem_e1=x["min_sem_e1"], real=float(r.mins or 0)))
        for m, v in x["proj"].items():
            rows.append(dict(target_date=day, tipo="projecao", jogo=x["jogo"], jogador=x["jogador"], mk=m, antes=v["antes"], completo=v["completo"],
                             sem_e1=v["sem_e1"], real=float(sum(getattr(r, c) for c in LT.COMP[m]))))
    for x in I.values():
        r = real.get(int(x["pid"])) if x.get("pid") is not None else None
        v = None if r is None or not r.mins else float(sum(getattr(r, c) for c in LT.COMP[x["mk"]]))
        rows.append(dict(target_date=day, tipo="selecao", jogo=x["jogo"], jogador=x["jogador"], mk=x["mk"], lado=x["lado"], linha=x["linha"],
                         grupo="nova" if x.get("nova") else x.get("efeito"), antes=x.get("chance_antes"), completo=x.get("chance_depois"), real=v,
                         unica=x.get("chance_contagem_unica"), dupla=x.get("chance_contagem_dupla"),
                         bateu=LT._hit(v, x["lado"], x["linha"])))
    A = pd.DataFrame(rows)
    f = Path(ledger)
    old = pd.read_csv(f) if f.exists() else pd.DataFrame()
    if len(A) and A["real"].notna().any() and not (len(old) and "real" in old and old[old.target_date.astype(str) == day]["real"].notna().any()):   # só com resultados na base; sem eles, tenta na manhã seguinte
        f.parent.mkdir(parents=True, exist_ok=True)
        A.to_csv(f, mode="a", header=not f.exists(), index=False)
    return resumo(A)


def resumo(A):
    if A.empty:
        return {}
    mae = lambda d, c: round(float((d[c] - d.real).abs().mean()), 3) if c in d and d[c].notna().any() else None   # noqa: E731
    bias = lambda d, c: round(float((d[c] - d.real).mean()), 3) if c in d and d[c].notna().any() else None   # noqa: E731
    M = A[A.tipo == "minutos"]
    out = dict(minutos=dict(n=int(len(M)), **{f"erro_{c}": mae(M, c) for c in ("antes", "completo", "sem_e1")},
                            **{f"vies_{c}": bias(M, c) for c in ("antes", "completo", "sem_e1")}))
    P = A[A.tipo == "projecao"]
    out["projecao"] = {m: dict(n=int(len(d)), **{f"erro_{c}": mae(d, c) for c in ("antes", "completo", "sem_e1")}) for m, d in P.groupby("mk")}
    S = A[(A.tipo == "selecao") & A.bateu.notna()] if "bateu" in A else A.iloc[0:0]
    cal = {}
    for k, d in S.groupby("grupo"):
        y = d.bateu.astype(bool).astype(float)
        cal[str(k)] = dict(n=int(len(d)), acertos=int(y.sum()), taxa=round(float(y.mean()), 3), chance_mostrada=round(float(d.completo.mean()), 3),
                           chance_antes=round(float(d.antes.mean()), 3), brier_mostrada=round(float(((d.completo - y) ** 2).mean()), 4),
                           brier_antes=round(float(((d.antes - y) ** 2).mean()), 4))
    out["calibracao"] = cal
    if "unica" in S and S.unica.notna().any():   # contagem única × dupla (Eduardo 12/12), só itens que têm as duas
        d = S[S.unica.notna() & S.dupla.notna()]
        y = d.bateu.astype(bool).astype(float)
        out["contagem"] = dict(n=int(len(d)), acerto=round(float(y.mean()), 3) if len(d) else None,
                               chance_unica=round(float(d.unica.mean()), 3) if len(d) else None, chance_dupla=round(float(d.dupla.mean()), 3) if len(d) else None,
                               brier_unica=round(float(((d.unica - y) ** 2).mean()), 4) if len(d) else None,
                               brier_dupla=round(float(((d.dupla - y) ** 2).mean()), 4) if len(d) else None)
    out["nota"] = "Só informação e auditoria (Eduardo 12/12): seleção oficial, banca e stakes seguem a pré-escalação. Poucas rodadas = descritivo."
    return out


def main_auditar(argv):
    ap = argparse.ArgumentParser()
    for k in ("--day-dir", "--day", "--players", "--teams", "--ledger"):
        ap.add_argument(k, required=True)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    import potential as PT
    if LT.ja_auditada(a.ledger, a.day):
        print(f"PÓS-ESCALAÇÃO (auditoria): {a.day} já auditada")
        return None
    p, _ = PT.load(a.players, a.teams)
    R = auditar(a.day_dir, a.day, p, a.ledger)
    if R is None:
        print(f"PÓS-ESCALAÇÃO (auditoria): sem registros em {a.day}")
        return
    R["acumulado"] = resumo(pd.read_csv(a.ledger)) if Path(a.ledger).exists() else {}
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    print("PÓS-ESCALAÇÃO (auditoria):", json.dumps(R, ensure_ascii=False))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "auditar":
        return main_auditar(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--day-dir", required=True)
    ap.add_argument("--rec-dir", required=True)
    ap.add_argument("--records", required=True)
    ap.add_argument("--players", required=True)
    ap.add_argument("--teams", required=True)
    ap.add_argument("--morning-rec")
    ap.add_argument("--now")
    a = ap.parse_args(argv)
    import disponibilidade as DSP
    import e1_sombra as E1
    import potential as PT
    import report_game as rg
    now = datetime.fromisoformat(a.now) if a.now else datetime.now(timezone.utc)
    target = json.loads((Path(a.rec_dir) / "manifest.json").read_text())["target_date"]
    ef = latest(a.day_dir, f"BDH_{target}_*_ESCALACAO_*.json", now)
    if not ef:
        print("PÓS-ESCALAÇÃO: sem escalação gravada"); return None
    esc = DSP.times_escalacao(json.loads(Path(ef).read_text(encoding="utf-8")))
    page = latest(a.day_dir, f"BDH_{target}_*_ENXUTO_*.html", now)
    if not page:
        print("PÓS-ESCALAÇÃO: sem página do dia"); return None
    D, _, _ = LT.read_D(Path(page).read_text(encoding="utf-8"))
    from ui.lean import tip_utc   # jogo iniciado = pelo horário, no momento desta edição
    for g in D["games"]:
        t = tip_utc(target, g.get("tip", ""))
        g["started"] = bool(t and t <= now)
    p, _ = PT.load(a.players, a.teams)
    names, _ = rg.load_registry()
    for t in esc.values():
        for pid, nm in t["nomes"].items():
            names.setdefault(int(pid), nm)
    stf = Path(a.rec_dir) / "status_pre_jogo.csv"
    status = {int(r.player_id): str(r.status) for r in pd.read_csv(stf).itertuples() if pd.notna(r.player_id)} if stf.exists() else {}
    mf = Path(a.morning_rec) / "status_pre_jogo.csv" if a.morning_rec else None
    status0 = {int(r.player_id): str(r.status) for r in pd.read_csv(mf).itertuples() if pd.notna(r.player_id)} if mf and mf.exists() else status
    pend = [g for g in D["games"] if not g["started"] and all(esc.get(rg_id(rg, ab), {}).get("status") == "Confirmed" for ab in (g["away"], g["home"]))]
    if not pend:
        print("PÓS-ESCALAÇÃO: nenhum jogo por começar com escalação confirmada"); return None
    e1f = latest(a.day_dir, f"BDH_{target}_*_SOMBRAE1_*.csv", now)
    e1 = {}
    if e1f:
        for r in pd.read_csv(e1f).itertuples():
            e1[int(r.player_id)] = dict(e1_min=float(r.e1_min), st_rec=float(r.st_rec), st=float(r.st))
    S, _ = E1.starters_by_pid(E1.load_cache(a.records, target), p)
    S["game_date"] = pd.to_datetime(S.game_date).dt.normalize()
    sh = starter_minutes(p, S, target)
    offers = None
    try:
        offers = LT.load_offers(a.day_dir, target, now)
        if offers is not None:
            import odds_compare as OC
            offers = offers.assign(key=offers.name.map(OC.name_key))
    except Exception as ex:   # noqa: BLE001
        print("::warning::pós-escalação: coletas", repr(ex))
    ctx = LT.Ctx(p, target, names=names, status=status, offers=offers, abbr=rg.ABBR)
    D2, reg = build(D, ctx, esc, Path(ef).name, _dt(_stamp(ef)), e1, sh, status0, now)
    jog = D2.pop("_jogadores", [])
    dreg = D2.pop("_desfalque", None)
    st = now.strftime("%Y%m%dT%H%M%SZ")
    outp = Path(a.day_dir) / f"BDH_{target}_POSESC_ENXUTO_{st}.html"
    herdar(D2, a.day_dir, target, outp.name)
    D2["file"] = outp.name
    outp.write_text(LT.write_D(Path(page).read_text(encoding="utf-8"), D2), encoding="utf-8")
    (Path(a.day_dir) / f"BDH_{target}_POSESC_REGISTRO_{st}.json").write_text(
        json.dumps(dict(versao=CFG["versao"], gerada_utc=now.isoformat(timespec="seconds"), base=Path(page).name, escalacao=Path(ef).name,
                        sombrae1=e1f and Path(e1f).name, itens=reg, jogadores=jog), ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if dreg is not None:
        import desfalque as DF
        (Path(a.day_dir) / f"BDH_{target}_POSESC_DESFALQUE_{st}.json").write_text(
            json.dumps(dict(DF.meta(), camada="posesc", data_jogo=target, pagina=outp.name, gerada_utc=now.isoformat(timespec="seconds"), **dreg),
                       ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    from collections import Counter
    print(f"PÓS-ESCALAÇÃO: {outp.name} · {len(pend)} jogos confirmados · efeitos {dict(Counter(x.get('efeito') for x in reg))} · "
          f"{sum(1 for x in reg if x['nova'])} novas")
    return outp


def rg_id(rg, ab):
    return next((k for k, v in rg.ABBR.items() if v == ab), None)


if __name__ == "__main__":
    main()
