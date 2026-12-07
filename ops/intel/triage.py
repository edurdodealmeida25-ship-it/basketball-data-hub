"""BDH · Inteligência esportiva — triagem esportiva de TODO o universo elegível (INTEL-1.1, P0 §2.1–2.2).

Só sinais esportivos: sustentação histórica (Over e Under, simétricos), mudança de regime/função, compatibilidade com o contexto de
hoje, contradições e oportunidades (companheiro fora/retorno). NÃO usa disponibilidade de mercado nem seleção/probabilidade do
V3/V7.1 (essas comparações vêm depois). Cada caso recebe uma decisão automática:

  aprofundar  — vai ao pacote com as perguntas completas (limite por jogo, ordem do escore esportivo)
  triagem     — vai ao pacote em formato compacto (uma linha), para revisão por exceção da IA
  sem leitura — não vai ao pacote, com o motivo explícito (fora, amostra insuficiente, sem nível sustentado nem sinal)

Cobertura = casos aprofundados + triados sobre o universo elegível; os "sem leitura" ficam listados com o motivo.
"""
from __future__ import annotations

from history import ML, PAR

T = PAR["triage"]


def score(pl, m, x):
    """Escore esportivo e razões (nada de mercado nem do motor)."""
    th = x["thesis"]
    pts, why = 0, []
    for s in ("Over", "Under"):
        t = th[s]
        if t.get("level") is None:
            continue
        c = t["cls"]
        if c == "A":
            pts += 3
            why.append(f"{s} {t['level']} sustentado ({round(100 * (t.get('f') or 0))}%)")
        elif c in ("B", "C"):
            pts += 2
            why.append(f"{s} {t['level']} condicional ({c})")
        elif c == "D":
            pts += 3
            why.append(f"{s} {t['level']} com contradição material")
        elif c == "E":
            pts += 2
            why.append(f"{s} {t['level']} depende de mecanismo experimental")
    reg = (pl.get("regime") or {}).get("changes") or []
    if reg:
        rv = (pl.get("regime_view") or {}).get("metrics", {}).get(m) or {}
        d = rv.get("d_total")
        if d is None or abs(d) >= 0.15:
            pts += 2
            why.append(f"regime: {reg[0]['kind']} desde {reg[0]['start']}" + (f" ({d:+.0%} na métrica)" if d is not None else ""))
    flags = [f for s in ("Over", "Under") for f in th[s]["flags"]]
    if any(f["k"] == "companheiro ausente" for f in flags) or any("sem " in str(c.get("kind", "")) for c in reg):
        pts += 2
        why.append("redistribuição possível (companheiro fora/retorno)")
    if any(f["w"] == "C" for f in flags):
        pts += 1
        why.append("contexto de hoje contraria o padrão")
    if x.get("combo"):
        pts -= 1   # combinados: descritivos; entram por exceção quando o sinal é forte
    mpg = ((x["identity"]["minutes"].get("temporada") or {}).get("mean")) or 0
    if mpg < T["min_mpg"]:
        pts -= 3
        why.append(f"exposição baixa ({mpg:.0f} min/j)")
    return pts, why


def run(doc):
    """Decide aprofundar / triagem / sem leitura para todos os casos; devolve {key: dict} e o resumo de cobertura."""
    target = doc["target_date"]
    by_game, decided = {}, {}
    for gm in doc["games"]:
        for pl in gm["players"]:
            mets = pl.get("metrics") or {}
            if not mets:
                for m in ML:
                    if m in PAR["metrics"] or m in PAR.get("combos", {}):
                        k = f"{target}|{gm['id']}|{pl['pid']}|{m}"
                        decided[k] = dict(decision="sem leitura", reason=pl.get("coverage") or "sem dados", score=None, why=[])
                continue
            for m, x in mets.items():
                k = f"{target}|{gm['id']}|{pl['pid']}|{m}"
                if pl.get("status") == "out":
                    decided[k] = dict(decision="sem leitura", reason="fora pelo boletim/escalação", score=None, why=[])
                    continue
                sc, why = score(pl, m, x)
                has_level = any(x["thesis"][s].get("level") is not None for s in ("Over", "Under"))
                if not has_level and sc < 2:
                    decided[k] = dict(decision="sem leitura", reason="sem nível sustentado nem sinal esportivo", score=sc, why=why)
                    continue
                by_game.setdefault(gm["id"], []).append((sc, k, why))
    for gid, c in by_game.items():
        c.sort(key=lambda z: (-z[0], z[1]))
        for i, (sc, k, why) in enumerate(c):
            deep = i < T["deep_per_game"] and sc >= T["deep_score"]
            decided[k] = dict(decision="aprofundar" if deep else "triagem", reason="escore esportivo" if deep else "revisão por exceção", score=sc, why=why)
    return decided


def coverage(decided, interpreted=None):
    """Resumo mensurável: universo, aprofundados, triados, sem leitura (por motivo) e, depois da importação, interpretados."""
    n = len(decided)
    c = {"aprofundar": 0, "triagem": 0, "sem leitura": 0}
    reasons = {}
    for v in decided.values():
        c[v["decision"]] += 1
        if v["decision"] == "sem leitura":
            reasons[v["reason"]] = reasons.get(v["reason"], 0) + 1
    out = dict(universo=n, aprofundados=c["aprofundar"], triados=c["triagem"], sem_leitura=c["sem leitura"], sem_leitura_motivos=reasons,
               cobertura_estruturada=round((c["aprofundar"] + c["triagem"]) / n, 3) if n else None,
               cobertura_profunda=round(c["aprofundar"] / n, 3) if n else None)
    if interpreted is not None:
        out["interpretados_ia"] = len(interpreted)
        out["cobertura_ia"] = round(len(interpreted) / n, 3) if n else None
    return out
