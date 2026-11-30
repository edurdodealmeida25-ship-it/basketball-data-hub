"""Testes da camada analítica da revisão de 30/11: frequências batem com a sequência exibida, classificação explicável,
referências coletivas só com jogos anteriores, página sem combinados nem instrução de aposta."""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import matchup as M  # noqa: E402
import matchup_detail as D  # noqa: E402
from test_matchup import synth  # noqa: E402

A_, B_ = 1610612737, 1610612738


def mx_synth():
    p, t = synth(40)
    mx = M.Matchup(p, t, "2026-12-31", names={A_ * 100 + k: f"Jogador {k}" for k in range(8)}, rosters=None)
    mx.abbr = {tid: f"T{str(tid)[-2:]}" for tid in range(1610612737, 1610612767)}
    mx.p_all = M.prep(p, t, "2026-12-31")[0][["player_id", "game_id", "mins"]]
    return mx


def test_freq_counts_match_sequence():
    assert D.freq([3, 7, 10, 12, 0], 9.5, "Over") == (2, 5)
    assert D.freq([3, 7, 10, 12, 0], 9.5, "Under") == (3, 5)
    assert D.freq([], 9.5, "Over") == (0, 0)


def test_l10_sequence_and_frequency_block_agree():
    mx = mx_synth()
    col = D.Collective(mx)
    pid = A_ * 100
    html, seq = D.l10_table(mx, col, pid, A_)
    assert len(seq) == min(10, len(col.last_games(A_, 10)))
    played = [s["pts"] for s in seq if s["played"]]
    blk = D.freq_block(mx, pid, "pts", 9.5, "Over", seq, pd.DataFrame(columns=["pts"]), None, 25.0, mx.season)
    k, n = D.freq(played, 9.5, "Over")
    m = re.search(r"L10 do time \(sequência mostrada\)</td><td class=n>(\d+)/(\d+)", blk)
    assert m and (int(m.group(1)), int(m.group(2))) == (k, n)
    # a sequência exibida é a do time, mais recente primeiro
    gids = col.last_games(A_, 10).game_id.tolist()[::-1]
    assert [s["game_id"] for s in seq] == gids


def test_collective_prereferences_use_only_previous_games():
    mx = mx_synth()
    col = D.Collective(mx)
    g = col.g[col.g.team_id == A_].sort_values("game_date")
    row = g.iloc[-1]
    prior = g.iloc[:-1]
    assert np.isclose(row.pre100_pts, 100 * prior.pts.sum() / prior.tposs.sum())
    S = col.season[A_]
    assert np.isclose(S["ortg"], 100 * g.pts.sum() / g.tposs.sum())
    assert col.rank(A_, "pts") in range(1, 7)


def test_classification_rules():
    form_up = dict(kind="minutos", rel=0.20, delta=4.0)
    oc_strong = (1.10, 3, 40, "vs G")
    c = D.classify("pts", form_up, oc_strong, "posição", 0.08, 0, "unverified", None, 20, 5, [])
    assert c["klass"] == "Convergência forte" and c["direction"] == "alta"
    # risco contextual não muda direção nem classe
    c2 = D.classify("pts", form_up, oc_strong, "posição", 0.08, 0, "unverified", None, 20, 5, [("Desgaste", "b2b")])
    assert (c2["klass"], c2["direction"]) == (c["klass"], c["direction"]) and c2["risks"]
    # efeito só de eficiência nunca vira convergência
    c3 = D.classify("pts", dict(kind="eficiência", rel=0.20, delta=4.0), oc_strong, "posição", 0.08, 0, "unverified", None, 20, 5, [])
    assert c3["klass"] not in ("Convergência forte", "Convergência moderada")
    # individual sobe, defesa segura = conflito
    c4 = D.classify("pts", form_up, (0.90, 28, 40, "vs G"), "posição", 0.0, 0, "unverified", None, 20, 5, [])
    assert c4["klass"] == "Sinais em conflito"
    # status em dúvida = condicionado à disponibilidade
    assert D.classify("pts", form_up, oc_strong, "posição", 0.08, 0, "questionable", None, 20, 5, [])["klass"] == "Cenário condicionado à disponibilidade"
    # pouca amostra
    assert D.classify("pts", form_up, oc_strong, "posição", 0.08, 0, "unverified", None, 5, 5, [])["klass"] == "Dados insuficientes"
    # concessão por função nunca sustenta convergência forte (sinal fraco na validação)
    assert D.classify("pts", form_up, oc_strong, "função", 0.08, 0, "unverified", None, 20, 5, [])["klass"] == "Convergência moderada"
    # cada classe explica todos os sinais
    assert len(c["why"]) >= 3


def test_origin_volume_vs_efficiency():
    base = dict(mins=30, tsa=12, pts=15, fg3a=5, fg3m=2, reb=5, ast=3)
    eff = dict(mins=30, tsa=12, pts=22, fg3a=5, fg3m=2, reb=5, ast=3)      # jogador A do exemplo: mesmo volume, mais pontos
    vol = dict(mins=30, tsa=18, pts=22, fg3a=5, fg3m=2, reb=5, ast=3)      # jogador B: mais arremessos
    assert D.origin(base, eff, "pts")["kind"] == "eficiência"
    assert D.origin(base, vol, "pts")["kind"] == "volume"


def test_page_has_no_combos_nor_betting_instruction_and_keeps_anchors():
    import matchup_report as R
    mx = mx_synth()
    gid = "g1"
    fx = pd.DataFrame(dict(game_id=[gid], home_team_id=[B_], away_team_id=[A_], start_utc=[pd.Timestamp("2026-12-31T00:00Z")]))
    rows = []
    for tid, oid in ((A_, B_), (B_, A_)):
        for k in range(8):
            r = dict(game_id=gid, team_id=tid, player_id=tid * 100 + k, opp_team_id=oid, v3_min=25.0, status="unverified", v3_pra=20.0, dec_mean_pra=20.0)
            for m in M.METRICS:
                r.update({f"v3_{m}": 8.0, f"dec_mean_{m}": 8.0, f"dec_med_{m}": 8.0, f"p10_{m}": 3.0, f"p90_{m}": 14.0})
            rows.append(r)
    proj = pd.DataFrame(rows)
    meta = dict(target_date="2026-12-31", git_sha="abc1234", run_id="r1", generated_at_utc="2026-12-30T20:00:00+00:00")
    page, fails, legs, classes = R.build_page(mx, fx, proj, meta, pd.Timestamp("2026-12-30T21:00Z"), None, None, "PRELIMINAR")
    assert not fails, fails
    assert "Combinados" not in page and "data-t='combinados'" not in page
    assert not re.search(r"\b[Aa]poste\b", page) and "odd mínima" not in page
    assert "<!--BDH:TABS_END-->" in page and "<!--BDH:SECTIONS_END-->" in page
    for h in ("A. Informações gerais", "B. Disponibilidade", "C. Produção × concessão coletiva", "D. Características do confronto",
              "E. Análise individual", "F. Histórico comparável", "G. Projeções matemáticas", "H. Síntese contextual", "I. Rastreabilidade"):
        assert h in page
    assert "Probabilidade experimental do modelo" in page and "boletim oficial indisponível" in page.lower()
    # resumo: contagens batem com a classificação gravada
    n_ident = sum(1 for c in classes if c["klass"] in ("Convergência forte", "Convergência moderada"))
    assert f"<b class='g'>{n_ident}</b>convergências identificadas" in page
    for k in D.CLASSES:
        assert f"<td>{k}</td><td class='n'>{sum(1 for c in classes if c['klass'] == k)}</td>" in page
