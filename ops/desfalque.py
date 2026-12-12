"""BDH — redistribuição por desfalque com soma fechada (pedido do Eduardo de 12/12). SÓ AUDITORIA.

Quando um titular ou jogador de rotação está confirmado fora (boletim da data ou escalação), reparte a parte dele (minutos,
tentativas de 2, de 3 e lances livres, assistências e rebotes) entre os companheiros:
  - pelos jogos desta temporada em que ele esteve fora (ganho de cada companheiro sem × com ele);
  - com poucos jogos sem ele, mistura a rotação por posição (proxy pelo perfil: assistências, rebotes e arremessos de 3 por minuto),
    com peso n_sem / (n_sem + k).
A soma fecha: o que os companheiros ganham é exatamente o que o jogador fora deixa (só a fração dos últimos 10 jogos em que ele
jogou, porque nos outros a média dos companheiros já não o tinha), o time fecha 240 minutos e os arremessos do time ficam constantes.

O V7.1 congelado JÁ redistribui quem está fora no boletim, em proporção aos minutos e ao volume recentes. Por isso o ajuste é a
DIFERENÇA entre esta divisão e a proporcional (para ausências que o motor ainda não conhecia, a divisão inteira). Somado no time,
o ajuste é zero: ninguém ganha volume que não saia de alguém.

Assistências potenciais não têm fonte grátis: usa as assistências reais (rotulado). Eficiência de cada companheiro constante.
Nada aqui muda projeção, chance, seleção oficial, prévia, banca, stakes ou múltipla: só os campos ajuste_desfalque e o registro.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE / "desfalque.json").read_text(encoding="utf-8"))
VOL = ("min", "fg2a", "fg3a", "fta", "ast", "reb")


def meta():
    return dict(versao=CFG["versao"], nota=CFG["nota"])


def _games(ctx, tid):
    q = ctx.pc[ctx.pc.team_id == tid].copy()
    q["fg2a"] = q.fga - q.fg3a
    q["min"] = q.mins
    return q


def posicao(r):
    """Proxy de posição pelo perfil por 36 min (sem tracking nem posição oficial): G armador, C pivô, F ala."""
    m = max(float(r["min"]), 1.0)
    a36, r36 = 36 * r["ast"] / m, 36 * r["reb"] / m
    share3 = r["fg3a"] / max(r["fg2a"] + r["fg3a"], 0.5)
    P = CFG["posicao"]
    if a36 >= P["ast36_armador"]:
        return "G"
    if r36 >= P["reb36_pivo"] and share3 < P["share3_pivo_max"]:
        return "C"
    return "F"


def team_plan(ctx, tid, absent, avail):
    """absent: {pid: True se o motor ainda NÃO conhecia a ausência}; avail: pids projetados e disponíveis do time.
    Devolve {pid: {vol: delta líquido}}, detalhes por ausente e o fator de fechamento."""
    C = CFG
    q = _games(ctx, tid)
    if q.empty or not avail:
        return {}, [], {}
    team_g = sorted(set(q.game_id))
    per = q.groupby("player_id")[list(VOL)].mean()
    rec_g = q.sort_values("game_date").game_id.drop_duplicates().tail(C["janela_recente"])
    pos = {int(p): posicao(per.loc[p]) for p in per.index}
    net = {p: {v: 0.0 for v in VOL} for p in avail}
    det = []
    for aid, novo in absent.items():
        if aid not in per.index or per.loc[aid, "min"] < C["min_mpg_ausente"]:
            continue
        a_g = set(q[q.player_id == aid].game_id)
        pres = float(rec_g.isin(a_g).mean()) if len(rec_g) else 0.0   # fração recente em que ele jogou (no resto, a média dos outros já o excluía)
        livre = {v: float(per.loc[aid, v]) * pres for v in VOL}
        sem_g = [g for g in team_g if g not in a_g]
        n_sem = len(sem_g)
        lam = n_sem / (n_sem + C["encolhimento_k"]) if n_sem >= C["min_jogos_sem"] else 0.0
        rec = [p for p in avail if p != aid]
        if not rec or pres == 0:
            continue
        # divisão nova: histórico (ganho sem × com) misturado à rotação por posição
        new_w = {}
        for v in VOL:
            hist = {}
            for p in rec:
                z = q[q.player_id == p]
                zw, zo = z[z.game_id.isin(a_g)], z[z.game_id.isin(sem_g)]
                hist[p] = max(float(zo[v].mean() - zw[v].mean()), 0.0) if len(zo) >= C["min_jogos_sem"] and len(zw) >= 3 else 0.0
            hs = sum(hist.values())
            same = [p for p in rec if pos.get(p) == pos.get(aid)] or rec
            base = {p: (float(per.loc[p, v]) if p in per.index and p in same else 0.0) for p in rec}
            bs = sum(base.values())
            w = {}
            for p in rec:
                wh = hist[p] / hs if hs > 0 else 0.0
                wp = base[p] / bs if bs > 0 else 1.0 / len(rec)
                w[p] = (lam if hs > 0 else 0.0) * wh + (1 - (lam if hs > 0 else 0.0)) * wp
            s = sum(w.values())
            new_w[v] = {p: x / s for p, x in w.items()} if s > 0 else {p: 1.0 / len(rec) for p in rec}
        # divisão que o motor já faz (proporcional ao volume recente), só para quem o motor conhecia
        prop_w = {}
        for v in VOL:
            u = {p: (float(per.loc[p, v]) if p in per.index else 0.0) for p in rec}
            us = sum(u.values())
            prop_w[v] = {p: (x / us if us > 0 else 1.0 / len(rec)) for p, x in u.items()}
        for p in rec:
            for v in VOL:
                d = livre[v] * (new_w[v][p] - (0.0 if novo else prop_w[v][p]))
                net[p][v] += d
        det.append(dict(saiu=ctx.names.get(aid, str(aid)), pid=int(aid), jogos_sem=n_sem, peso_historico=round(lam, 2), presenca_recente=round(pres, 2),
                        motor_ja_sabia=not novo, posicao=pos.get(aid), livre=dict(livre),
                        base=f"{n_sem} jogos sem ele" if lam > 0 else f"rotação por posição ({n_sem} jogos sem ele)"))
    # fechamento: o que os companheiros ganham = o que os ausentes NOVOS deixam (os já conhecidos pelo motor somam zero).
    # Com o ausente fora, o time fica com os mesmos 240 minutos e os mesmos arremessos.
    alvo = {v: sum(x["livre"][v] for x in det if not x["motor_ja_sabia"]) for v in VOL}
    chk = {v: round(sum(net[p][v] for p in net) - alvo[v], 6) for v in VOL}
    return net, det, chk


def efficiency(ctx, pid):
    z = ctx.pc[ctx.pc.player_id == pid]
    tsa = float((z.fga + 0.44 * z.fta).sum())
    f3a = float(z.fg3a.sum())
    return dict(pps=float(z.pts.sum()) / tsa if tsa > 0 else 0.0, p3=float(z.fg3m.sum()) / f3a if f3a > 0 else 0.0)


def metric_delta(ctx, pid, d):
    e = efficiency(ctx, pid)
    return dict(pts=(d["fg2a"] + d["fg3a"] + 0.44 * d["fta"]) * e["pps"], fg3m=d["fg3a"] * e["p3"], reb=d["reb"], ast=d["ast"])


def ajustar(D, ctx, games_abs, lads, marca):
    """games_abs: {game_id: {team_id: {pid: novo(bool)}}}. Acrescenta ajuste_desfalque às escolhas afetadas (sem mudar nada do motor).
    Devolve o registro (um item por escolha afetada e por jogador que recebeu)."""
    import leitura as LT
    reg = dict(escolhas=[], jogadores=[], times=[])
    for g in D.get("games", []):
        if g.get("started") or g["id"] not in games_abs:
            continue
        gname = f"{g['away']} @ {g['home']}"
        for tid, absent in games_abs[g["id"]].items():
            ab = ctx.abbr.get(tid)
            S = [s for s in D.get("search", []) if s.get("g") == gname and s.get("t") == ab]
            avail = {}
            for s in S:
                pid = ctx.pid(s["n"], ab)
                if pid and pid not in absent and ctx.status.get(pid) != "out":
                    avail[pid] = s
            net, det, chk = team_plan(ctx, tid, absent, list(avail))
            if not det:
                continue
            nomes = ", ".join(x["saiu"] for x in det)
            reg["times"].append(dict(jogo=g["id"], time=ab, ausentes=det, soma_ajuste=chk))
            for pid, d in net.items():
                md = metric_delta(ctx, pid, d)
                if abs(d["min"]) >= 0.1 or any(abs(x) >= 0.05 for x in md.values()):
                    reg["jogadores"].append(dict(jogo=g["id"], time=ab, recebeu=avail[pid]["n"], pid=int(pid), saiu=nomes,
                                                 delta_min=round(d["min"], 2), delta={k: round(v, 2) for k, v in md.items()},
                                                 delta_volume={v: round(d[v], 2) for v in VOL if v != "min"}))
            base_txt = "; ".join((f"{x['saiu']}: " if len(det) > 1 else "") + x["base"] for x in det)
            ref = ("ajuste sobre a redistribuição proporcional que o motor já faz" if all(x["motor_ja_sabia"] for x in det) else
                   "ausência nova para o motor: redistribuição inteira" if not any(x["motor_ja_sabia"] for x in det) else
                   "misto: ausências novas inteiras e conhecidas sobre a divisão do motor")
            for pk in g.get("picks", []):
                if pk.get("t") != ab:
                    continue
                pid = ctx.pid(pk["n"], ab)
                if pid not in net or pk["m"] not in ("pts", "reb", "ast", "fg3m"):
                    continue
                dm = metric_delta(ctx, pid, net[pid])[pk["m"]]
                if abs(dm) < CFG["delta_min_registrar"]:
                    continue
                c0 = (pk.get("prob") or 0) / 100
                _, c1 = _chance(LT, lads.get((pk["n"], pk["m"])), float(pk["line"]), pk["side"], dm, c0)
                v0 = pk.get("med") if pk.get("med") is not None else pk.get("v3")   # média do motor (mediana da distribuição usada na chance)
                pk["ajuste_desfalque"] = dict(saiu=nomes, media_antes=round(v0, 2) if v0 is not None else None,
                                              media_depois=round(v0 + dm, 2) if v0 is not None else None,
                                              chance_antes=round(c0, 3), chance_depois=round(c1, 3) if c1 is not None else None,
                                              minutos_delta=round(net[pid]["min"], 1), base=base_txt, referencia=ref, marca=marca,
                                              nota="Só auditoria: não muda a chance nem a seleção. Assistências reais (sem assistências potenciais).")
                reg["escolhas"].append(dict(jogo=g["id"], jogador=pk["n"], pid=int(pid), mk=pk["m"], lado=pk["side"], linha=pk["line"],
                                            origem=pk.get("origem", "motor"), **pk["ajuste_desfalque"]))
    return reg


def _chance(LT, lad, line, side, delta, c0):
    o0, o1 = LT.interp_over(lad, line), LT.interp_over(lad, line - delta)
    if o0 is None:
        return c0, None
    b = c0 + (o1 - o0) * (1 if side == "Over" else -1)
    return c0, float(min(max(b, 0.0), 1.0))


# ------------------------------------------------------------------ auditoria: com ajuste × sem ajuste
def auditar(regs, p, day, ledger=None):
    """regs: lista de registros (*_DESFALQUE_*.json) do dia; vale o último de cada escolha/jogador (último antes do início)."""
    import leitura as LT
    E, J = {}, {}
    for R in regs:
        for x in R.get("escolhas", []):
            E[(x["jogo"], x["jogador"], x["mk"], x["lado"], x["linha"], R.get("camada", ""))] = dict(x, camada=R.get("camada", ""))
        for x in R.get("jogadores", []):
            J[(x["jogo"], x["pid"], R.get("camada", ""))] = dict(x, camada=R.get("camada", ""))
    q = p[(p.game_date == pd.Timestamp(day)) & (p.mins > 0)]
    real = {int(r.player_id): r for r in q.itertuples()}
    rows = []
    for x in E.values():
        r = real.get(int(x["pid"]))
        v = None if r is None else float(sum(getattr(r, c) for c in LT.COMP[x["mk"]]))
        rows.append(dict(target_date=day, tipo="escolha", camada=x["camada"], jogo=x["jogo"], jogador=x["jogador"], mk=x["mk"], lado=x["lado"],
                         linha=x["linha"], saiu=x["saiu"], media_antes=x["media_antes"], media_depois=x["media_depois"], chance_sem=x["chance_antes"],
                         chance_com=x["chance_depois"], real=v, bateu=LT._hit(v, x["lado"], float(x["linha"]))))
    A = pd.DataFrame(rows)
    if ledger and len(A):
        f = Path(ledger)
        old = pd.read_csv(f) if f.exists() else pd.DataFrame()
        if A["real"].notna().any() and not (len(old) and "real" in old and old[old.target_date.astype(str) == day]["real"].notna().any()):   # só com resultados na base
            f.parent.mkdir(parents=True, exist_ok=True)
            A.to_csv(f, mode="a", header=not f.exists(), index=False)
    return resumo(A)


def resumo(A):
    if A is None or not len(A):
        return dict(escolhas=0)
    d = A[A.bateu.notna() & A.chance_com.notna()]
    y = d.bateu.astype(bool).astype(float)
    e = d[d.media_antes.notna()]
    return dict(escolhas=int(len(A)), resolvidas=int(len(d)), acerto=round(float(y.mean()), 3) if len(d) else None,
                chance_sem=round(float(d.chance_sem.mean()), 3) if len(d) else None, chance_com=round(float(d.chance_com.mean()), 3) if len(d) else None,
                brier_sem=round(float(((d.chance_sem - y) ** 2).mean()), 4) if len(d) else None,
                brier_com=round(float(((d.chance_com - y) ** 2).mean()), 4) if len(d) else None,
                erro_media_sem=round(float((e.media_antes - e.real).abs().mean()), 3) if len(e) else None,
                erro_media_com=round(float((e.media_depois - e.real).abs().mean()), 3) if len(e) else None,
                nota="Só auditoria (Eduardo 12/12): ~2 semanas antes de qualquer uso na seleção ou na prévia. Poucas rodadas = descritivo.")


def registros(day_dir, day):
    """Registros *_DESFALQUE_*.json com jogos na data (prévia de D+1 gravada em reports/<data do jogo> e pós-escalação), em ordem de geração."""
    import re
    fs = sorted(Path(day_dir).glob(f"BDH_{day}_*_DESFALQUE_*.json"), key=lambda f: re.search(r"(\d{8}T\d{6}Z)", f.name).group(1))
    return [json.loads(f.read_text(encoding="utf-8")) for f in fs]


def main(argv=None):
    import argparse
    import sys
    sys.path.insert(0, str(HERE))
    ap = argparse.ArgumentParser(description="Auditoria da redistribuição por desfalque: com ajuste × sem ajuste (só auditoria).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("auditar")
    a.add_argument("--day-dir", required=True); a.add_argument("--day", required=True)
    a.add_argument("--players", required=True); a.add_argument("--teams", required=True)
    a.add_argument("--ledger"); a.add_argument("--out")
    z = ap.parse_args(argv)
    import potential as PT
    import leitura as LT
    if LT.ja_auditada(z.ledger, z.day):
        print(f"DESFALQUE (auditoria): {z.day} já auditada")
        return None
    regs = registros(z.day_dir, z.day)
    if not regs:
        print(f"DESFALQUE (auditoria): sem registros de {z.day}")
        return None
    p, _ = PT.load(z.players, z.teams)
    R = dict(auditar(regs, p, z.day, z.ledger), por_camada={})
    if z.ledger and Path(z.ledger).exists():
        L = pd.read_csv(z.ledger)
        R["acumulado"] = resumo(L)
        R["por_camada"] = {c: resumo(b) for c, b in L.groupby("camada")}
    if z.out:
        Path(z.out).parent.mkdir(parents=True, exist_ok=True)
        Path(z.out).write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("DESFALQUE (auditoria):", json.dumps(R, ensure_ascii=False, default=str))
    return R


if __name__ == "__main__":
    main()
