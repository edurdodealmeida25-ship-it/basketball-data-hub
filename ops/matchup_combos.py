"""BDH — combinados (múltiplas) PRESERVADOS FORA do relatório operacional (revisão de 30/11, §19).

Não é chamado pelo relatório. Fica para estudos futuros. Limitações registradas: tratar jogos diferentes como independentes
é uma hipótese não validada, e o mesmo jogo não tem probabilidade conjunta (sem metodologia validada).
"""
import numpy as np

from matchup_report import ML, e, n1  # noqa: E402


def _leg_txt(x):
    return f"{x['player']} ({x['team']}) {x['side']} {n1(x['line'])} {ML[x['metric']]}"


def build_combos(legs):
    """Múltiplas de jogos DIFERENTES: chance = produto (jogos tratados como independentes), odd mínima = 1 ÷ produto.
    Mesmo jogo: só jogadores diferentes e uma perna por jogador; resultados correlacionados e o registro não guarda
    simulações conjuntas do V7.1, então a chance conjunta fica 'não estimada' (sem odd mínima)."""
    best = [x for x in legs if x["best"]]
    # melhor perna por jogo (maior chance), um jogador por perna
    per_game = {}
    for x in sorted(best, key=lambda x: -x["chance"]):
        per_game.setdefault(x["game_id"], x)
    pool = sorted(per_game.values(), key=lambda x: -x["chance"])
    combos = []
    for size, nome in ((2, "Dupla"), (3, "Tripla")):
        if len(pool) >= size:
            L = pool[:size]
            ch = float(np.prod([x["chance"] for x in L]))
            combos.append(dict(kind="multi", name=f"{nome} de jogos diferentes", legs=L, chance=ch, odd_min=float(np.ceil(100 / ch) / 100), joint="produto (jogos independentes)"))
    if len(pool) >= 4:
        L = pool[2:4]
        ch = float(np.prod([x["chance"] for x in L]))
        combos.append(dict(kind="multi", name="Dupla alternativa", legs=L, chance=ch, odd_min=float(np.ceil(100 / ch) / 100), joint="produto (jogos independentes)"))
    for gid in sorted({x["game_id"] for x in best}):
        gl, seen = [], set()
        for x in sorted([y for y in best if y["game_id"] == gid], key=lambda y: -y["chance"]):
            if x["player_id"] not in seen:
                gl.append(x); seen.add(x["player_id"])
        if len(gl) >= 2:
            combos.append(dict(kind="same_game", name=f"Mesmo jogo · {gl[0]['game']} {gl[0]['tip']}", legs=gl[:2], chance=None, odd_min=None,
                               joint="não estimada (mesmo jogo: pernas correlacionadas; o registro não tem simulações conjuntas do V7.1)",
                               naive=float(np.prod([y["chance"] for y in gl[:2]]))))
    for i, c in enumerate(combos, 1):
        c["id"] = f"C{i}"
    out = ["<section class='tab' id='combinados'><div class='band'><b>Combinados para acompanhar</b>: montados só com as pernas 🔎 Buscar dos destaques (odd mínima ≥ 1.40), "
           "um jogador por perna. Múltipla de jogos diferentes: chance = produto das chances, odd mínima = 1 ÷ produto; só vale se a casa pagar isso ou mais. "
           "Cada erro de estimativa se multiplica na combinada: trate como acompanhamento, não como certeza. Todos ficam registrados antes do jogo para auditoria.</div>"]
    if not combos:
        out.append("<p>Pernas insuficientes hoje para montar combinados.</p>")
    for c in combos:
        right = (f"<span class='big'>{c['odd_min']:.2f}</span><br><span class='mu'>odd mínima</span><br><span class='mu'>chance {round(100 * c['chance'])}%</span>"
                 if c["chance"] is not None else "<span class='mu'>chance conjunta<br>não estimada</span>")
        warn = ("" if c["kind"] == "multi" else
                f"<div class='warn'>⚠️ Mesmo jogo: as pernas se influenciam (ritmo, placar, minutos). O produto simples ({round(100 * c['naive'])}%) é só referência, não a chance real.</div>")
        risk = "".join(f"<div class='warn'>⚠️ {e(x['player'])}: {e(x['risks'].split(' | ')[0])}</div>" for x in c["legs"] if x["risks"])
        out.append(f"<div class='card'><div class='row'><div><span class='nm'>{e(c['id'])} · {e(c['name'])}</span><ul>"
                   + "".join(f"<li>{e(_leg_txt(x))} — {x['game']} {x['tip']} · {round(100 * x['chance'])}% · mín. {x['odd_min']:.2f} · L10 {x['l10_hits']}/{x['l10_n']}</li>" for x in c["legs"])
                   + f"</ul></div><div style='text-align:right;flex:0 0 auto'>{right}</div></div>{warn}{risk}</div>")
    out.append("</section>")
    return combos, "".join(out)


