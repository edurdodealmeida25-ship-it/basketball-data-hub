"""Testes da evidência estruturada dos destaques (ops/evidence.py), da fonte única na interface v2 (ops/ui/build.py),
do adaptador (números e minutos) e do alinhamento do ritmo (ops/potential.align_pace). Pedido do Eduardo de 01/12, 17h13Z."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ops"))
sys.path.insert(0, str(ROOT))
import evidence as EV   # noqa: E402
import potential as PT   # noqa: E402
from ops.ui import build as UB   # noqa: E402
from ops.ui import legacy_parse as LP   # noqa: E402
from test_potential import TEAMS, _league   # noqa: E402


def _rec(tmp, p, t):
    """Registro mínimo de uma rodada: o último dia da liga sintética vira a data-alvo."""
    day = str(pd.to_datetime(t.game_date).max().date())
    last = t[pd.to_datetime(t.game_date) == pd.Timestamp(day)]
    home = last[last.home].iloc[0]
    h, a = int(home.team_id), int(home.opp_team_id)
    gid = "espn:1"
    rec = tmp / "rec"
    rec.mkdir()
    pd.DataFrame([dict(game_id=gid, home_team_id=h, away_team_id=a, start_utc=f"{day}T23:00:00+00:00")]).to_csv(rec / "fixtures.csv", index=False)
    pid = h * 10
    proj = []
    for tid, oid in ((h, a), (a, h)):
        for j in range(5):
            proj.append(dict(game_id=gid, team_id=tid, player_id=tid * 10 + j, opp_team_id=oid, v3_min=48.0, status=np.nan, target_date=day,
                             **{f"v3_{m}": 10.0 for m in ("pts", "reb", "ast", "fg3m")}, **{f"dec_mean_{m}": 10.4 for m in ("pts", "reb", "ast", "fg3m")},
                             **{f"dec_med_{m}": 10.0 for m in ("pts", "reb", "ast", "fg3m")}, **{f"p10_{m}": 4.0 for m in ("pts", "reb", "ast", "fg3m")},
                             **{f"p90_{m}": 17.0 for m in ("pts", "reb", "ast", "fg3m")}))
    pd.DataFrame(proj).to_csv(rec / "shadow_projections.csv", index=False)
    (rec / "manifest.json").write_text(json.dumps(dict(target_date=day)))
    pd.DataFrame([dict(player_id=a * 10 + 4, team_id=a, status="out", observed_at=f"{day}T17:00:00+00:00",
                       source=f"https://x/Injury-Report_{day}_12_00PM.pdf", matchup="X@Y", player="Doe, John")]).to_csv(rec / "status_pre_jogo.csv", index=False)
    sel = pd.DataFrame([dict(game_id=gid, game="A@H", tip="20h00", start_utc=f"{day}T23:00:00+00:00", player_id=pid, player="Jogador Um", team="H",
                             metric=m, side="Over", line=9.5, chance=0.61, odd_min=1.64, klass="Convergência moderada", strength="moderada",
                             prob_method="binomial_negativa", v3=10.0, v71_mean=10.4, v71_med=10.0, best=True, risks="") for m in ("pts", "reb", "ast", "fg3m")])
    sp = tmp / f"BDH_{day}_T60_SELECOES_20260101T000000Z.csv"
    sel.to_csv(sp, index=False)
    return rec, sp, day, h, a


def test_evidence_end_to_end_uses_only_past_and_has_every_section(tmp_path):
    p, t = _league()
    rec, sp, day, h, a = _rec(tmp_path, p, t)
    fo, doc = EV.run(p, t, rec, sp, None, tmp_path / "out", "T60", names={})
    assert fo.exists() and not doc["failures"] and len(doc["items"]) == 4
    for it in doc["items"]:
        for k in ("refs", "potential", "sustain", "defense", "similar", "availability", "fav", "con", "risks", "unavailable", "conditions", "conclusion", "axes"):
            assert k in it, k
        assert set(it["axes"]) == {"convergence", "structural", "coherence", "data", "risk", "uncertainty"}
        assert it["refs"]["v71_mean"] == 10.4 and it["refs"]["p90"] == 17.0      # fonte única = arquivo de projeções registrado
        assert it["sustain"]["hdr"][1].startswith("Temporada") and len(it["sustain"]["rows"]) >= 5
        assert it["unavailable"] and it["conditions"]
        fams = [x["fam"] for x in it["fav"] + it["con"] + it["neutral"]]
        assert fams.count("defesa") <= 1                                           # defesa conta uma vez só
        # refinamentos de 01/12, 17h46Z
        assert all(x["fam"] != "potencial" for x in it["fav"] + it["con"])          # cadeia nunca confirma a projeção
        assert any("Extrapolação de média, não limite" in c for c in it["conditions"])
        assert not any("pelo menos" in c and "min" in c for c in it["conditions"])
        assert "família" not in it["conclusion"] and "a favor (" not in it["conclusion"]
        assert it["axes"]["data"]["label"].endswith("nas fontes disponíveis")
        assert it["axes"]["convergence"]["label"] == "Destaque secundário" and it["klass"] == "Convergência moderada"   # só exibição muda
        assert [r[0] for r in it["synthesis"]] == ["Tendência individual", "Volume", "Minutos", "Concessão", "Potencial coletivo",
                                                  "Histórico comparável", "Coerência matemática", "Disponibilidade", "Conclusão"]
        assert "estrutural" not in it["sustain"]["structural"]["label"]
        if it["similar"] and it["similar"].get("n") and it["similar"]["n"] <= 4:
            assert it["similar"]["insufficient"] and all(x["fam"] != "semelhantes" for x in it["fav"] + it["con"])
    assert doc["bulletin"]["time"] == "14h00"                                      # 12:00 PM ET = 14h00 em Brasília
    # o mesmo arquivo nunca é sobrescrito
    try:
        EV.run(p, t, rec, sp, None, tmp_path / "out", "T60", names={}, now=pd.Timestamp(doc["generated_at_utc"]))
        assert False, "deveria recusar sobrescrever"
    except SystemExit:
        pass


def test_driver_parts_sum_to_the_change():
    base = dict(mins=30.0, fg3m=2.0, fg3a=6.0, fg3a_pm=0.2, p3=1 / 3)
    rec = dict(mins=24.0, fg3m=1.2, fg3a=4.0, fg3a_pm=4.0 / 24, p3=0.3)
    d = EV.driver(base, rec, "fg3m")
    assert abs(sum(x["part"] for x in d["parts"]) - (1.2 - 2.0)) < 1e-6
    stable = EV.driver(base, dict(base, fg3m=2.05, p3=2.05 / 6), "fg3m")
    assert stable["kind"] == "estável"


def test_judge_and_coherence():
    assert EV.judge(11.0, 10.5, "Over") == 1 and EV.judge(11.0, 10.5, "Under") == -1 and EV.judge(np.nan, 1, "Over") == 0
    c = EV.coherence(dict(v3=1.51, v71_mean=1.53, v71_med=1.0), 1.5, "Under")
    assert c["label"] == "dividida"


def test_wilson_and_cumulative(tmp_path):
    lo, hi = EV.wilson(8, 19)
    assert 0 < lo < 8 / 19 < hi < 1
    L = pd.DataFrame([dict(target_date="2026-11-30", mode=mo, game_id="g", player_id=i, metric="pts", side="Over", line=9.5, chance=0.6,
                           klass="Convergência moderada", resultado=r) for i, (mo, r) in enumerate([("T30", "bateu"), ("T30", "não bateu"), ("T30", "bateu")])]
                     + [dict(target_date="2026-11-30", mode="PRELIMINAR", game_id="g", player_id=0, metric="pts", side="Over", line=9.5, chance=0.6,
                             klass="Convergência moderada", resultado="bateu")])
    f = tmp_path / "l.csv"
    L.to_csv(f, index=False)
    h = EV.cumulative_html(f)
    assert "3 seleções únicas" in h and "IC 90%" in h       # a mesma seleção em duas edições conta uma vez


def test_adapter_numbers_and_atypical_minutes():
    grey = "últimas 5 atuações 12,8 · temp. 10,8 · min 25,0 → 28,4 · V3 11,0 · V7.1 média 12,7, mediana 12 [5–21]"
    got = {k: LP.num(m.group(1)) for k, rx in LP.GREY_RX.items() if k != "played" for m in [__import__("re").search(rx, grey)] if m}
    assert got["v71_mean"] == 12.7 and got["v71_med"] == 12 and got["v3"] == 11.0 and got["min_l5"] == 28.4 and got["p90"] == 21
    assert LP.minutes("17′ ?") == 17.0 and LP.minutes("—") is None


def test_single_source_check_flags_divergence_and_fills_missing(tmp_path):
    rep = {"games": [{"away": "A", "home": "H", "proj": {}, "picks": [
        {"name": "Jogador Um", "metric": "pts", "line": 9.5, "prob": 61, "proj_v3": 10.0, "v71_med_round": 10.0, "stats": {"v71_mean": None, "v3": 10.0}}]}]}
    ev = {"items": [{"game": "A@H", "player": "Jogador Um", "metric": "pts", "refs": dict(v3=10.0, v71_mean=10.4, v71_med=10.0, p10=4.0, p90=17.0)}]}
    sel = tmp_path / "s.csv"
    pd.DataFrame([dict(game="A@H", player="Jogador Um", metric="pts", line=9.5, chance=0.61, v3=10.0, v71_mean=10.4, v71_med=10.0, best=True)]).to_csv(sel, index=False)
    c = UB.attach_evidence(rep, ev, str(sel))
    pk = rep["games"][0]["picks"][0]
    assert pk["stats"]["v71_mean"] == 10.4 and not c["issues"] and c["with_evidence"] == 1   # vazio preenchido pela fonte
    rep["games"][0]["picks"][0]["stats"]["v71_mean"] = 11.9                                       # cartão divergente
    rep["games"][0]["picks"][0].pop("ev")
    c2 = UB.attach_evidence(rep, ev, str(sel))
    assert any("média V7.1" in x for x in c2["issues"])


def test_pace_context_follows_validated_estimator():
    page = ("<section class='tab' id='a-h'><ul class='ctx'><li>Ritmo esperado de cerca de 103 posses, acima da média da liga (102): mais posses tendem a inflar números.</li></ul>"
            "<p>Estimativa descritiva ≈ 103,2 posses</p></section><section class='tab' id='b-c'></section>")
    out = PT.align_pace(page, {"a-h": dict(poss=98.2, lg_poss=99.5, poss_lo=92.3, poss_hi=103.8)})
    assert "Ritmo esperado de 98,2 posses por equipe" in out and "abaixo da média da liga (99,5)" in out
    assert "estimativa descritiva da seção D (103, liga 102)" in out and "Estimativa descritiva (não é o ritmo esperado" in out


def test_card_justification_is_numeric():
    import matchup_decision as DV
    S = dict(mins=30.0, fg3a=6.0, p3=0.36, fga=12.0, fta=3.0, ts=0.58, reb36=8.0, ast36=5.0)
    L5 = dict(mins=26.0, fg3a=4.4, p3=0.30, fga=10.0, fta=2.0, ts=0.55, reb36=7.0, ast36=4.0)
    t = DV.numeric_driver(S, L5, "fg3m", "volume")
    assert "3PA 6,0 → 4,4" in t and "minutos 30 → 26" in t and "participando" not in t
    assert DV.numeric_driver(S, L5, "pts", "estável") == ""


def test_rotation_return_confirmed_vs_inferred():
    import pandas as pd_
    sp = pd_.DataFrame([dict(player_id=1, team_id=9, v3_min=20.0, status="available"), dict(player_id=2, team_id=9, v3_min=20.0, status=np.nan)])
    sh = pd_.DataFrame([dict(player_id=1, missed_last5=4, n_season=10, min_l5=0, season_share_min=0.1, season_share_fga=0.1, season_share_reb=0.1,
                             season_share_ast=0.1, season_share_fg3a=0.1),
                        dict(player_id=2, missed_last5=3, n_season=10, min_l5=0, season_share_min=0.1, season_share_fga=0.1, season_share_reb=0.1,
                             season_share_ast=0.1, season_share_fg3a=0.1)])
    st = pd_.DataFrame([dict(player_id=1, team_id=9, status="available")])
    r = PT.rotation(sp, st, sh, 9, {1: "Um", 2: "Dois"})
    assert any(a.startswith("Um: retorno confirmado pelo boletim") for a in r["alerts"])
    assert any(a.startswith("Dois: possível retorno, inferido") for a in r["alerts"])
