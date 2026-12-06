"""Agente de disponibilidade (ops/disponibilidade.py; Eduardo, 04/12). Sem rede: escalação e boletim sintéticos."""
import json
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import disponibilidade as DP  # noqa: E402

D = "2026-12-04"
START = "2026-12-05T00:00:00+00:00"
ATL, PHI = 1610612737, 1610612755
NOW = datetime(2026, 12, 4, 23, 0, tzinfo=timezone.utc)


def _p(pid, name, pos, lst="Expected", ros="Active"):
    return dict(personId=pid, playerName=name, position=pos, lineupStatus=lst, rosterStatus=ros, timestamp="2026-12-04T18:00:00")


def _raw(status="Expected", inativos=()):
    atl = [_p(1, "Jalen Johnson", "PF", status), _p(2, "Dyson Daniels", "SF", status), _p(3, "Onyeka Okongwu", "C", status),
           _p(4, "Nickeil Alexander-Walker", "SG", status), _p(5, "Kingston Flemings", "PG", status)]
    atl += [_p(pid, f"Inativo {pid}", "", status, "Inactive") for pid in inativos]
    phi = [_p(10 + i, f"PHI {i}", "G", status) for i in range(5)]
    return dict(ok=True, coletado_utc="2026-12-04T22:30:00+00:00",
                dados=dict(games=[dict(gameId="0022601202", gameStatus=1, homeTeam=dict(teamId=ATL, players=atl), awayTeam=dict(teamId=PHI, players=phi))]))


def _day(tmp, lineup_status="Expected", inativos=(), inj_rows=(), morning_out=()):
    rec = tmp / "prospective" / D / "20261204T220000Z"
    mor = tmp / "prospective" / D / "20261204T103000Z"
    for r in (rec, mor):
        r.mkdir(parents=True)
    proj = [dict(game_id="espn:1", team_id=ATL, player_id=pid, v3_min=m) for pid, m in [(1, 34), (2, 33), (3, 30), (4, 31), (5, 26), (6, 30), (7, 12)]]
    proj += [dict(game_id="espn:1", team_id=PHI, player_id=10 + i, v3_min=30) for i in range(5)]
    pd.DataFrame(proj).to_csv(rec / "shadow_projections.csv", index=False)
    pd.DataFrame([dict(game_id="espn:1", home_team_id=ATL, away_team_id=PHI, start_utc=START)]).to_csv(rec / "fixtures.csv", index=False)
    pd.DataFrame([dict(player_id=p, team_id=ATL, status="out") for p in morning_out], columns=["player_id", "team_id", "status"]).to_csv(
        mor / "status_pre_jogo.csv", index=False)
    inj = tmp / "inj" / D
    inj.mkdir(parents=True)
    rows = [dict(report_time_et=f"{D} 17:30", game_date="12/04/2026", team_id=ATL, player=n, player_id=pid, status=s, reason="x")
            for pid, n, s in inj_rows]
    pd.DataFrame(rows, columns=["report_time_et", "game_date", "team_id", "player", "player_id", "status", "reason"]).to_csv(
        inj / "injury_report_2026-12-04_0530PM.csv", index=False)
    dd = tmp / "reports" / D
    dd.mkdir(parents=True)
    base = dict(mode="T60", target_date=D, generated_at_utc="2026-12-04T22:00:00+00:00", game_id="espn:1", game="PHI@ATL", tip="21h00",
                start_utc=START, team="ATL", chance=0.6, odd_min=1.6, klass="x", best=True)
    pd.DataFrame([dict(base, player_id=1, player="Jalen Johnson", metric="ast", side="Over", line=6.5),
                  dict(base, player_id=6, player="Reserva Seis", metric="pts", side="Over", line=12.5),
                  dict(base, player_id=7, player="Banco Sete", metric="reb", side="Under", line=3.5)]).to_csv(
        dd / f"BDH_{D}_T60_SELECOES_20261204T220000Z.csv", index=False)
    pd.DataFrame([dict(base, mode="PRELIMINAR", player_id=2, team_id=ATL, player="Dyson Daniels", metric="reb", side="Over", line=6.5,
                       escopo="multipla", multi_id="M1")]).to_csv(dd / f"BDH_{D}_PRELIMINAR_MULTIPLA_20261204T103300Z.csv", index=False)
    lf = tmp / "lineups.json"
    lf.write_text(json.dumps(_raw(lineup_status, inativos)))
    page = dd / f"BDH_{D}_T60_ENXUTO_20261204T220500Z.html"
    page.write_text('<html><div class="wrap"><p>sel</p></div><div id="gpanes"></div></html>')
    z = types.SimpleNamespace(day_dir=str(dd), mode="T60", rec_dir=str(rec), injury_dir=str(tmp / "inj"), morning_rec=str(mor), players=None,
                              page=str(page), lineups_file=str(lf))
    return z, dd, page


def _rows(dd):
    f = sorted(dd.glob("BDH_*_DISPONIBILIDADE_*.csv"))[-1]
    return pd.read_csv(f).set_index(["origem", "player_id"])


def test_parse_lineups_confirmed_and_inactive():
    t = DP.times_escalacao(_raw("Confirmed", inativos=(6,)))
    assert t[ATL]["status"] == "Confirmed"
    assert set(t[ATL]["titulares"]) == {1, 2, 3, 4, 5}
    assert t[ATL]["inativos"] == {6}
    assert DP.times_escalacao(dict(ok=False, dados=None)) == {}


def test_coletar_registers_failure_without_inventing():
    calls = []

    def get(u):
        calls.append(u)
        return types.SimpleNamespace(status_code=403, content=b"", json=lambda: {})
    r = DP.coletar(D, NOW, get=get)
    assert r["ok"] is False and r["dados"] is None and "403" in r["erro"]
    assert calls[0].endswith("00_daily_lineups_20261204.json") and len(calls) == DP.CFG["tentativas"]


def test_marcar_levels():
    assert DP.marcar("out", "sem escalação", 30, [])[0] == "retirar"
    assert DP.marcar("inativo", "sem escalação", 30, [])[0] == "retirar"
    assert DP.marcar("questionable", "titular esperado", 30, [])[0] == "rebaixar"
    assert DP.marcar("sem_aviso", "fora do quinteto confirmado", 30, [])[0] == "atenção"   # pode ser sexto homem: só atenção
    assert DP.marcar("sem_aviso", "titular confirmado", 30, [("X", "fora", True)])[0] == "atenção"
    assert DP.marcar("sem_aviso", "titular confirmado", 30, []) == ("ok", [])


def test_pre_marks_selections_and_multiple_and_injects_block(tmp_path):
    # colega 3 (Okongwu) virou dúvida depois da manhã; 6 inativo na escalação confirmada
    z, dd, page = _day(tmp_path, "Confirmed", inativos=(6,), inj_rows=[(3, "Okongwu, Onyeka", "Questionable")])
    out = DP.cmd_pre(z, now=NOW)
    assert out["escalacao"] == "ok" and out["confirmados"] == 2
    r = _rows(dd)
    assert r.loc[("selecao", 6), "nivel"] == "retirar"            # inativo confirmado
    assert r.loc[("selecao", 1), "nivel"] == "atenção"            # colega em dúvida
    assert "Onyeka Okongwu: dúvida (novo desde a manhã)" in r.loc[("selecao", 1), "motivos"]
    assert bool(r.loc[("selecao", 1), "novo_desde_manha"])
    assert r.loc[("multipla", 2), "nivel"] == "atenção"           # perna da múltipla também é marcada
    assert r.loc[("selecao", 7), "nivel"] == "atenção"            # V3 12 min não é colega importante, mas colega 3 está em dúvida
    html = page.read_text()
    assert "id='disponibilidade'" in html and html.index("id='disponibilidade'") < html.index('id="gpanes"')
    DP.cmd_pre(z, now=NOW)                                        # reexecução substitui o bloco, não duplica
    assert page.read_text().count("id='disponibilidade'") == 1


def test_pre_without_lineups_falls_back_to_injury_report(tmp_path):
    z, dd, page = _day(tmp_path, inj_rows=[(1, "Johnson, Jalen", "Out")], morning_out=(1,))
    Path(z.lineups_file).write_text(json.dumps(dict(ok=False, erro="HTTP 403", dados=None, coletado_utc="x")))
    out = DP.cmd_pre(z, now=NOW)
    assert out["escalacao"].startswith("falhou")
    r = _rows(dd)
    assert r.loc[("selecao", 1), "nivel"] == "retirar"
    assert not bool(r.loc[("selecao", 1), "novo_desde_manha"])    # já estava fora na manhã
    assert r.loc[("selecao", 1), "quinteto"] == "sem escalação"
    assert "indisponíveis nesta execução" in page.read_text()


def test_started_games_are_skipped(tmp_path):
    z, dd, _ = _day(tmp_path)
    out = DP.cmd_pre(z, now=datetime(2026, 12, 5, 0, 5, tzinfo=timezone.utc))
    assert out["itens"] == 0


def test_audit_uses_last_pre_tip_mark_and_ledger_once(tmp_path):
    z, dd, _ = _day(tmp_path, "Confirmed", inativos=(6,))
    DP.cmd_pre(z, now=NOW)
    # marcação gravada depois do início não vale
    late = sorted(dd.glob("BDH_*_DISPONIBILIDADE_*.csv"))[-1]
    x = pd.read_csv(late)
    x["gerado_utc"] = "2026-12-05T00:10:00+00:00"
    x["nivel"] = "ok"
    x.to_csv(dd / f"BDH_{D}_T15_DISPONIBILIDADE_20261205T001000Z.csv", index=False)
    act = pd.DataFrame(dict(player_id=[1, 2, 7], minutes_numeric=[34, 30, 10], ast=[8, 2, 1], reb=[5, 8, 2], pts=[20, 10, 4], fg3m=[1, 0, 0]))
    X = DP.audit(tmp_path, D, act)
    m = X["dia"].set_index(["origem", "player_id"])
    assert m.loc[("selecao", 6), "nivel"] == "retirar" and m.loc[("selecao", 6), "resultado"] == "não jogou"
    assert m.loc[("selecao", 1), "resultado"] == "bateu"
    assert m.loc[("multipla", 2), "resultado"] == "bateu"
    lf = tmp_path.joinpath(*DP.LEDGER)
    n = len(pd.read_csv(lf))
    DP.audit(tmp_path, D, act)                                     # segunda auditoria do mesmo dia não duplica
    assert len(pd.read_csv(lf)) == n == 4
    h = DP.audit_html(X, D)
    assert "1 <small>(1 marcados antes)</small>" in h
    assert "Agente de disponibilidade" in DP.audit_html(None, D)
