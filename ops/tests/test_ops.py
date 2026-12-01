"""Testes da camada operacional (agendador e relatório). Rodar: python -m pytest ops/tests -q"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import report_game as rg   # noqa: E402
import scheduler as sc     # noqa: E402

NOW = pd.Timestamp("2026-11-30T22:30:00Z")


def fx(rows):
    return pd.DataFrame(rows, columns=["game_id", "start_utc", "state", "matchup"])


def test_started_game_never_gets_pregame_job(tmp_path):
    jobs, sla = sc.plan(fx([["espn:1", "2026-11-30T22:00:00Z", "in", "A@B"]]), tmp_path, "2026-11-30", NOW)
    assert not [j for j in jobs if j["mode"] != "PRELIMINAR"]
    assert {s["status"] for s in sla} == {"MISSED_GAME_STARTED"}


def test_t30_dispatched_inside_window_and_simultaneous_games_together(tmp_path):
    f = fx([["espn:1", "2026-11-30T23:05:00Z", "pre", "A@B"], ["espn:2", "2026-11-30T23:05:00Z", "pre", "C@D"]])
    jobs, sla = sc.plan(f, tmp_path, "2026-11-30", NOW)
    t30 = [j for j in jobs if j["mode"] == "T30"]
    assert len(t30) == 1 and t30[0]["window_min"] >= 35
    assert sum(s["status"] == "DISPATCHED" for s in sla) == 2


def test_no_duplicate_when_already_published(tmp_path):
    d = tmp_path / "reports" / "2026-11-30"; d.mkdir(parents=True)
    (d / "BDH_2026-11-30_A-B_espn1_T30_20261130T222000Z.html").write_text("x")
    (d / "BDH_2026-11-30_PRELIMINAR_INDICE_x.html").write_text("x")
    jobs, _ = sc.plan(fx([["espn:1", "2026-11-30T23:00:00Z", "pre", "A@B"]]), tmp_path, "2026-11-30", NOW)
    assert jobs == []


def test_late_scheduler_still_generates_but_marks_late(tmp_path):
    jobs, sla = sc.plan(fx([["espn:1", "2026-11-30T22:45:00Z", "pre", "A@B"]]), tmp_path, "2026-11-30", NOW)
    assert any(j["mode"] == "T30" for j in jobs)
    assert any(s["status"] == "DISPATCHED_LATE" for s in sla)


def test_no_t60_or_t15_jobs_anymore_and_morning_report(tmp_path):
    f = fx([["espn:1", "2026-12-01T00:00:00Z", "pre", "A@B"]])
    jobs, _ = sc.plan(f, tmp_path, "2026-11-30", pd.Timestamp("2026-11-30T23:00:00Z"))   # T-60: nada além da manhã
    assert [j["mode"] for j in jobs] == ["PRELIMINAR"]
    jobs, _ = sc.plan(f, tmp_path, "2026-11-30", pd.Timestamp("2026-11-30T11:30:00Z"))   # 08h30 Brasília: cedo demais
    assert jobs == []
    jobs, _ = sc.plan(f, tmp_path, "2026-11-30", pd.Timestamp("2026-11-30T12:05:00Z"))   # 09h05 Brasília: manhã
    assert [j["mode"] for j in jobs] == ["PRELIMINAR"]


def test_convergence_requires_player_volume():
    team_only = {"Adversário": (1, ""), "Histórico comparável": (1, ""), "Contexto": (1, ""), "Volume": (0, "")}
    assert rg.verdict(team_only)[0] == "sem conclusão robusta"
    full = {"Volume": (1, ""), "Adversário": (1, ""), "Histórico comparável": (1, ""), "Disponibilidade": (0, "")}
    assert rg.verdict(full)[0] == "convergência de alta"
    conflict = {"Volume": (-1, ""), "Eficiência": (1, "")}
    assert rg.verdict(conflict)[0] == "sinais em conflito"


def test_doubtful_status_is_negative_availability_evidence():
    ps = dict(min=30, tsa_pm=20, pm_reb=8, pm_ast=5, pm_fg3a=6, ts=0.58, fg3m=2, fg3a=6, pts=20, reb=6, ast=4)
    ev = rg.evidence(ps, dict(ps, n=5), None, "pts", None, None, "questionable", False)
    assert ev["Disponibilidade"][0] == -1
    ev = rg.evidence(ps, dict(ps, n=5), None, "pts", None, None, "unverified", False)
    assert ev["Disponibilidade"][0] == 0   # ausência no boletim não confirma disponibilidade, mas também não é sinal
