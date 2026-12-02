"""Testes da rotina manhã + T-30 (ops/routine.py)."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import routine as R   # noqa: E402

SEL_COLS = ["mode", "target_date", "generated_at_utc", "game_id", "game", "tip", "start_utc", "player_id", "player", "team",
            "metric", "side", "line", "chance", "odd_min", "klass", "best"]
PAGE_UNUSED = ("<nav class='tabs' id='tabs'><button data-t='resumo'>Resumo</button><!--BDH:TABS_END--></nav>"
        "<section class='tab' id='resumo'>R</section><!--BDH:SECTIONS_END--><footer></footer>")


def sel(mode, gen, rows):
    return pd.DataFrame([[mode, "2026-11-30", gen, "espn:1", "A@B", "21h00", "2026-12-01T00:00:00Z", *r] for r in rows], columns=SEL_COLS)


def test_final_selection_is_last_pre_tip_edition_and_grading(tmp_path):
    d = tmp_path / "reports" / "2026-11-30"; d.mkdir(parents=True)
    sel("PRELIMINAR", "2026-11-30T15:00:00Z", [[1, "P1", "A", "pts", "Over", 9.5, 0.6, 1.67, "x", True]]).to_csv(d / "BDH_2026-11-30_PRELIMINAR_SELECOES_20261130T150000Z.csv", index=False)
    sel("T30", "2026-11-30T23:30:00Z", [[2, "P2", "A", "reb", "Under", 6.5, 0.6, 1.67, "x", True],
                                        [3, "P3", "B", "pts", "Over", 20.5, 0.6, 1.67, "x", True],
                                        [4, "P4", "B", "ast", "Over", 4.5, 0.6, 1.67, "x", True],
                                        [2, "P2", "A", "reb", "Under", 7.5, 0.5, 2.0, "x", False]]).to_csv(d / "BDH_2026-11-30_T30_SELECOES_20261130T233000Z.csv", index=False)
    # edição gerada depois do início não vale
    sel("T30", "2026-12-01T00:10:00Z", [[9, "P9", "A", "pts", "Over", 1.5, 0.9, 1.1, "x", True]]).to_csv(d / "BDH_2026-11-30_T30_SELECOES_20261201T001000Z.csv", index=False)
    s = R.final_selections(d)
    assert sorted(s.player_id) == [2, 3, 4]
    act = pd.DataFrame(dict(player_id=[2, 3], game_date=["2026-11-30"] * 2, minutes_numeric=[30, 0], pts=[10, 0], reb=[5, 0], ast=[1, 0], fg3m=[0, 0]))
    g = R.grade(s, R.actuals(act, "2026-11-30")).set_index("player_id")
    assert g.loc[2, "resultado"] == "bateu"          # 5 rebotes < 6,5
    assert g.loc[3, "resultado"] == "não jogou"      # 0 minutos
    assert g.loc[4, "resultado"] == "não jogou"      # fora da base
    body, head = R.como_foi_html(g.reset_index(), "2026-11-30", None)
    assert "1 de 1" in head


def test_como_foi_writes_ledger_once_and_separate_audit_page(tmp_path):
    d = tmp_path / "reports" / "2026-11-30"; d.mkdir(parents=True)
    sel("T30", "2026-11-30T23:30:00Z", [[2, "P2", "A", "reb", "Under", 6.5, 0.6, 1.67, "x", True]]).to_csv(d / "BDH_2026-11-30_T30_SELECOES_20261130T233000Z.csv", index=False)
    (tmp_path / "audits").mkdir()
    (tmp_path / "audits" / "2026-11-30.json").write_text(json.dumps(dict(status="ok", projetados=10, nao_jogaram=2, taxa_dnp=0.2, dnp_marcados_fora=1, dnp_sem_aviso=1, livro=dict(n=8, rodadas=1, minimo_para_decidir=3000))))
    t = tmp_path / "reports" / "2026-12-01"; t.mkdir(parents=True)
    pq = tmp_path / "p.parquet"
    pd.DataFrame(dict(player_id=[2], game_date=["2026-11-30"], minutes_numeric=[30], pts=[10], reb=[8], ast=[1], fg3m=[0])).to_parquet(pq)
    args = type("Z", (), dict(records=str(tmp_path), players=str(pq), target="2026-12-01", day=None, max_age_min=30))
    R.cmd_como_foi(args)
    R.cmd_como_foi(args)
    led = pd.read_csv(tmp_path / "ops" / "selecoes_resultado.csv")
    assert len(led) == 1 and led.resultado.iloc[0] == "não bateu"
    pages = sorted(t.glob("BDH_2026-12-01_AUDITORIA_2026-11-30_*.html"))
    assert pages and "0 de 1" in pages[-1].read_text() and "2 dos 10" in pages[-1].read_text()
    assert not list(t.glob("*CONFRONTO*"))   # a projeção do dia não é tocada


def _rec(root, name, status, proj):
    d = root / "prospective" / "2026-12-01" / name; d.mkdir(parents=True)
    pd.DataFrame(status, columns=["player_id", "team_id", "status", "player"]).to_csv(d / "status_pre_jogo.csv", index=False)
    pd.DataFrame(proj).to_csv(d / "shadow_projections.csv", index=False)
    return d


def _proj(cmin, cpts):
    base = dict(player_id=[10, 11], team_id=[100, 100], v3_min=[30, 25], valid_projection=[True, True],
                v3_pts=[20, 10], v3_reb=[5, 4], v3_ast=[3, 2], v3_fg3m=[2, 1])
    return dict(base, cond_min=cmin, cond_pts=cpts, cond_reb=[5, 4], cond_ast=[3, 2], cond_fg3m=[2, 1])


def test_adjust_shows_status_change_and_conditional_projection(tmp_path):
    mor = _rec(tmp_path, "20261201T120000Z", [[99, 100, "questionable", "Star, Big"]], _proj([30, 25], [20, 10]))
    cur = _rec(tmp_path, "20261201T233000Z", [[99, 100, "out", "Star, Big"]], _proj([33, 28], [23, 12]))
    rep = tmp_path / "reports" / "2026-12-01"; rep.mkdir(parents=True)
    (rep / "BDH_2026-12-01_PRELIMINAR_MANIFEST_20261201T120100Z.json").write_text(json.dumps(dict(rec_dir="records/prospective/2026-12-01/20261201T120000Z")))
    assert R.morning_rec(tmp_path, "2026-12-01", cur) == mor
    block, nch, nrows = R.adjust_block(cur, mor, {10: "Ten Guy"}, {100: "AAA"}, {10})
    assert nch == 1 and nrows == 2
    assert "Big Star" in block and "dúvida" in block and "fora" in block and "Ten Guy ⭐" in block and "<b>23,0</b>" in block


def test_adjust_without_changes_says_morning_still_valid(tmp_path):
    mor = _rec(tmp_path, "20261201T120000Z", [[99, 100, "out", "Star, Big"]], _proj([30, 25], [20, 10]))
    cur = _rec(tmp_path, "20261201T233000Z", [[99, 100, "out", "Star, Big"]], _proj([30, 25], [20, 10]))
    block, nch, _ = R.adjust_block(cur, mor, {}, {}, set())
    assert nch == 0 and "continuam valendo" in block


def test_sla_three_stages_audited_separately(tmp_path):
    rep = tmp_path / "reports" / "2026-12-01"; rep.mkdir(parents=True)
    man = dict(mode="T60", reports=[dict(game_id="espn:1", matchup="A@B", start_utc="2026-12-02T00:00:00+00:00",
                                         generated_at_utc="2026-12-01T22:30:00+00:00", file="f60.html")])
    (rep / "BDH_2026-12-01_T60_MANIFEST_20261201T223000Z.json").write_text(json.dumps(man))
    ops = tmp_path / "ops" / "2026-12-01"; ops.mkdir(parents=True)
    (ops / "publicacoes.csv").write_text("file,mode,run_id,published_utc\nf60.html,T60,1,2026-12-01T22:33:00Z\n")
    (ops / "entregas_chat.csv").write_text("game_id,mode,delivered_utc\nespn:1,T60,2026-12-01T23:05:00Z\n")
    d = R.sla_rows(tmp_path, "2026-12-01").iloc[0]
    assert (d.geracao, d.publicacao, d.entrega) == ("no prazo", "no prazo", "atrasado")
    assert d.entrega_min_antes_prazo == -5.0
