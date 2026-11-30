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
    app = D.appearances(mx, pid, mx.season, A_)
    blk = D.freq_block(mx, pid, "pts", 9.5, "Over", seq, pd.DataFrame(columns=["pts"]), None, 25.0, mx.season, A_)
    k, n = D.freq(app.pts.tail(10).tolist(), 9.5, "Over")
    m = re.search(r"Últimas 10 atuações</td><td class=n>(\d+)/(\d+)", blk)
    assert m and (int(m.group(1)), int(m.group(2))) == (k, n)
    wl = D.windows_line(mx, col, pid, A_, "pts", seq)
    assert wl["a10"] == app.pts.tail(10).tolist() and wl["part"] == (sum(s_["played"] for s_ in seq), len(seq))
    # o que o cartão exibe é exatamente a sequência usada na frequência
    assert D.freq(wl["a10"], 9.5, "Over") == (k, n)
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
    up = dict(kind="minutos", rel=0.20, delta=4.0, parts=[4.0, 0.0, 0.0])
    up10 = dict(kind="minutos", rel=0.18, delta=3.6)
    strong = (1.10, 3, 40, "vs G")
    C = lambda **k: D.classify(k.get("m", "pts"), k.get("form", up), k.get("form10", up10), k.get("oc", strong), k.get("kind", "posição"), k.get("mod", 0.08),
                               k.get("env", 0), k.get("st", "unverified"), None, k.get("n", 20), k.get("n5", 5), (10, 10), k.get("risks", []))
    c = C()
    assert c["klass"] == "Convergência forte" and c["direction"] == "alta" and c["score"] >= 1.0
    # risco contextual não muda direção, classe nem pontuação
    c2 = C(risks=[("Desgaste", "b2b")])
    assert (c2["klass"], c2["direction"], c2["score"]) == (c["klass"], c["direction"], c["score"]) and c2["risks"]
    # o V7.1 é só coerência: não cria convergência sozinho e, incoerente, impede 'forte'
    assert C(mod=0.30)["score"] == c["score"]
    assert C(mod=-0.10)["klass"] == "Convergência moderada"
    # o ambiente coletivo não soma pontos (mesma evidência da concessão)
    assert C(env=1)["score"] == c["score"]
    # efeito só de eficiência não sustenta convergência
    eff = dict(kind="eficiência", rel=0.20, delta=4.0, parts=[0.0, 0.0, 4.0])
    assert C(form=eff)["klass"] not in ("Convergência forte", "Convergência moderada")
    # sem corte binário: 14% e 16% dão pontuações vizinhas
    s14 = C(form=dict(kind="minutos", rel=0.14, delta=2.6, parts=[2.6, 0, 0]))["dims"]["si"]
    s16 = C(form=dict(kind="minutos", rel=0.16, delta=2.9, parts=[2.9, 0, 0]))["dims"]["si"]
    assert 0 < s16 - s14 < 0.2
    # individual sobe, adversário segura = conflito
    assert C(oc=(0.90, 28, 40, "vs G"), mod=0.0)["klass"] == "Sinais em conflito"
    assert C(st="questionable")["klass"] == "Cenário condicionado à disponibilidade"
    assert C(n=5)["klass"] == "Dados insuficientes"
    # concessão por função vale metade
    assert C(kind="função")["dims"]["sa"] < c["dims"]["sa"]


def test_comparison_only_matches_common_games(tmp_path):
    import matchup_report as R
    now = pd.Timestamp("2026-11-30T23:00Z")
    pre = pd.DataFrame([dict(game_id="g1", game="A@B", player_id=1, player="P1", metric="pts", klass="Estabilidade", status="unverified", v3=10, v71_mean=10),
                        dict(game_id="g2", game="C@D", player_id=2, player="P2", metric="pts", klass="Convergência forte", status="unverified", v3=10, v71_mean=10),
                        dict(game_id="g3", game="E@F", player_id=3, player="P3", metric="pts", klass="Estabilidade", status="unverified", v3=10, v71_mean=10)])
    pre.to_csv(tmp_path / "BDH_2026-11-30_PRELIMINAR_CLASSES_20261130T170000Z.csv", index=False)
    cur = [dict(game_id="g1", game="A@B", player_id=1, player="P1", metric="pts", klass="Convergência moderada", status="questionable", v3=11, v71_mean=10)]
    fx_all = pd.DataFrame(dict(game_id=["g1", "g2", "g3"], start_utc=[now + pd.Timedelta("1h"), now + pd.Timedelta("3h"), now - pd.Timedelta("1h")]))
    ch = R.changes_since_preliminary(tmp_path, dict(target_date="2026-11-30"), "T60", cur, None, fx_all.iloc[:1], fx_all, now)
    G = ch["groups"]
    assert len(G["klass"]) == 1 and len(G["disp"]) == 1 and len(G["proj"]) == 1
    assert any("C@D" in x and "não chegou" in x for x in G["pend"]) and any("E@F" in x and "iniciada" in x for x in G["scope"])
    assert not any("P2" in x for x in G["disp"] + G["klass"])          # jogo fora do lote não vira 'retirado'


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
    assert "<!--BDH:TABS_END-->" in page and not legs          # sem distribuição congelada: nenhuma probabilidade and "<!--BDH:SECTIONS_END-->" in page
    for h in ("A. Informações gerais", "B. Disponibilidade", "C. Produção × concessão coletiva", "D. Características do confronto",
              "E. Análise individual", "F. Histórico comparável", "G. Projeções matemáticas", "H. Síntese contextual", "I. Rastreabilidade"):
        assert h in page
    assert "Probabilidade experimental do modelo" in page and "boletim oficial indisponível" in page.lower()
    # resumo: contagens batem com a classificação gravada
    # vista de decisão: sem distribuição congelada não há jogador selecionado; a análise completa fica em "ver detalhes"
    assert "<b class='g'>0</b>jogadores selecionados" in page and "Ver análise completa do jogo (A–I)" in page
    assert "Ver detalhes da rodada" in page and "Odds do jogo: ainda não coletadas" in page
    for k in D.CLASSES:
        assert f"<td>{k}</td><td class='n'>{sum(1 for c in classes if c['klass'] == k)}</td>" in page
