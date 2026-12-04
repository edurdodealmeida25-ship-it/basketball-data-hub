"""Medição no preço da casa em que o Eduardo aposta (Stake). Só contabilidade, sem requisição (04/12/2026)."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import book_audit as BA  # noqa: E402
import casa_alvo as CA  # noqa: E402
import odds_compare as OC  # noqa: E402

DAY = "2026-12-05"
START = "2026-12-06T00:30:00Z"
GEN = "2026-12-06T00:00:00+00:00"


def raw(path, fetched, markets, start=START):
    """ODDS_RAW mínimo. markets = [(id, nome, estatística, linha de consenso, {casa: (linha, odd over, odd under)})]."""
    odds, pl = {}, {}
    for pid, nm, stat, line, books in markets:
        pid = f"P{pid}"                                                      # na fonte o id do jogador é texto
        pl[pid] = dict(playerID=pid, name=nm, teamID="AAA_NBA")
        for i, (side, opp) in enumerate((("over", "under"), ("under", "over"))):
            odds[f"{stat}-{pid}-game-ou-{side}"] = dict(
                oddID=f"{stat}-{pid}-game-ou-{side}", opposingOddID=f"{stat}-{pid}-game-ou-{opp}", statID=stat, statEntityID=pid, periodID="game",
                betTypeID="ou", sideID=side, bookOverUnder=str(line), bookOdds="-110",
                byBookmaker={bk: dict(overUnder=str(v[0]), odds=v[1 + i], available=True) for bk, v in books.items() if v[1 + i] is not None})
    Path(path).write_text(json.dumps(dict(fetched_at_utc=fetched, data=[dict(eventID="E1", status=dict(startsAt=start), players=pl, odds=odds)])))


def shadow_r(day_dir, rows):
    """Registro da sombra R com o mínimo que a medição usa. rows = [(id, nome, métrica, V7.1, temporada, leitura, linha de consenso)]."""
    R = pd.DataFrame([dict(target_date=DAY, game_id="g1", generated_at_utc=GEN, start_utc=START, player_id=p, player=nm, metric=m, v71_mean=v, v71_med=v,
                           season_mean=s, l20_mean=s, l10_mean=s, l5_mean=s, lado_leitura=rd, lado_temporada="Over" if s > lc else "Under",
                           linha_casa=lc, odd_over=1.909, odd_under=1.909) for p, nm, m, v, s, rd, lc in rows])
    R.to_csv(Path(day_dir) / f"BDH_{DAY}_T30_SOMBRA_R_20261206T000000Z.csv", index=False)


def compara(day_dir, rows, fetched="2026-12-06T00:00:00+00:00"):
    """ODDS_COMPARA mínimo. rows = [(id, métrica, lado, casa, linha da casa, odd, status, degrau nosso)]."""
    C = pd.DataFrame([dict(game_id="g1", player_id=p, metric=m, side=sd, bookmaker=bk, book_line=bl, book_odds=od, status=st, our_line=ol,
                           fetched_at_utc=fetched) for p, m, sd, bk, bl, od, st, ol in rows])
    C.to_csv(Path(day_dir) / f"BDH_{DAY}_T30_ODDS_COMPARA_20261206T000000Z.csv", index=False)


def setup(tmp_path, with_stake=True):
    dd = tmp_path / "reports" / DAY
    dd.mkdir(parents=True)
    stake = (lambda *v: dict(stake=v)) if with_stake else (lambda *v: {})
    raw(dd / f"BDH_{DAY}_T60_ODDS_RAW_20261205T233000Z.json", "2026-12-05T23:30:00+00:00", [      # coleta mais antiga: não é a que vale
        (101, "Ana Um", "points", 20.5, dict(fanduel=(20.5, "-110", "-110"), **stake(21.5, "-120", "+100")))])
    raw(dd / f"BDH_{DAY}_T30_ODDS_RAW_20261206T000000Z.json", "2026-12-06T00:00:00+00:00", [
        (101, "Ana Um", "points", 20.5, dict(fanduel=(20.5, "-110", "-110"), **stake(20.5, "-125", "-105"))),          # mesma linha, margem maior
        (102, "Bia Dois", "rebounds", 7.5, dict(fanduel=(7.5, "-110", "-110"), **stake(8.5, "+100", "-130"))),         # linha diferente
        (103, "Cau Tres", "assists", 5.5, dict(fanduel=(5.5, "-110", "-110"), **stake(5.5, "-115", None)))])           # só um lado: fora
    raw(dd / f"BDH_{DAY}_T15_ODDS_RAW_20261206T004500Z.json", "2026-12-06T00:45:00+00:00", [      # depois do início: não entra
        (101, "Ana Um", "points", 20.5, dict(fanduel=(20.5, "-110", "-110"), **stake(25.5, "-110", "-110")))])
    shadow_r(dd, [(101, "Ana Um", "pts", 22.0, 19.0, "Over", 20.5), (102, "Bia Dois", "reb", 8.0, 9.0, None, 7.5), (103, "Cau Tres", "ast", 6.0, 6.0, None, 5.5)])
    act = pd.DataFrame(dict(player_id=[101, 102, 103], minutes_numeric=[34.0, 30.0, 28.0], pts=[24.0, 0, 0], reb=[0, 8.0, 0], ast=[0, 0, 4.0], fg3m=0.0))
    return dd, act


def test_definitions_fixed_and_no_network():
    assert CA.BOOK == "stake" and CA.NAME == "Stake" and CA.CFG["ic_min_jogos"] == BA.MIN_GAMES_CI
    assert OC.BOOK["stake"] == "Stake"
    src = Path(CA.__file__).read_text()
    assert "urllib" not in src and "requests" not in src and "fetch_events" not in src       # lê só o que já foi gravado
    assert len(CA.params_hash()) == 12


def test_scan_takes_last_collection_before_start_with_both_sides(tmp_path):
    dd, _ = setup(tmp_path)
    mk, books = CA.scan(dd)
    assert books == {"fanduel", "stake"}
    assert len(mk) == 2 and set(mk.key) == {"ana um", "bia dois"}                            # Cau Tres só tem o Over na Stake
    a = mk[mk.key == "ana um"].iloc[0]
    assert a.line == 20.5 and abs(a.odd_over - 1.8) < 1e-9 and abs(a.odd_under - 1.952) < 1e-9 and a.raw_file.endswith("20261206T000000Z.json")
    assert len(CA.scan(dd, book="bovada")[0]) == 0


def test_grade_same_markets_two_prices(tmp_path):
    import shadow_r as SR
    dd, act = setup(tmp_path)
    mk, _ = CA.scan(dd)
    G = CA.grade(CA.attach(SR.grade(SR.final_rows(dd), act), mk))
    assert len(G) == 2 and set(G.player) == {"Ana Um", "Bia Dois"}                           # só os mercados com preço na Stake
    a, b = G[G.player == "Ana Um"].iloc[0], G[G.player == "Bia Dois"].iloc[0]
    assert a.mesma_linha and not b.mesma_linha and b.dif_linha == 1.0
    # Ana: V7.1 22,0 acima de 20,5 nos dois preços; fez 24: Over bate; retorno na odd de cada preço
    assert a.lado_modelo_alvo == "Over" and bool(a.acerto_modelo_alvo) and abs(a.retorno_modelo_alvo - 0.8) < 1e-9
    assert a.lado_modelo_consenso == "Over" and abs(a.retorno_modelo_consenso - 0.909) < 1e-9
    assert a.lado_temporada_alvo == "Under" and not bool(a.acerto_temporada_alvo) and a.retorno_temporada_alvo == -1.0
    assert a.lado_leitura_alvo == "Over" and bool(a.acerto_leitura_alvo)
    assert abs(a.prob_modelo_alvo - (1 / 1.8) / (1 / 1.8 + 1 / 1.952)) < 1e-9
    assert abs(a.margem_alvo - (1 / 1.8 + 1 / 1.952 - 1)) < 1e-9 and a.margem_alvo > a.margem_consenso
    # Bia: V7.1 8,0 fica acima de 7,5 (consenso) e abaixo de 8,5 (Stake); fez 8: o lado muda e os dois batem
    assert b.lado_modelo_consenso == "Over" and bool(b.acerto_modelo_consenso)
    assert b.lado_modelo_alvo == "Under" and bool(b.acerto_modelo_alvo) and abs(b.retorno_modelo_alvo - (1.769 - 1)) < 1e-9
    assert pd.isna(b.lado_leitura_alvo) and pd.isna(b.acerto_leitura_alvo) and np.isnan(b.retorno_leitura_alvo)   # sem leitura: fora desse lado
    assert not bool(b.acerto_under_consenso) and bool(b.acerto_under_alvo)                    # Under 7,5 perde, Under 8,5 bate
    assert set(G.casa_alvo) == {"stake"} and set(G.param_hash) == {CA.params_hash()}


def _readings():
    return pd.DataFrame([
        dict(target_date=DAY, game_id="g1", game="AAA@BBB", start_utc=START, player_id=101, player="Ana Um", metric="pts", side="Over", line=20.5,
             chance=0.60, odd_min=1.67, klass="Convergência forte", real=24.0, resultado="bateu", status_preco="vale", casa="fanduel", odd_casa=1.91),
        dict(target_date=DAY, game_id="g1", game="AAA@BBB", start_utc=START, player_id=102, player="Bia Dois", metric="reb", side="Under", line=7.5,
             chance=0.58, odd_min=1.73, klass="Convergência moderada", real=8.0, resultado="não bateu", status_preco="vale", casa="fanduel", odd_casa=1.91),
        dict(target_date=DAY, game_id="g1", game="AAA@BBB", start_utc=START, player_id=103, player="Cau Tres", metric="ast", side="Over", line=4.5,
             chance=0.62, odd_min=1.62, klass="Convergência moderada", real=4.0, resultado="não bateu", status_preco="vale", casa="fanduel", odd_casa=1.80),
        dict(target_date=DAY, game_id="g1", game="AAA@BBB", start_utc=START, player_id=104, player="Dan Quatro", metric="pts", side="Over", line=10.5,
             chance=0.61, odd_min=1.64, klass="Convergência moderada", real=12.0, resultado="bateu", status_preco="vale", casa="fanduel", odd_casa=1.90)])


def test_reading_status_uses_only_target_book(tmp_path):
    dd, _ = setup(tmp_path)
    compara(dd, [
        (101, "pts", "Over", "fanduel", 20.5, 1.91, "vale", 20.5), (101, "pts", "Over", "stake", 20.5, 1.60, "nao_vale", 20.5),   # Stake paga menos que a mínima
        (102, "reb", "Under", "fanduel", 7.5, 1.91, "vale", 7.5), (102, "reb", "Under", "stake", 8.5, 1.77, "vale", 7.5),        # linha mais fácil, mínima conservadora
        (103, "ast", "Over", "fanduel", 4.5, 1.80, "vale", 4.5), (103, "ast", "Over", "stake", 5.5, 2.10, "vale", 5.5),          # Stake só em linha mais difícil
        (104, "pts", "Over", "fanduel", 10.5, 1.90, "vale", 10.5)])                                                                # Stake não tem o mercado
    L = CA.reading_status(_readings(), dd)
    assert list(L.status_alvo) == ["nao_vale", "vale", "linha_dificil", "sem_preco"]
    assert list(L.status_preco) == ["vale"] * 4                                               # a regra A1 (qualquer casa) fica como estava
    assert L.linha_preco_alvo.iloc[1] == 8.5 and L.odd_alvo.iloc[1] == 1.77
    assert bool(L.acerto_alvo.iloc[0]) and abs(L.retorno_alvo.iloc[0] - 0.60) < 1e-9          # Over 20,5 com 24 bate, na odd da Stake
    assert bool(L.acerto_alvo.iloc[1]) and abs(L.retorno_alvo.iloc[1] - 0.77) < 1e-9          # Under 8,5 com 8 bate; na nossa linha 7,5 não bateria
    assert pd.isna(L.acerto_alvo.iloc[2]) and pd.isna(L.acerto_alvo.iloc[3])
    full = BA.price_status(_readings().drop(columns=["status_preco", "casa", "odd_casa"]), dd)   # sem filtro: comportamento da A1 intacto
    assert list(full.status_preco) == ["vale"] * 4 and full.casa.iloc[0] == "fanduel"
    assert len(CA.reading_status(None, dd)) == 0


def test_audit_block_absent_book_writes_nothing(tmp_path):
    dd, act = setup(tmp_path, with_stake=False)
    h = CA.audit_block(tmp_path, DAY, act, _readings())
    assert "a coleta não trouxe preços da Stake" in h and "0 de 3 mercados de jogador" in h and "Casas na coleta: FanDuel" in h
    assert "Mesmos mercados, dois preços" not in h
    assert not (tmp_path / "ops" / "casa_alvo_avaliacao.csv").exists() and not (tmp_path / "ops" / "casa_alvo_leituras.csv").exists()


def test_audit_block_records_once_and_reports(tmp_path):
    dd, act = setup(tmp_path)
    compara(dd, [(101, "pts", "Over", "stake", 20.5, 1.80, "vale", 20.5), (102, "reb", "Under", "stake", 8.5, 1.77, "vale", 7.5)])
    h = CA.audit_block(tmp_path, DAY, act, _readings(), n_boot=50)
    f, fl = tmp_path / "ops" / "casa_alvo_avaliacao.csv", tmp_path / "ops" / "casa_alvo_leituras.csv"
    assert len(pd.read_csv(f)) == 2 and len(pd.read_csv(fl)) == 4
    for t in ("No preço da Stake", "a Stake tem preço em 2 de 3 mercados", "mesma linha do consenso em 50,0%", "quando difere, a distância média é de 1,00",
              "Mesmos mercados, dois preços", "Leituras finais: a Stake paga a odd mínima?", "4 com “vale” pela regra A1"):
        assert t in h, t
    assert "(— a —)" not in h and "nan" not in h.lower()                                      # 1 jogo: sem intervalo, sem lixo na tela
    h2 = CA.audit_block(tmp_path, DAY, act, _readings(), n_boot=50)                           # segunda conferência da mesma rodada: não grava de novo
    assert len(pd.read_csv(f)) == 2 and len(pd.read_csv(fl)) == 4 and "2 de 2" in h2
    dry = tmp_path / "seco"
    (dry / "reports").mkdir(parents=True)
    (dry / "reports" / DAY).symlink_to(dd)
    assert "Mesmos mercados, dois preços" in CA.audit_block(dry, DAY, act, _readings(), no_ledger=True, n_boot=50)
    assert not (dry / "ops").exists()                                                         # ensaio não grava
