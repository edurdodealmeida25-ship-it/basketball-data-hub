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
    assert [j["mode"] for j in jobs if j["mode"] != "PRELIMINAR"].count("T60") == 1   # T-60 perdido também sai (atrasado)
    assert sum(s["status"] == "DISPATCHED" for s in sla) == 2


def test_no_duplicate_when_already_published(tmp_path):
    d = tmp_path / "reports" / "2026-11-30"; d.mkdir(parents=True)
    (d / "BDH_2026-11-30_A-B_espn1_T30_20261130T222000Z.html").write_text("x")
    (d / "BDH_2026-11-30_A-B_espn1_T60_20261130T213000Z.html").write_text("x")
    (d / "BDH_2026-11-30_PRELIMINAR_INDICE_x.html").write_text("x")
    jobs, _ = sc.plan(fx([["espn:1", "2026-11-30T23:00:00Z", "pre", "A@B"]]), tmp_path, "2026-11-30", NOW)
    assert jobs == []


def test_late_scheduler_still_generates_but_marks_late(tmp_path):
    jobs, sla = sc.plan(fx([["espn:1", "2026-11-30T22:45:00Z", "pre", "A@B"]]), tmp_path, "2026-11-30", NOW)
    assert any(j["mode"] == "T30" for j in jobs)
    assert any(s["status"] == "DISPATCHED_LATE" for s in sla)


def test_t60_t30_t15_windows_and_morning_report(tmp_path):
    f = fx([["espn:1", "2026-12-01T00:00:00Z", "pre", "A@B"]])
    mode_at = lambda t: [j["mode"] for j in sc.plan(f, tmp_path, "2026-11-30", pd.Timestamp(t))[0] if j["mode"] != "PRELIMINAR"]
    assert mode_at("2026-11-30T22:25:00Z") == ["T60"]      # T-95
    assert mode_at("2026-11-30T23:00:00Z") == ["T60"]      # T-60 perdido: ainda gera, atrasado
    d = tmp_path / "reports" / "2026-11-30"; d.mkdir(parents=True)
    (d / "BDH_2026-11-30_A-B_espn1_T60_x.html").write_text("x")
    assert mode_at("2026-11-30T23:20:00Z") == ["T30"]      # T-40
    (d / "BDH_2026-11-30_A-B_espn1_T30_x.html").write_text("x")
    assert mode_at("2026-11-30T23:42:00Z") == ["T15"]      # T-18
    jobs, _ = sc.plan(f, tmp_path / "x", "2026-11-30", pd.Timestamp("2026-11-30T10:00:00Z"))   # 07h00 Brasília: ainda não
    assert jobs == []
    jobs, _ = sc.plan(f, tmp_path / "x", "2026-11-30", pd.Timestamp("2026-11-30T10:35:00Z"))   # 07h35 Brasília: relatório da manhã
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


def test_inflight_dispatch_is_not_repeated_by_the_loop(tmp_path):
    f = fx([["espn:1", "2026-11-30T22:45:00Z", "pre", "A@B"]])
    modes = lambda jobs: sorted(j["mode"] for j in jobs if j["mode"] != "PRELIMINAR")
    now = pd.Timestamp("2026-11-30T22:10:00Z")   # T-35: T-30 na janela, T-60 atrasado
    jobs, sla = sc.plan(f, tmp_path, "2026-11-30", now)
    assert modes(jobs) == ["T30", "T60"]
    p = tmp_path / "sla.csv"
    pd.DataFrame(sla).assign(checked_at_utc=now.isoformat()).to_csv(p, index=False)
    later = now + pd.Timedelta(minutes=5)          # laço seguinte: geração ainda em curso → não repete
    assert modes(sc.plan(f, tmp_path, "2026-11-30", later, sc.inflight_from(str(p), later))[0]) == []
    much_later = now + pd.Timedelta(minutes=16)    # 15 min sem relatório publicado → tenta de novo
    assert "T30" in modes(sc.plan(f, tmp_path, "2026-11-30", much_later, sc.inflight_from(str(p), much_later))[0])


def _sel(tmp_path, d):
    p = tmp_path / "reports" / d; p.mkdir(parents=True, exist_ok=True); (p / f"BDH_{d}_T60_SELECOES_x.csv").write_text("a\n")


def _marca(tmp_path, d, status, n=1):
    import pendentes as PE
    for i in range(n):
        PE.mark(tmp_path, d, status, f"run{i}")


def test_dia_sem_jogos_dispara_so_a_auditoria_pendente(tmp_path):
    now = pd.Timestamp("2026-12-10T10:40:00Z")   # 07h40 em Brasília
    _sel(tmp_path, "2026-12-08")
    jobs, sla = sc.plan(fx([]), tmp_path, "2026-12-10", now)
    assert jobs == [dict(mode="PRELIMINAR", window_min=0)] and sla[0]["game_id"] == "auditoria" and "2026-12-08" in sla[0]["matchup"]
    # em andamento: não dispara de novo
    assert sc.plan(fx([]), tmp_path, "2026-12-10", now, frozenset({("auditoria", "PRELIMINAR")}))[0] == []
    # marcador existente NÃO significa concluída: uma tentativa incompleta ainda pendente dispara de novo
    _marca(tmp_path, "2026-12-10", "iniciada"); _marca(tmp_path, "2026-12-10", "fim")
    import pendentes as PE
    m = pd.read_csv(PE.marker_path(tmp_path, "2026-12-10"))
    assert list(m.status) == ["iniciada", "incompleta"]
    assert sc.plan(fx([]), tmp_path, "2026-12-10", now)[0] == [dict(mode="PRELIMINAR", window_min=0)]
    # limite de tentativas por dia
    _marca(tmp_path, "2026-12-10", "iniciada", n=2)
    assert PE.attempts(tmp_path, "2026-12-10") == 3
    assert sc.plan(fx([]), tmp_path, "2026-12-10", now)[0] == []


def test_selecoes_auditadas_mas_sombra_ou_teses_pendentes_ainda_dispara(tmp_path):
    now = pd.Timestamp("2026-12-10T10:40:00Z")
    d = "2026-12-08"
    _sel(tmp_path, d)
    a = tmp_path / "reports" / "2026-12-09"; a.mkdir(parents=True); (a / f"BDH_2026-12-09_AUDITORIA_{d}_x.html").write_text("x")
    (tmp_path / "reports" / d / f"BDH_{d}_T60_SOMBRA_x.csv").write_text("a\n")
    jobs, sla = sc.plan(fx([]), tmp_path, "2026-12-10", now)
    assert jobs and "sombra" in sla[0]["matchup"] and "selecoes" not in sla[0]["matchup"]
    # sombra conferida; só as teses pendentes → ainda dispara
    (tmp_path / "ops").mkdir(exist_ok=True); (tmp_path / "ops" / "sombra_avaliacao.csv").write_text(f"target_date,x\n{d},1\n")
    i = tmp_path / "intel" / d; i.mkdir(parents=True); (i / "TESES_T60_x.jsonl.gz").write_text("x")
    jobs, sla = sc.plan(fx([]), tmp_path, "2026-12-10", now)
    assert jobs and "intel" in sla[0]["matchup"]
    # teses auditadas → nada pendente → não dispara; o fim da manhã grava "concluida"
    (i / "AUDITORIA_x.json").write_text("{}")
    assert sc.plan(fx([]), tmp_path, "2026-12-10", now)[0] == []
    import pendentes as PE
    assert PE.mark(tmp_path, "2026-12-10", "fim", "r")[0] == "concluida"


def test_dia_sem_jogos_e_nada_pendente_nao_dispara(tmp_path):
    now = pd.Timestamp("2026-12-10T10:40:00Z")
    _sel(tmp_path, "2026-12-08")
    a = tmp_path / "reports" / "2026-12-09"; a.mkdir(parents=True); (a / "BDH_2026-12-09_AUDITORIA_2026-12-08_x.html").write_text("x")
    assert sc.plan(fx([]), tmp_path, "2026-12-10", now)[0] == []
    _sel(tmp_path, "2026-12-07")   # pendente, mas antes das 07h30 não dispara
    assert sc.plan(fx([]), tmp_path, "2026-12-10", pd.Timestamp("2026-12-10T09:00:00Z"))[0] == []
