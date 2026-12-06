import base64, gzip, json
from ops.ui import lean


def _itf(R):
    b = base64.b64encode(gzip.compress(json.dumps(R).encode())).decode()
    return f'<script type="application/json" id="bdh-data" data-enc="gzip">{b}</script>'


R = {"meta": {"date_br": "02/12/2026", "generated_time": "14h44", "kind": "Manhã"},
     "search": [{"n": "A B", "t": "MEM", "o": "DET", "g": "MEM @ DET", "h": "21h00", "st": "", "mn": 28,
                 "m": {"pts": {"v3": 20.8, "med": 21, "p10": 11, "p90": 32, "lad": [[24.5, 0.34]]}}}],
     "games": [{"id": "mem-det", "away": "MEM", "home": "DET", "tip": "21h00", "head": {"h2h": ["x"]},
                "picks": [{"name": "A B", "team": "MEM", "opp": "DET", "side": "Under", "line": 24.5, "metric": "pts",
                           "odd": "1,52", "prob": 66, "proj_v3": 20.8, "v71_med_round": 21, "min_exp": 28,
                           "l10": [{"v": 21, "o": "OKC", "hit": True}], "h2h": [], "why": ["a", "b", "c", "d"]}]}]}
EV = {"items": [{"player": "A B", "metric": "pts",
                 "defense": {"layers": [{"lab": "Concessão coletiva (pts)", "rank": "4º que menos cede"}]},
                 "similar": {"n": 2, "mean": 19.0, "hits": 1, "rows": [{"d": "06/11", "o": "CLE", "v": 18}]}}]}


def test_lean_passes_engine_numbers_unchanged():
    d = lean.build_data(lean.read_interface(_itf(R)), EV, "f.html")
    p = d["games"][0]["picks"][0]
    assert (p["v3"], p["med"], p["prob"], p["odd"], p["line"]) == (20.8, 21, 66, "1,52", 24.5)
    assert p["rank"] == [["Concessão coletiva", "4º que menos cede"]]
    assert p["sim"]["n"] == 2 and len(p["why"]) == 3
    assert d["search"] == R["search"]


def test_lean_render_without_evidence_and_escapes_script():
    R2 = json.loads(json.dumps(R)); R2["games"][0]["head"]["h2h"] = ["</script><b>"]
    html = lean.render(lean.build_data(lean.read_interface(_itf(R2)), None, "f.html"))
    assert "__DATA__" not in html and "</script><b>" not in html


def test_status_layer_flags_bulletin_change_and_adjusted_minutes(tmp_path):
    import pandas as pd
    cur, mor = tmp_path / "cur", tmp_path / "mor"
    for d, st, cm in ((cur, "out", 20.0), (mor, None, 28.0)):
        d.mkdir()
        rows = [dict(player_id=2, team_id=9, status=st)] if st else []
        pd.DataFrame(rows, columns=["player_id", "team_id", "status"]).to_csv(d / "status_pre_jogo.csv", index=False)
        pd.DataFrame([dict(player_id=1, team_id=9, cond_min=cm, cond_pts=20.0, cond_reb=5.0, cond_ast=3.0, cond_fg3m=1.0)]).to_csv(
            d / "shadow_projections.csv", index=False)
    search = [{"n": "A B", "t": "MEM"}, {"n": "C D", "t": "MEM"}]
    ch = lean.status_layer(search, cur, mor, {1: "A B", 2: "C D"})
    assert ch == [dict(n="C D", t="MEM", g=None, de="available", para="out")]
    a, c = search
    assert a["s"] == "available" and a["a"][0] == 20.0 and a["a0"][0] == 28.0
    assert c["s"] == "out" and "a" not in c


def test_status_layer_without_records_changes_nothing():
    search = [{"n": "A B"}]
    assert lean.status_layer(search, None, None, {1: "A B"}) == [] and search == [{"n": "A B"}]


def test_merge_keeps_all_games_and_marks_started():
    def ed(kind, gen, ids):
        games = [dict(id=i, away=i[:3].upper(), home=i[4:].upper(), tip=t, head={}, picks=[]) for i, t in ids]
        search = [dict(n=f"P {i}", g=f"{i[:3].upper()} @ {i[4:].upper()}") for i, _ in ids]
        return dict(games=games, search=search, meta=dict(kind=kind, gen=gen, date="02/12/2026"), file="f", changes=[])
    morning = ed("Manhã", "07h30", [("mem-det", "21h00"), ("min-lac", "00h30")])
    t60 = ed("T-60", "20h00", [("mem-det", "21h00")])
    late = ed("T-60", "23h30", [("min-lac", "00h30")])
    d = lean.merge_editions([("20261202T103000Z", morning), ("20261202T230000Z", t60), ("20261203T023000Z", late)], "2026-12-02")
    g = {x["id"]: x for x in d["games"]}
    assert list(g) == ["mem-det", "min-lac"]          # ordem pelo início; nenhum jogo some
    assert g["mem-det"]["started"] and g["mem-det"]["ed"] == "T-60 · 20h00"
    assert not g["min-lac"]["started"] and g["min-lac"]["ed"] == "T-60 · 23h30"
    assert [x["n"] for x in d["search"]] == ["P mem-det", "P min-lac"]
    assert d["meta"]["gen"] == "23h30"


def test_late_preliminar_does_not_replace_pre_tip_edition():
    def ed(kind, gen, f, ids):
        games = [dict(id=i, away=i[:3].upper(), home=i[4:].upper(), tip="22h00", head={}, picks=[]) for i in ids]
        return dict(games=games, search=[], meta=dict(kind=kind, gen=gen, date="03/12/2026"), file=f, changes=[])
    t60 = ed("T-60", "20h26", "BDH_2026-12-03_T60_INTERFACE_x.html", ["cle-chi"])
    pre = ed("Manhã · prévia", "20h42", "BDH_2026-12-03_PRELIMINAR_INTERFACE_y.html", ["cle-chi", "uta-por"])
    t30 = ed("T-30", "20h46", "BDH_2026-12-03_T30_INTERFACE_z.html", ["was-mia"])
    d = lean.merge_editions([("20261203T232641Z", t60), ("20261203T234208Z", pre), ("20261203T234646Z", t30)], "2026-12-03")
    g = {x["id"]: x["ed"] for x in d["games"]}
    assert g == {"cle-chi": "T-60 · 20h26", "uta-por": "Manhã · prévia · 20h42", "was-mia": "T-30 · 20h46"}


def test_tip_after_midnight_is_next_day():
    assert lean.tip_utc("2026-12-02", "00h30").isoformat() == "2026-12-03T03:30:00+00:00"
    assert lean.tip_utc("2026-12-02", "21h00").isoformat() == "2026-12-03T00:00:00+00:00"


def test_linhas_que_valem_vem_do_selecoes_da_mesma_edicao(tmp_path):
    itf = tmp_path / "BDH_2026-12-04_PRELIMINAR_INTERFACE_20261204T171935Z.html"
    itf.write_text(_itf(R))
    (tmp_path / "BDH_2026-12-04_PRELIMINAR_SELECOES_20261204T171935Z.csv").write_text(
        "player,metric,side,line,chance,odd_min,best\nA B,pts,Under,24.5,0.66,1.52,True\nA B,pts,Under,23.5,0.58,1.72,False\n"
        "C D,reb,Over,7.5,0.57,1.75,True\n")
    sp = lean.selecoes_path(itf)
    assert sp and sp.name.endswith("_SELECOES_20261204T171935Z.csv")
    d = lean.build_data(lean.read_interface(itf.read_text()), None, itf.name, lines=lean.selection_lines(sp))
    p = d["games"][0]["picks"][0]
    assert p["ln"] == [[23.5, 58.0, 1.72, False], [24.5, 66.0, 1.52, True]]
    assert (p["prob"], p["odd"], p["line"]) == (66, "1,52", 24.5)          # números do motor sem alteração


def test_sem_selecoes_a_leitura_fica_so_com_a_melhor_linha(tmp_path):
    assert lean.selection_lines(None) == {} and lean.selecoes_path(tmp_path / "x_INTERFACE_1.html") is None
    d = lean.build_data(lean.read_interface(_itf(R)), None, "f.html")
    assert d["games"][0]["picks"][0]["ln"] == []


def test_parse_audit_without_kpis():
    from ops.ui.legacy_parse import parse_audit
    html = "<div class='wrap'><h1>Auditoria</h1><div class='mu'>x</div><h2 id='m'>Múltipla da manhã</h2><p>D · não bateu</p></div>"
    out = parse_audit(html)
    assert out["kpis"] == [] and out["band"] == "" and out["sections"][0]["title"] == "Múltipla da manhã"
