"""Boletim de hora em hora para o painel do site (ops/hora.py e hora_job do agendador). Rodar: python -m pytest ops/tests -q"""
import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hora            # noqa: E402
import scheduler as sc  # noqa: E402

NOW = pd.Timestamp("2026-12-17T18:00:00Z")
CSV = """player_id,team_id,status,observed_at,source,matchup,player
1641844,1610612742,out,2026-12-17T17:30:00+00:00,x,DAL@PHI,"Biberovic, Tarik"
203468,1610612737,Questionable,2026-12-17T17:30:00+00:00,x,ATL@DEN,"McCollum, CJ"
abc,1610612737,out,2026-12-17T17:30:00+00:00,x,ATL@DEN,"Sem Id"
1,1610612737,NOT_YET_SUBMITTED,2026-12-17T17:30:00+00:00,x,ATL@DEN,"Outro"
"""
LOG = 'baixando...\n{"date": "2026-12-17", "games_with_pregame_report": 2, "teams_not_submitted": ["BOS"]}\n'


def _hora(tmp_path, csv=CSV, log=LOG, agora=dt.datetime(2026, 12, 17, 18, 0, 5, tzinfo=dt.timezone.utc)):
    (tmp_path / "s.csv").write_text(csv, encoding="utf-8")
    (tmp_path / "s.log").write_text(log, encoding="utf-8")
    return hora.montar(tmp_path / "s.csv", tmp_path / "s.log", "2026-12-17", agora=agora)


def test_montar_guarda_so_status_validos_com_id(tmp_path):
    h = _hora(tmp_path)
    assert h["formato"] == "bdh-hora/1" and h["target"] == "2026-12-17"
    assert [(j["pid"], j["status"]) for j in h["jogadores"]] == [(203468, "questionable"), (1641844, "out")]
    assert h["boletim_utc"] == "2026-12-17T17:30:00+00:00"
    assert h["times_sem_boletim"] == ["BOS"] and h["jogos_com_boletim"] == 2
    assert hora.nome_arquivo(h) == "BDH_2026-12-17_HORA_STATUS_20261217T180005Z.json"


def test_montar_sem_resumo_legivel(tmp_path):
    h = _hora(tmp_path, log="falhou")
    assert h["times_sem_boletim"] == [] and h["jogos_com_boletim"] is None and len(h["jogadores"]) == 2


def test_mesmo_boletim_ignora_hora_da_coleta(tmp_path):
    a = _hora(tmp_path)
    b = _hora(tmp_path, agora=dt.datetime(2026, 12, 17, 19, 0, tzinfo=dt.timezone.utc))
    assert hora.mesmo_boletim(a, b)
    c = _hora(tmp_path, csv=CSV.replace("Questionable", "Out"))
    assert not hora.mesmo_boletim(a, c)


def test_gravar_pula_boletim_vazio(tmp_path, monkeypatch):
    h = _hora(tmp_path, csv=CSV.splitlines()[0] + "\n", log="{}")
    (tmp_path / "h.json").write_text(json.dumps(h))
    monkeypatch.setattr(hora, "_gh", lambda *a, **k: (_ for _ in ()).throw(AssertionError("não deveria chamar a API")))
    assert hora.gravar(tmp_path / "h.json", "dono") is None


def _fx(start="2026-12-18T00:00:00Z", state="pre"):
    return pd.DataFrame([["espn:1", start, state, "A@B"]], columns=["game_id", "start_utc", "state", "matchup"])


def _manha(tmp_path):
    d = tmp_path / "reports" / "2026-12-17"
    d.mkdir(parents=True)
    (d / "BDH_2026-12-17_PRELIMINAR_INDICE_20261217T104000Z.html").write_text("x")


def test_hora_job_so_depois_da_manha_e_antes_do_ultimo_jogo(tmp_path):
    sla = tmp_path / "sla.csv"
    assert sc.hora_job(_fx(), tmp_path, "2026-12-17", NOW, sla) is None          # sem edição da manhã
    _manha(tmp_path)
    j = sc.hora_job(_fx(), tmp_path, "2026-12-17", NOW, sla)
    assert j["mode"] == "HORA" and j["game_id"] == "hora" and j["status"] == "DISPATCHED"
    assert sc.hora_job(_fx("2026-12-17T17:00:00Z"), tmp_path, "2026-12-17", NOW, sla) is None   # todos já começaram
    assert sc.hora_job(_fx(state="in"), tmp_path, "2026-12-17", NOW, sla) is None


def test_hora_job_no_maximo_uma_vez_a_cada_55_min(tmp_path):
    _manha(tmp_path)
    sla = tmp_path / "sla.csv"
    pd.DataFrame([dict(game_id="hora", matchup="m", mode="HORA", due_utc="x", status="DISPATCHED",
                       checked_at_utc="2026-12-17T17:20:00+00:00")]).to_csv(sla, index=False)
    assert sc.hora_job(_fx(), tmp_path, "2026-12-17", NOW, sla) is None            # 40 min atrás
    assert sc.hora_job(_fx(), tmp_path, "2026-12-17", NOW + pd.Timedelta(minutes=16), sla) is not None   # 56 min


def test_hora_fica_fora_da_fila_de_relatorios(tmp_path, monkeypatch):
    """HORA nunca vai para jobs.json: o laço da main manda tudo de jobs.json para bdh-game-reports.yml."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    assert sc.dispatch_hora() is False
