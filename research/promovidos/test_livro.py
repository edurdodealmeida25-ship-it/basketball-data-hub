import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import livro as L  # noqa: E402

T = lambda s: pd.Timestamp(s, tz="UTC")  # noqa: E731


def F(t, name, pos=False, proj=None):
    return (T(t), name, dict(requisicao=T(t), resposta=pd.NaT, projecoes_arquivo=proj, run_id="1", jogos=set(), pos_escalacao=pos, fonte={}))


def test_grupo():
    assert L.group(1.0, 0.4) == "promovido" and L.group(0.0, 1.0) == "rebaixado"
    assert L.group(1.0, 0.6) == "titular_estavel" and L.group(0.0, 0.2) == "reserva_estavel"


def test_mercado_so_vale_com_projecao_gravada_antes_e_da_mesma_execucao():
    files = [F("2026-12-07T00:20", "t30"), F("2026-12-07T00:46", "t15", pos=True, proj="S1.csv")]
    hit = lambda f: [1]  # noqa: E731
    q, meta, ok, why = L.pick_market(files, lambda f: f, T("2026-12-07T00:41"), T("2026-12-07T00:44"), hit, sombra_arquivo="S1.csv")
    assert ok and why == "" and meta["pos_escalacao"]
    # sem registro prévio da projeção: nunca é válida, mesmo com odd posterior à escalação
    q, meta, ok, why = L.pick_market(files, lambda f: f, T("2026-12-07T00:41"), None, hit, sombra_arquivo=None)
    assert not ok and "sem registro prévio" in why and len(q)
    # coleta do T-15 de outra execução (arquivo de projeções diferente)
    q, meta, ok, why = L.pick_market(files, lambda f: f, T("2026-12-07T00:41"), T("2026-12-07T00:44"), hit, sombra_arquivo="S2.csv")
    assert not ok and "outra execução" in why
    # só há odd anterior: o caso fica no livro, inválido
    q, meta, ok, why = L.pick_market(files[:1], lambda f: f, T("2026-12-07T00:41"), T("2026-12-07T00:44"), hit, sombra_arquivo="S1.csv")
    assert not ok and "anterior" in why and len(q)
    assert L.pick_market(files, lambda f: f, T("2026-12-07T00:41"), None, lambda f: [])[3] == "sem mercado para o jogador"
    assert L.pick_market([], lambda f: f, T("2026-12-07T00:41"), None, lambda f: [])[3] == "sem coleta de odds"


def test_contadores_separados():
    base = dict(data="2026-12-06", horario="T15", grupo_identificado="promovido", fechado=True, erro_de_confirmacao=False)
    Bk = pd.DataFrame([dict(base, player_id=1, status="Confirmed", real_min=30.0),
                       dict(base, player_id=2, status="Confirmed", real_min=0.0),                       # ausente
                       dict(base, player_id=3, status="Confirmed", real_min=20.0, erro_de_confirmacao=True),
                       dict(base, player_id=4, status="Expected", real_min=25.0),                       # não confirmado
                       dict(base, player_id=5, status="Confirmed", real_min=28.0, grupo_identificado="rebaixado")])
    Mk = pd.DataFrame([dict(data="2026-12-06", horario="T15", player_id=1, metric="pts", temporal_valido=True, motivo="", grupo_identificado="promovido"),
                       dict(data="2026-12-06", horario="T15", player_id=3, metric="pts", temporal_valido=False, motivo="odd anterior", grupo_identificado="promovido")])
    c = L.counts(Bk, Mk)
    p = c["promovidos_no_t15"]
    assert (p["identificados"], p["confirmados"], p["jogaram"], p["ausentes"], p["erro_de_confirmacao"], p["com_mercado"], p["com_mercado_valido"]) == (4, 3, 2, 1, 1, 2, 1)
    assert c["rebaixados_no_t15"]["identificados"] == 1
    assert c["regua"]["promovidos_que_jogaram"] == 3 and c["regua"]["promovidos_com_linha_valida"] == 1 and c["regua"]["rodadas"] == 1


def test_escalacao_coletada_depois_do_inicio_nao_entra():
    row = lambda pid, t, arq: dict(game_id="espn:1", player_id=pid, horario="T15", coleta_escalacao_utc=T(t), escalacao_arquivo=arq)  # noqa: E731
    Lr = pd.DataFrame([row(1, "2026-12-11T02:41", "a"), row(1, "2026-12-11T03:11", "b"),      # 2ª coleta 11 min depois do início
                       row(2, "2026-12-11T03:00", "c"),                                        # no instante do início: fora
                       dict(row(3, "2026-12-11T03:11", "b"), game_id="espn:2")])               # jogo sem horário conhecido: fica
    out = L.drop_after_start(Lr, {"espn:1": T("2026-12-11T03:00")})
    assert sorted(out.escalacao_arquivo) == ["a", "b"] and set(out.player_id) == {1, 3}
    assert out.set_index("player_id").coletas_pos_inicio_descartadas.to_dict() == {1: 1, 3: 0}
    assert L.drop_after_start(Lr.iloc[:0], {}).empty
