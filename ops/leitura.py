"""BDH · Leitura esportiva por aposta, redistribuição com titular fora e ligação entre pernas do mesmo jogo.

Pedido do Eduardo de 11/12/2026 para o site FDH (módulo NBA). Roda sobre o ENXUTO da edição (objeto D, que o site lê) e:

1. acrescenta a cada aposta o campo `leitura` = {forca, tese, fatores, contra}: a leitura esportiva, SEPARADA do valor
   (odd × odd mínima). Regras determinísticas e congeladas em ops/leitura.json; cada ponto vem de um número já existente
   (sustentação do motor, L10, H2H, defesa em camadas, folga da projeção, defesas parecidas, boletim, handicap, ritmo,
   zonas da ESPN). Nada é inventado: sem dado, o fator não entra;
2. quando um companheiro relevante (≥ 20 min/j na temporada) está FORA no boletim, mede quanto minutos, arremessos e a métrica
   mudam para o jogador nos jogos da temporada sem esse companheiro (média sem × com, encolhida pela amostra e aplicada só
   na parte da janela recente em que o companheiro jogou, para não contar duas vezes o que a forma recente já absorveu).
   O delta vai para o "por que" e para `redistribuicao` (projeção e chance na linha recalculadas). A chance OFICIAL, a
   seleção e a banca NÃO mudam (motor congelado): o recálculo é rastreável e fica registrado para auditoria;
3. para cada par de apostas do mesmo jogo, calcula a chance conjunta pela frequência conjunta histórica (jogos em que os dois
   jogaram juntos), em vez de multiplicar as chances como se fossem independentes. Só simulação (decisão do Eduardo de 06/12);
4. acrescenta, por jogo, até 3 candidatas por leitura esportiva (fora da seleção do motor), com a odd real de uma casa na
   linha principal e a odd mínima do motor ao lado;
5. zonas de arremesso e rótulos de jogada da ESPN (INTEL-1.2) entram como PROXY descritivo. Não há tracking.

Também grava BDH_<d>_<MODO>_LEITURA_<carimbo>.json (registro pré-jogo, só acréscimo) para a auditoria.
Jogos já iniciados mantêm a leitura da última edição anterior ao início (nunca recalculada depois).

Uso: python ops/leitura.py --page <ENXUTO.html> --rec-dir <registro> --day-dir records/reports/<d>
                           --players <players.parquet> --teams <teams.parquet> [--pbp-dir records/intel/pbp]
     python ops/leitura.py auditar --day-dir records/reports/<d> --day <d> --players ... --teams ... --ledger records/ops/leitura_auditoria.csv
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import sys
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE / "leitura.json").read_text(encoding="utf-8"))
COMP = dict(pts=["pts"], reb=["reb"], ast=["ast"], fg3m=["fg3m"], pra=["pts", "reb", "ast"], pr=["pts", "reb"], pa=["pts", "ast"],
            ra=["reb", "ast"])
MLBL = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="bolas de 3", pra="PRA", pr="pontos + rebotes",
            pa="pontos + assistências", ra="rebotes + assistências")
DOUBT = ("questionable", "doubtful")


def n1(x, d=1):
    return "—" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:.{d}f}".replace(".", ",")


def sg(x, d=1):
    return ("+" if x >= 0 else "−") + n1(abs(x), d)


# ------------------------------------------------------------------ página
def read_D(html: str):
    i = html.index("const D = ") + len("const D = ")
    D, end = json.JSONDecoder().raw_decode(html[i:])
    return D, i, i + end


def write_D(html: str, D: dict) -> str:
    _, a, b = read_D(html)
    js = json.dumps(D, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return html[:a] + js + html[b:]


# ------------------------------------------------------------------ contexto
class Ctx:
    """Base até a véspera, nomes (registro nba_api, ID exato), boletim da edição e zonas (opcional)."""

    def __init__(self, p, target, names=None, status=None, zones=None, offers=None, abbr=None):
        p = p[p.game_date < pd.Timestamp(target)].copy()
        self.target = target
        self.p = p
        seasons = sorted(p.season_label.dropna().unique())
        self.cur = seasons[-1] if seasons else None
        self.seasons = seasons[-CFG["ligacao"]["temporadas"]:]
        self.pc = p[(p.season_label == self.cur) & (p.mins > 0)]
        self.names = dict(names or {})
        self.inv = {}
        for pid, nm in self.names.items():
            self.inv.setdefault(nm, []).append(int(pid))
        self.status = dict(status or {})
        self.zones = zones
        self.offers = offers
        self.abbr = dict(abbr or {})
        self.ab2id = {v: k for k, v in self.abbr.items()}
        self.mpg = self.pc.groupby(["team_id", "player_id"]).mins.mean()

    def pid(self, name, team_ab=None):
        ids = self.inv.get(name, [])
        if len(ids) == 1:
            return ids[0]
        tid = self.ab2id.get(team_ab)
        if tid is not None and ids:
            here = [i for i in ids if (tid, i) in self.mpg.index]
            if len(here) == 1:
                return here[0]
        return None

    def team_out(self, tid, pid=None):
        """Companheiros relevantes FORA hoje e em dúvida (≥ absent_min_mpg na temporada)."""
        R = CFG["redistribuicao"]
        out, doubt = [], []
        if tid not in self.mpg.index.get_level_values(0):
            return out, doubt
        for aid, v in self.mpg.loc[tid].items():
            aid = int(aid)
            if aid == pid or v < R["absent_min_mpg"]:
                continue
            st = self.status.get(aid)
            if st == "out":
                out.append((aid, float(v)))
            elif st in DOUBT:
                doubt.append((aid, float(v), st))
        return out, doubt


def series(ctx, pid, metric):
    """Valor da métrica por jogo (jogos com minutos), temporadas da janela de ligação."""
    q = ctx.p[(ctx.p.player_id == pid) & (ctx.p.mins > 0) & ctx.p.season_label.isin(ctx.seasons)]
    if q.empty:
        return pd.Series(dtype=float)
    v = q[COMP.get(metric, [metric])].sum(axis=1)
    v.index = q.game_id.values
    return v[~v.index.duplicated()]


# ------------------------------------------------------------------ 2. redistribuição
def com_sem(ctx, tid, pid, aid, metric):
    """Média sem × com o companheiro na temporada atual, com encolhimento e fração da janela recente em que ele jogou."""
    R = CFG["redistribuicao"]
    q = ctx.pc[ctx.pc.team_id == tid]
    team_g = set(ctx.p[(ctx.p.team_id == tid) & (ctx.p.season_label == ctx.cur)].game_id)
    with_g = set(q[q.player_id == aid].game_id)
    without_g = team_g - with_g
    z = q[q.player_id == pid].copy()
    z["_m"] = z[COMP.get(metric, [metric])].sum(axis=1)
    zw, zo = z[z.game_id.isin(with_g)], z[z.game_id.isin(without_g)]
    if len(zo) < R["min_jogos_sem"] or len(zw) < R["min_jogos_com"]:
        return dict(aid=aid, n_sem=int(len(zo)), n_com=int(len(zw)), mensuravel=False)
    shrink = len(zo) / (len(zo) + R["encolhimento_k"])
    rec = z.sort_values("game_date").tail(R["janela_recente"])
    frac = float(rec.game_id.isin(with_g).mean()) if len(rec) else 0.0
    d = {c: float(zo[c].mean() - zw[c].mean()) for c in ("mins", "fga", "fg3a", "fta", "_m")}
    return dict(aid=aid, n_sem=int(len(zo)), n_com=int(len(zw)), mensuravel=True, encolhimento=round(shrink, 3), fracao_recente=round(frac, 2),
                bruto={k.lstrip("_"): round(v, 2) for k, v in d.items()},
                ajustado={k.lstrip("_"): round(v * shrink * frac, 2) for k, v in d.items()})


def interp_over(lad, x):
    """P(valor > x) pela escada do motor (lista [linha, P(over)])."""
    if not lad:
        return None
    L = np.array([a for a, _ in lad], float)
    P = np.array([b for _, b in lad], float)
    o = np.argsort(L)
    L, P = L[o], P[o]
    return float(np.interp(x, L, P, left=P[0], right=P[-1]))


def redistribuicao(ctx, pk, tid, pid, lad):
    out, doubt = ctx.team_out(tid, pid)
    if not out:
        return None
    m, side, L = pk["m"], pk["side"], float(pk["line"])
    rows = [com_sem(ctx, tid, pid, aid, m) for aid, _ in out]
    ok = [r for r in rows if r["mensuravel"]]
    nomes = [ctx.names.get(a, str(a)) for a, _ in out]
    res = dict(fora=[dict(jogador=ctx.names.get(r["aid"], str(r["aid"])), jogos_sem=r["n_sem"], jogos_com=r["n_com"], mensuravel=r["mensuravel"],
                          **({"bruto": r["bruto"], "ajustado": r["ajustado"], "encolhimento": r["encolhimento"], "fracao_recente": r["fracao_recente"]}
                             if r["mensuravel"] else {})) for r in rows],
               metodo="média sem × com o companheiro na temporada, encolhida por n_sem/(n_sem+5) e aplicada só na fração da janela recente "
                      "(últimos 10 jogos dele) em que o companheiro jogou; com mais de um fora, soma dos efeitos individuais (pode superestimar). "
                      "Descritivo, não causal.")
    if not ok:
        res.update(mensuravel=False, texto=f"Redistribuição: {', '.join(nomes)} fora, mas a temporada tem poucos jogos sem ele(s) com este jogador "
                                           "em quadra; efeito não mensurável. Projeção sem ajuste.")
        return res
    dm = sum(r["ajustado"]["mins"] for r in ok)
    dfga = sum(r["ajustado"]["fga"] for r in ok)
    dmet = sum(r["ajustado"]["m"] for r in ok)
    v3, mn = pk.get("v3"), pk.get("mn")
    c0 = (pk.get("prob") or 0) / 100
    c1 = None
    if lad:
        base, shifted = interp_over(lad, L), interp_over(lad, L - dmet)
        c1 = c0 + (shifted - base) * (1 if side == "Over" else -1)
        c1 = float(min(max(c1, 0.0), 1.0))
    corte = CFG["redistribuicao"]["chance_corte"]
    odd = num(pk.get("odd"))
    muda = bool(c1 is not None and (c1 < corte or (odd and c1 * odd < 1)) and c0 >= corte)
    res.update(mensuravel=True, delta_min=round(dm, 1), delta_fga=round(dfga, 1), delta_metrica=round(dmet, 2),
               projecao_original=v3, projecao_redistribuida=round(v3 + dmet, 1) if v3 is not None else None,
               minutos_original=mn, minutos_redistribuidos=round(mn + dm, 1) if mn is not None else None,
               chance_original=round(c0, 3), chance_redistribuida=round(c1, 3) if c1 is not None else None,
               mudaria_selecao=muda and not CFG.get("contagem_unica"), selecao_oficial="inalterada (motor congelado)",
               contagem=("única: o motor já redistribui quem está fora no boletim; esta chance é só informação, não entra na força"
                         if CFG.get("contagem_unica") else "dupla"),
               chance_metodo="escada de chances do motor deslocada pelo delta da métrica (interpolação linear entre linhas; aproximação)")
    sem = "; ".join(str(r["n_sem"]) + " jogos sem" for r in ok)
    txt = (f"Redistribuição com {', '.join(nomes)} fora: {sg(dm)} min e {sg(dfga)} arremessos por jogo para ele "
           f"({sem} na temporada, ajuste encolhido); projeção de {MLBL.get(m, m)} "
           f"{n1(v3)} → {n1(v3 + dmet if v3 is not None else None)} ({sg(dmet)})")
    if c1 is not None:
        txt += f"; chance na linha {100 * c0:.0f}% → {100 * c1:.0f}%"
    txt += ". Seleção oficial inalterada (motor congelado)" + (": com o ajuste ela perderia o corte ou o valor." if muda else ".")
    res["texto"] = txt
    return res


def num(x):
    if x in (None, ""):
        return None
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return None


# ------------------------------------------------------------------ 1. leitura
_RANK = re.compile(r"(\d+)º que (menos|mais) cede")
_HCP = re.compile(r"Handicap:\s*([A-Z]{2,4})\s*([+\-−]\d+(?:,\d+)?)")


def roteiro(g):
    """Handicap (odds do jogo, só informação) e ritmo esperado (potencial do confronto) já mostrados na página."""
    h = g.get("head", {})
    out = dict(handicap=None, fav=None, ritmo=None, texto=[])
    m = _HCP.search(h.get("godds", "") or "")
    if m:
        v = float(m.group(2).replace("−", "-").replace(",", "."))
        fav = m.group(1) if v < 0 else next((t for t in (g.get("away"), g.get("home")) if t != m.group(1)), None)
        out.update(handicap=abs(v), fav=fav)
        el = abs(v) >= CFG["roteiro"]["handicap_elastico"]
        out["texto"].append(f"{fav} favorito por {n1(abs(v))} pontos no handicap" + (" (risco de placar elástico)" if el else ""))
    for c in h.get("ctx", []) or []:
        if c.startswith("Ritmo esperado"):
            out["ritmo"] = "abaixo" if "abaixo da média" in c else ("acima" if "acima da média" in c else "na média")
            mm = re.search(r"Ritmo esperado de ([\d,]+) posses", c)
            out["texto"].append(f"ritmo esperado {out['ritmo']} da média da liga" + (f" ({mm.group(1)} posses)" if mm else ""))
    return out


def _zonas(ctx, pid, tid, oid, m):
    if ctx.zones is None or not getattr(ctx.zones, "ok", False) or m not in ("pts", "fg3m"):
        return None
    try:
        import zonas as ZZ
        prof = ctx.zones.player(pid)
        cp = ZZ.compat(prof, ctx.zones.defense(oid))
        return cp
    except Exception as ex:   # noqa: BLE001
        print("::warning::leitura: zonas", pid, repr(ex))
        return None


def leitura(ctx, pk, g, pid, tid, oid, red, rt, lad=None):
    P = CFG["pontos"]
    side, L, m = pk["side"], float(pk["line"]), pk["m"]
    over = side == "Over"
    pts, fat, con, alerta = 0.0, [], [], False
    sust = next((c.split(":", 1)[1].strip() for c in pk.get("chips", []) if c.startswith("Sustentação:")), None)
    if sust:
        pts += P["sustentacao"].get(sust, 0.0)
        (fat if sust in ("forte", "moderada") else con).append(f"Sustentação {sust} na classificação do motor.")
    l10 = pk.get("l10") or []
    if len(l10) >= 8:
        k = sum(1 for x in l10 if x[2])
        if k >= P["l10_bom"]:
            pts += 1
            fat.append(f"Bateu a linha em {k} das últimas {len(l10)}.")
        elif k <= P["l10_ruim"]:
            con.append(f"Bateu a linha só em {k} das últimas {len(l10)}.")
    h2h = pk.get("h2h") or []
    if len(h2h) >= P["h2h_min_n"]:
        k = sum(1 for x in h2h if x[2])
        if k / len(h2h) >= 2 / 3:
            pts += 0.5
            fat.append(f"Contra {pk.get('o')}: bateu em {k} de {len(h2h)} confrontos recentes.")
        elif k / len(h2h) <= 1 / 3:
            con.append(f"Contra {pk.get('o')}: bateu em só {k} de {len(h2h)} confrontos recentes.")
    for lab, txt in (pk.get("rank") or [])[:2]:
        mm = _RANK.search(str(txt))
        if not mm or int(mm.group(1)) > P["defesa_top"]:
            continue
        good = (mm.group(2) == "mais") == over
        (fat if good else con).append(f"{lab}: {pk.get('o')} é o {txt} em {MLBL.get(m, m)}.")
        pts += 1 if good else 0
        break
    v3 = pk.get("v3")
    if v3 is not None and L:
        folga = (v3 - L) / L if over else (L - v3) / L
        if folga >= P["folga_boa"]:
            pts += 1
            fat.append(f"Projeção {n1(v3)} com folga de {100 * folga:.0f}% para a linha.")
        elif folga < P["folga_curta"]:
            con.append(f"Projeção {n1(v3)} colada na linha {n1(L)} (folga {100 * folga:.0f}%).")
    sim = pk.get("sim") or {}
    if (sim.get("n") or 0) >= P["similares_min_n"] and sim.get("hits") is not None:
        f = sim["hits"] / sim["n"]
        if f >= P["similares_bom"]:
            pts += 0.5
            fat.append(f"Contra defesas parecidas: {sim['hits']} de {sim['n']} na direção da aposta.")
    mn = pk.get("mn")
    if over and mn is not None and mn < CFG["roteiro"]["minutos_baixos"]:
        con.append(f"Minutos de reserva ({n1(mn, 0)} projetados): volume instável.")
    # boletim: o próprio jogador e colegas em dúvida
    st = ctx.status.get(pid) if pid else None
    if st in DOUBT:
        alerta = True
        con.append(f"Ele está como {'questionável' if st == 'questionable' else 'duvidoso'} no boletim.")
    elif st == "probable":
        con.append("Ele aparece como provável no boletim.")
    if tid is not None:
        _, doubt = ctx.team_out(tid, pid)
        if doubt:
            con.append("Colega em dúvida muda a distribuição de minutos: " + ", ".join(f"{ctx.names.get(a, a)} ({n1(v, 0)} min/j)" for a, v, _ in doubt) + ".")
    # redistribuição
    if red and red.get("mensuravel") and not CFG.get("contagem_unica"):
        d = red["delta_metrica"]
        if abs(d) >= 0.05 * max(L, 1):
            good = (d > 0) == over
            (fat if good else con).append(f"Redistribuição: {sg(d)} {MLBL.get(m, m)} com " + ", ".join(x["jogador"] for x in red["fora"]) + " fora.")
            pts += 1 if good else 0
        if red.get("mudaria_selecao"):
            alerta = True
            con.append("Com a redistribuição a chance cairia abaixo do corte ou do valor.")
    # roteiro
    ab = pk.get("t")
    if rt.get("handicap") is not None and rt["handicap"] >= CFG["roteiro"]["handicap_elastico"] and mn is not None and mn >= 28:
        if over:
            con.append(f"Handicap de {n1(rt['handicap'])}: placar elástico pode encurtar os minutos de titular.")
        else:
            pts += 0.5
            fat.append(f"Handicap de {n1(rt['handicap'])}: placar elástico tende a encurtar os minutos de titular.")
    if rt.get("ritmo") in ("abaixo", "acima") and m in ("pts", "reb", "ast", "pra", "pr", "pa", "ra"):
        good = (rt["ritmo"] == "acima") == over
        (fat if good else con).append(f"Ritmo esperado {rt['ritmo']} da média: {'mais' if rt['ritmo'] == 'acima' else 'menos'} posses no jogo.")
        pts += 0.5 if good else 0
    # zonas (proxy ESPN)
    zc = _zonas(ctx, pid, tid, oid, m) if pid and oid else None
    if zc:
        Z = P["zonas_min_peso"]
        if (zc.get("peso_cede") or 0) >= Z:
            (fat if over else con).append(f"Zonas (proxy ESPN): {100 * zc['peso_cede']:.0f}% dos arremessos dele em zonas onde {pk.get('o')} cede.")
            pts += P["zonas_peso"] if over else 0
        elif (zc.get("peso_restringe") or 0) >= Z:
            (con if over else fat).append(f"Zonas (proxy ESPN): {100 * zc['peso_restringe']:.0f}% dos arremessos dele em zonas onde {pk.get('o')} restringe.")
            pts += 0 if over else P["zonas_peso"]
    F = CFG["forca"]
    forca = "forte" if pts >= F["forte"] else ("moderada" if pts >= F["moderada"] else "fraca")
    if alerta and forca == "forte":
        forca = F["teto_com_alerta"]
    # tese: papel + mecanismo + roteiro (frases montadas com números da página; sem interpretação livre)
    papel = ("Titular" if (mn or 0) >= 30 else "Rotação principal" if (mn or 0) >= 24 else "Reserva") + (f" com {n1(mn, 0)} min projetados" if mn else "")
    why = [w for w in (pk.get("why") or []) if not w.startswith("Redistribuição")]
    tese = [f"{papel}; {why[0][0].lower() + why[0][1:]}" if why else papel + "."]
    if rt.get("texto"):
        tese.append("Roteiro provável: " + "; ".join(rt["texto"]) + ".")
    if red and red.get("mensuravel") and abs(red["delta_metrica"]) >= 0.05 * max(L, 1):
        tese.append(f"Com {', '.join(x['jogador'] for x in red['fora'])} fora, o volume dele muda ({sg(red['delta_fga'])} arremessos, {sg(red['delta_min'])} min).")
    return dict(forca=forca, tese=tese[:3], fatores=fat[:6], contra=con[:6], pontos=round(pts, 1), versao=CFG["versao"],
                origem="regras determinísticas (ops/leitura.json); zonas = proxy da ESPN, sem tracking",
                **({"zonas": zc["txt"]} if zc else {}))


# ------------------------------------------------------------------ 3. ligação entre pernas
def ligacao(ctx, a, b):
    """a, b = dict(pid, m, side, line, chance). Chance conjunta pela frequência conjunta histórica."""
    C = CFG["ligacao"]
    pa, pb = float(a["chance"]), float(b["chance"])
    indep = pa * pb
    base = dict(chance_independente=round(indep, 4), chance_conjunta=round(indep, 4), lift=1.0, n_juntos=0)
    if not (a.get("pid") and b.get("pid")):
        return dict(base, metodo="jogador sem ID exato: independência mantida")
    sa, sb = series(ctx, a["pid"], a["m"]), series(ctx, b["pid"], b["m"])
    common = sa.index.intersection(sb.index)
    ha = (sa[common] > a["line"]) if a["side"] == "Over" else (sa[common] < a["line"])
    hb = (sb[common] > b["line"]) if b["side"] == "Over" else (sb[common] < b["line"])
    n = int(len(common))
    if n < C["min_jogos_juntos"]:
        return dict(base, n_juntos=n, metodo=f"só {n} jogos juntos nas últimas temporadas: independência mantida")
    fa, fb, fab = float(ha.mean()), float(hb.mean()), float((ha & hb).mean())
    if fa == 0 or fb == 0:
        return dict(base, n_juntos=n, metodo="uma das pernas nunca bateu nos jogos juntos: independência mantida")
    lift = fab / (fa * fb)
    ls = 1 + (lift - 1) * n / (n + C["encolhimento_k"])
    pj = min(max(indep * ls, max(0.0, pa + pb - 1)), min(pa, pb))
    return dict(chance_independente=round(indep, 4), chance_conjunta=round(pj, 4), lift=round(lift, 3), lift_encolhido=round(ls, 3), n_juntos=n,
                freq_a=round(fa, 3), freq_b=round(fb, 3), freq_conjunta=round(fab, 3),
                metodo=f"chances do motor × ligação histórica (frequência conjunta ÷ produto das frequências em {n} jogos juntos, "
                       f"encolhida por n/(n+{C['encolhimento_k']})); limitada aos limites de Fréchet")


def combinadas(ctx, legs):
    out = []
    for a, b in combinations(legs, 2):
        if a.get("pid") == b.get("pid") and a["m"] == b["m"]:
            continue
        lg = ligacao(ctx, a, b)
        pj = lg["chance_conjunta"]
        out.append(dict(pernas=[{k: x[k] for k in ("jogador", "mk", "lado", "linha", "chance", "origem")} for x in (a, b)],
                        odd_min_conjunta=round(1 / pj, 2) if pj > 0 else None,
                        odd_min_independente=round(1 / lg["chance_independente"], 2) if lg["chance_independente"] > 0 else None,
                        simulacao=True, **lg))
    out.sort(key=lambda x: -x["chance_conjunta"])
    return out


# ------------------------------------------------------------------ 4. candidatas por leitura
def candidatas(ctx, g, search, picks_keys, rt, now):
    """Linha principal real de uma casa (coleta da edição, ≤ 90 min) para jogadores projetados sem seleção do motor."""
    C = CFG["candidatas"]
    O = ctx.offers
    if O is None or O.empty:
        return []
    import odds_compare as OC
    gname = f"{g['away']} @ {g['home']}"
    out = []
    for s in (x for x in search if x.get("g") == gname):
        key = OC.name_key(s["n"])
        tid = ctx.ab2id.get(s.get("t"))
        pid = ctx.pid(s["n"], s.get("t"))
        if ctx.status.get(pid) in ("out", "doubtful"):
            continue
        for m, mv in (s.get("m") or {}).items():
            if m not in ("pts", "reb", "ast", "fg3m") or mv.get("v3") is None:
                continue
            o = O[(O.key == key) & (O.metric == m)]
            if o.empty:
                continue
            Lc = o.groupby("line").book.nunique().sort_values().index[-1]   # linha com mais casas = principal
            v3 = float(mv["v3"])
            side = "Over" if v3 > Lc else "Under"
            folga = abs(v3 - Lc) / max(Lc, 0.5)
            if folga < C["folga_min"]:
                continue
            rec = ctx.p[(ctx.p.player_id == pid) & (ctx.p.mins > 0)].sort_values("game_date").tail(10) if pid else pd.DataFrame()
            if len(rec) < 8:
                continue
            vals = rec[COMP[m]].sum(axis=1).tolist()
            opp = [ctx.abbr.get(int(x), "") for x in rec.opp_team_id]
            hit = [(v > Lc) if side == "Over" else (v < Lc) for v in vals]
            if sum(hit) < C["l10_min"]:
                continue
            ob = o[(o.line == Lc) & (o.side == side)]
            if ob.empty:
                continue
            best = ob.sort_values("odd").iloc[-1]
            over_p = interp_over(mv.get("lad"), Lc)
            ch = None if over_p is None else (over_p if side == "Over" else 1 - over_p)
            if not ch:
                continue
            if (s["n"], m, side.lower()) in picks_keys:
                continue
            pk = dict(n=s["n"], t=s.get("t"), o=s.get("o"), side=side, line=float(Lc), m=m, v3=v3, mn=s.get("mn"), prob=round(100 * ch) if ch else None,
                      odd=f"{best.odd:.2f}".replace(".", ","), l10=[[v, a, bool(h)] for v, a, h in zip(vals[::-1], opp[::-1], hit[::-1])],
                      h2h=[], chips=[], rank=[], sim=None,
                      why=[f"linha principal das casas {n1(Lc)} contra projeção {n1(v3)} do motor ({100 * folga:.0f}% de folga) e {sum(hit)} de 10 na direção."])
            oid = ctx.ab2id.get(s.get("o"))
            red = redistribuicao(ctx, pk, tid, pid, mv.get("lad")) if tid and pid else None
            le = leitura(ctx, pk, g, pid, tid, oid, red, rt)
            order = ["fraca", "moderada", "forte"]
            if order.index(le["forca"]) < order.index(C["forca_min"]):
                continue
            pk.update(leitura=le, origem="leitura", casa=str(best.book), coleta_utc=str(best.fetched),
                      txt=f"{'Mais' if side == 'Over' else 'Menos'} de {n1(Lc)} {MLBL.get(m, m)}",
                      chips=["Candidata por leitura esportiva (fora da seleção do motor)"],
                      why=[pk["why"][0][0].upper() + pk["why"][0][1:]],
                      odd_min=round(1 / ch, 2) if ch else None, ln=[], med=mv.get("med"))
            if red:
                pk["redist"] = red
                if red.get("texto"):
                    pk["why"].append(red["texto"])
            out.append(pk)
    out.sort(key=lambda x: (-x["leitura"]["pontos"], -(x.get("prob") or 0)))
    return out[:C["max_por_jogo"]]


def load_offers(day_dir, target, now):
    """Ofertas da coleta mais recente do dia (T-60/T-30 ou manhã) feita até `now` e com até 90 min."""
    import multipla as MU
    fs = sorted(glob.glob(str(Path(day_dir) / f"BDH_{target}_*_ODDS_RAW_*.json")) + glob.glob(str(Path(day_dir) / f"BDH_{target}_*_ODDSMANHA_*.json")),
                key=lambda f: re.search(r"(\d{8}T\d{6}Z)", f).group(1) if re.search(r"(\d{8}T\d{6}Z)", f) else "")
    for f in reversed(fs):
        try:
            _, offs = MU.parse_raw(f)
        except Exception as ex:   # noqa: BLE001
            print("::warning::leitura: coleta ilegível", f, repr(ex))
            continue
        if offs.empty:
            continue
        ft = offs.fetched.max()
        age = (now - ft.to_pydatetime()).total_seconds() / 60
        if age < 0:
            continue
        if age > CFG["candidatas"]["idade_max_min"]:
            return None
        return offs
    return None


# ------------------------------------------------------------------ conjunto
def prev_leituras(day_dir, target, cur_name):
    """Leitura e combinadas da última edição de cada jogo ANTES do início (para jogos já iniciados)."""
    st = re.search(r"(\d{8}T\d{6}Z)", cur_name)
    keep = {}
    for f in sorted(glob.glob(str(Path(day_dir) / f"BDH_{target}_*_ENXUTO_*.html")), key=lambda x: re.search(r"(\d{8}T\d{6}Z)", x).group(1)):
        if re.search(r"_(RADAR|PREVIA)_ENXUTO_", f):   # radar D+2 e prévia D+1 (ops/camadas.py) não são edição de decisão
            continue
        s = re.search(r"(\d{8}T\d{6}Z)", f).group(1)
        if st and s >= st.group(1):
            continue
        try:
            D, _, _ = read_D(Path(f).read_text(encoding="utf-8"))
        except Exception:   # noqa: BLE001
            continue
        for g in D.get("games", []):
            if g.get("started") or not any("leitura" in p for p in g.get("picks", [])):
                continue
            keep[g["id"]] = g
    return keep


def enrich(D, ctx, now=None, day_dir=None, target=None, page_name=""):
    now = now or datetime.now(timezone.utc)
    search = D.get("search", [])
    lads = {(s["n"], m): v.get("lad") for s in search for m, v in (s.get("m") or {}).items()}
    prev = prev_leituras(day_dir, target, page_name) if day_dir and target else {}
    reg, combos_reg = [], []
    for g in D.get("games", []):
        if g.get("started"):
            pg = prev.get(g["id"])
            if pg:
                old = {(p["n"], p["m"], p["side"], p["line"]): p for p in pg["picks"]}
                for p in g["picks"]:
                    o = old.get((p["n"], p["m"], p["side"], p["line"]))
                    if o:
                        for k in ("leitura", "redist", "why"):
                            if k in o:
                                p[k] = o[k]
                extra = [p for p in pg["picks"] if p.get("origem") == "leitura"]
                g["picks"] += [p for p in extra if (p["n"], p["m"], p["side"], p["line"]) not in {(q["n"], q["m"], q["side"], q["line"]) for q in g["picks"]}]
                if "combinadas" in pg:
                    g["combinadas"] = pg["combinadas"]
                g["leitura_de"] = "última edição antes do início"
            continue
        rt = roteiro(g)
        legs = []
        for pk in g.get("picks", []):
            tid, oid = ctx.ab2id.get(pk.get("t")), ctx.ab2id.get(pk.get("o"))
            pid = ctx.pid(pk["n"], pk.get("t"))
            lad = lads.get((pk["n"], pk["m"]))
            red = redistribuicao(ctx, pk, tid, pid, lad) if (tid and pid) else None
            if red:
                pk["redist"] = red
                if red.get("texto") and not any(w.startswith("Redistribuição") for w in pk.get("why", [])):
                    pk["why"] = list(pk.get("why") or []) + [red["texto"]]
            pk["leitura"] = leitura(ctx, pk, g, pid, tid, oid, red, rt)
            pk.setdefault("origem", "motor")
        keys = {(p["n"], p["m"], str(p["side"]).lower()) for p in g["picks"]}
        try:
            cands = candidatas(ctx, g, search, keys, rt, now)
        except Exception as ex:   # noqa: BLE001
            print("::warning::leitura: candidatas", g.get("id"), repr(ex))
            cands = []
        g["picks"] += cands
        for pk in g["picks"]:
            ch = (pk.get("prob") or 0) / 100
            if ch > 0:
                legs.append(dict(pid=ctx.pid(pk["n"], pk.get("t")), m=pk["m"], side=pk["side"], line=float(pk["line"]), chance=ch,
                                 jogador=pk["n"], mk=pk["m"], lado=pk["side"], linha=pk["line"], origem=pk.get("origem", "motor")))
        g["combinadas"] = combinadas(ctx, legs)
        pids = {x["jogador"]: x["pid"] for x in legs}
        combos_reg.extend(dict(jogo=g["id"], pernas=[dict(q, pid=pids.get(q["jogador"])) for q in c["pernas"]], chance_independente=c["chance_independente"],
                               chance_conjunta=c["chance_conjunta"], n_juntos=c["n_juntos"]) for c in g["combinadas"])
        for pk in g["picks"]:
            le, rd = pk["leitura"], pk.get("redist") or {}
            reg.append(dict(jogo=g["id"], sigla=f"{g['away']}@{g['home']}", jogador=pk["n"], pid=ctx.pid(pk["n"], pk.get("t")), time=pk.get("t"),
                            mk=pk["m"], lado=pk["side"], linha=pk["line"],
                            origem=pk.get("origem"), chance=pk.get("prob"), odd=pk.get("odd"), forca=le["forca"], pontos=le["pontos"], tese=le["tese"],
                            fatores=le["fatores"], contra=le["contra"], redist=rd or None))
    M = D.get("multi")
    if M:
        M["ligacao"] = ("Múltipla oficial: uma perna por jogo (regra congelada de 03/12), então as pernas seguem tratadas como independentes. "
                        "A ligação entre pernas do MESMO jogo está em cada jogo (combinadas), só em simulação.")
    D.setdefault("meta", {})["leitura"] = dict(versao=CFG["versao"], gerada_utc=now.isoformat(timespec="seconds"),
                                               nota="Leitura esportiva separada do valor; redistribuição e combinadas não mudam chance oficial, "
                                                    "seleção, banca nem múltipla. Zonas = proxy ESPN; sem tracking.")
    D["_combos_reg"] = combos_reg
    return reg


# ------------------------------------------------------------------ auditoria (condição do Eduardo no OK de 11/12)
def _hit(v, side, line):
    if v is None or v == line:
        return None
    return bool(v > line) if side == "Over" else bool(v < line)


def auditar(day_dir, day, p, ledger):
    """Confere a última leitura pré-jogo de cada aposta e combinada (registros *_LEITURA_*.json do dia) com o resultado real.
    Separa o acerto por força da leitura (forte / moderada / fraca) e por origem, e as combinadas conjunta × independente (Brier).
    Ledger por acréscimo, uma vez por rodada. Nada volta para o motor."""
    fs = sorted(glob.glob(str(Path(day_dir) / f"BDH_{day}_*_LEITURA_*.json")), key=lambda f: re.search(r"(\d{8}T\d{6}Z)", f).group(1))
    fs = [f for f in fs if "_MERCADO_LEITURA_" not in Path(f).name]   # *_MERCADO_LEITURA_* é do agente de mercado (outro formato)
    if not fs:
        return None
    items, combos = {}, {}
    for f in fs:   # a última edição que trouxe o jogo é a última antes do início (jogos iniciados não entram no registro)
        R = json.loads(Path(f).read_text(encoding="utf-8"))
        for x in R.get("itens", []):
            items[(x["jogo"], x["jogador"], x["mk"], x["lado"], x["linha"])] = x
        jogos = {c["jogo"] for c in R.get("combinadas", [])}
        for j in jogos:
            combos[j] = [c for c in R["combinadas"] if c["jogo"] == j]
    q = p[(p.game_date == pd.Timestamp(day)) & (p.mins > 0)]
    real = {int(r.player_id): r for r in q.itertuples()}
    val = lambda pid, m: None if pid is None or int(pid) not in real else float(sum(getattr(real[int(pid)], c) for c in COMP[m]))   # noqa: E731
    rows = []
    for x in items.values():
        v = val(x.get("pid"), x["mk"])
        rows.append(dict(target_date=day, tipo="aposta", jogo=x["jogo"], jogador=x["jogador"], mk=x["mk"], lado=x["lado"], linha=x["linha"],
                         origem=x.get("origem"), forca=x["forca"], pontos=x["pontos"], chance=(x.get("chance") or 0) / 100 if x.get("chance") is not None else None,
                         chance_indep=None, real=v, bateu=_hit(v, x["lado"], x["linha"])))
    for j, L in combos.items():
        for c in L:
            hs = [_hit(val(g.get("pid"), g["mk"]), g["lado"], g["linha"]) for g in c["pernas"]]
            y = None if None in hs else bool(all(hs))
            rows.append(dict(target_date=day, tipo="combinada", jogo=j, jogador=" + ".join(g["jogador"] for g in c["pernas"]),
                             mk=" + ".join(g["mk"] for g in c["pernas"]), lado=" + ".join(g["lado"] for g in c["pernas"]),
                             linha=None, origem=" + ".join(str(g.get("origem")) for g in c["pernas"]), forca=None, pontos=None,
                             chance=c["chance_conjunta"], chance_indep=c["chance_independente"], real=None, bateu=y))
    A = pd.DataFrame(rows)
    f = Path(ledger)
    old = pd.read_csv(f) if f.exists() else pd.DataFrame()
    # grava uma vez por rodada, e só com resultados na base (a base pode chegar um dia depois; sem resultado, tenta na manhã seguinte)
    if len(A) and A["real"].notna().any() and not (len(old) and "real" in old and old[old.target_date.astype(str) == day]["real"].notna().any()):
        f.parent.mkdir(parents=True, exist_ok=True)
        A.to_csv(f, mode="a", header=not f.exists(), index=False)
    return resumo(A)


def resumo(A):
    ap = A[(A.tipo == "aposta") & A.bateu.notna()]
    cb = A[(A.tipo == "combinada") & A.bateu.notna()]
    grp = lambda d, k: {str(a): dict(n=int(len(b)), acertos=int(b.bateu.astype(bool).sum()), taxa=round(float(b.bateu.astype(bool).mean()), 3))   # noqa: E731
                        for a, b in d.groupby(k)}
    y = cb.bateu.astype(float) if len(cb) else None
    return dict(apostas_resolvidas=int(len(ap)), por_forca=grp(ap, "forca"), por_origem=grp(ap, "origem"),
                combinadas=dict(n=int(len(cb)), acerto_real=round(float(y.mean()), 3) if len(cb) else None,
                                media_conjunta=round(float(cb.chance.mean()), 3) if len(cb) else None,
                                media_independente=round(float(cb.chance_indep.mean()), 3) if len(cb) else None,
                                brier_conjunta=round(float(((cb.chance - y) ** 2).mean()), 4) if len(cb) else None,
                                brier_independente=round(float(((cb.chance_indep - y) ** 2).mean()), 4) if len(cb) else None),
                nota="Combinadas só em simulação. Poucas rodadas = descritivo; não valida nem refuta.")


def ja_auditada(ledger, day):
    """Rodada já gravada no ledger COM resultados (a base pode chegar um dia depois; sem resultado, a manhã seguinte tenta de novo)."""
    f = Path(ledger) if ledger else None
    if not f or not f.exists():
        return False
    L = pd.read_csv(f)
    return bool(len(L) and "real" in L and L[L.target_date.astype(str) == day]["real"].notna().any())


def main_auditar(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--day-dir", required=True)
    ap.add_argument("--day", required=True)
    ap.add_argument("--players", required=True)
    ap.add_argument("--teams", required=True)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE))
    import potential as PT
    if ja_auditada(a.ledger, a.day):
        print(f"LEITURA (auditoria): {a.day} já auditada")
        return
    p, _ = PT.load(a.players, a.teams)
    R = auditar(a.day_dir, a.day, p, a.ledger)
    if R is None:
        print(f"LEITURA (auditoria): sem registros de leitura em {a.day}")
        return
    if not Path(a.ledger).exists():
        print(f"LEITURA (auditoria): {a.day} ainda sem resultados na base")
        return
    L = pd.read_csv(a.ledger)
    R["acumulado"] = resumo(L)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    print("LEITURA (auditoria):", json.dumps(R, ensure_ascii=False))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "auditar":
        return main_auditar(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--page", required=True)
    ap.add_argument("--rec-dir", required=True)
    ap.add_argument("--day-dir", required=True)
    ap.add_argument("--players", required=True)
    ap.add_argument("--teams", required=True)
    ap.add_argument("--pbp-dir")
    ap.add_argument("--now")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE))
    sys.path.insert(1, str(HERE / "intel"))
    import potential as PT
    import report_game as rg
    now = datetime.fromisoformat(a.now) if a.now else datetime.now(timezone.utc)
    page = Path(a.page)
    html = page.read_text(encoding="utf-8")
    D, _, _ = read_D(html)
    target = json.loads((Path(a.rec_dir) / "manifest.json").read_text())["target_date"]
    p, _ = PT.load(a.players, a.teams)
    names, _ = rg.load_registry()
    stf = Path(a.rec_dir) / "status_pre_jogo.csv"
    status = {}
    if stf.exists():
        for r in pd.read_csv(stf).itertuples():
            if pd.notna(r.player_id):
                status[int(r.player_id)] = str(r.status)
                if isinstance(r.player, str) and "," in r.player:
                    s, f = r.player.split(",", 1)
                    names.setdefault(int(r.player_id), f"{f.strip()} {s.strip()}")
    zones = None
    if a.pbp_dir:
        try:
            import zonas as ZZ
            season = str(p[p.game_date < pd.Timestamp(target)].season_label.max())
            zones = ZZ.Zones(a.pbp_dir, p, target, season, names=names)
        except Exception as ex:   # noqa: BLE001
            print("::warning::leitura: zonas indisponíveis", repr(ex))
    try:
        offers = load_offers(a.day_dir, target, now)
    except Exception as ex:   # noqa: BLE001
        print("::warning::leitura: coletas", repr(ex))
        offers = None
    if offers is not None:
        import odds_compare as OC
        offers = offers.assign(key=offers.name.map(OC.name_key))
    ctx = Ctx(p, target, names=names, status=status, zones=zones, offers=offers, abbr=rg.ABBR)
    reg = enrich(D, ctx, now=now, day_dir=a.day_dir, target=target, page_name=page.name)
    combos_reg = D.pop("_combos_reg", [])
    page.write_text(write_D(html, D), encoding="utf-8")
    st = re.search(r"(\d{8}T\d{6}Z)", page.name)
    mode = page.name.split(f"BDH_{target}_")[1].split("_")[0]
    out = Path(a.day_dir) / f"BDH_{target}_{mode}_LEITURA_{st.group(1) if st else now.strftime('%Y%m%dT%H%M%SZ')}.json"
    out.write_text(json.dumps(dict(versao=CFG["versao"], gerada_utc=now.isoformat(timespec="seconds"), pagina=page.name, itens=reg, combinadas=combos_reg),
                              ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    from collections import Counter
    print(f"LEITURA: {len(reg)} apostas ({dict(Counter(x['forca'] for x in reg))}), "
          f"{sum(1 for x in reg if x['origem'] == 'leitura')} candidatas por leitura, "
          f"{sum(1 for x in reg if x['redist'] and x['redist'].get('mensuravel'))} com redistribuição; registro {out.name}")


if __name__ == "__main__":
    main()
