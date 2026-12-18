"""Testes da camada de inteligência esportiva (ops/intel). Base sintética, sem rede.

Cobrem: ausência de vazamento temporal, integridade de identificadores, monotonicidade das frequências, devoluções,
dados ausentes, escalações, odds desatualizadas, congelamento da tese antes do mercado, importação da IA e
preservação da operação (nada sobrescrito, passo opcional no workflow)."""
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(1, str(HERE.parent.parent))

import book as BK  # noqa: E402
import dossier as DS  # noqa: E402
import history as H  # noqa: E402
import market as MK  # noqa: E402
import pack as PK  # noqa: E402
import page as PG  # noqa: E402
import run as RUN  # noqa: E402

TARGET = "2026-12-10"
TEAMS = [1610612737 + i for i in range(12)]


def _box(seed=1):
    rng = np.random.default_rng(seed)
    P, T = [], []
    d0 = pd.Timestamp("2026-10-21")
    gid = 0
    for day in range(40):
        date = d0 + pd.Timedelta(days=day)
        order = rng.permutation(TEAMS)
        for a, b in zip(order[::2], order[1::2]):
            gid += 1
            g = f"00226{gid:05d}"
            for tid, oid, home in ((a, b, True), (b, a, False)):
                rows = []
                for j in range(8):
                    pid = int(tid) * 10 + j
                    if pid % 10 == 7 and day % 3 == 0:      # um reserva que às vezes não joga
                        continue
                    mins = float(max(6, rng.normal(34 - 3 * j, 3)))
                    fga = int(rng.poisson(mins / 2.2))
                    fgm = int(rng.binomial(fga, 0.46))
                    fg3a = int(min(fga, rng.poisson(fga * 0.4)))
                    fg3m = int(min(fgm, rng.binomial(fg3a, 0.36)))
                    fta = int(rng.poisson(mins / 10))
                    ftm = int(rng.binomial(fta, 0.78))
                    oreb, dreb = int(rng.poisson(mins / 30)), int(rng.poisson(mins / 9))
                    rows.append(dict(game_id=g, player_id=pid, team_id=int(tid), opp_team_id=int(oid), game_date=date, home=home, min=mins,
                                     minutes_numeric=mins, fga=fga, fgm=fgm, fg3a=fg3a, fg3m=fg3m, fta=fta, ftm=ftm, oreb=oreb, dreb=dreb,
                                     reb=oreb + dreb, ast=int(rng.poisson(mins / 9)), tov=int(rng.poisson(1.5)), stl=1, blk=0, pf=2,
                                     pts=2 * fgm + fg3m + ftm, usg_pct=0.2, season_label="2026-27"))
                P += rows
                s = pd.DataFrame(rows)
                tot = s[["fga", "fgm", "fg3a", "fg3m", "fta", "ftm", "oreb", "dreb", "reb", "ast", "tov", "stl", "blk", "pf", "pts"]].sum().to_dict()
                T.append(dict(game_id=g, team_id=int(tid), opp_team_id=int(oid), game_date=date, home=home, min=240.0, season_label="2026-27", **tot))
    return pd.DataFrame(P), pd.DataFrame(T)


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    root = tmp_path_factory.mktemp("intel")
    p, t = _box()
    # jogos NO dia da rodada e depois (não podem vazar)
    fut = p[p.game_date == p.game_date.max()].copy()
    fut["game_date"] = pd.Timestamp(TARGET)
    fut["pts"] = 999
    futt = t[t.game_date == t.game_date.max()].copy()
    futt["game_date"] = pd.Timestamp(TARGET)
    futt["pts"] = 999 * 8
    p2, t2 = pd.concat([p, fut]), pd.concat([t, futt])
    p2.to_parquet(root / "players.parquet")
    t2.to_parquet(root / "teams.parquet")
    rec = root / "rec"
    rec.mkdir()
    h, a = TEAMS[0], TEAMS[1]
    (rec / "manifest.json").write_text(json.dumps(dict(target_date=TARGET, run_id="t")))
    pd.DataFrame([dict(game_id="espn:1", home_team_id=h, away_team_id=a, start_utc="2026-12-11T00:00:00+00:00")]).to_csv(rec / "fixtures.csv", index=False)
    pr = []
    for tid in (h, a):
        for j in range(6):
            r = dict(game_id="espn:1", team_id=tid, player_id=tid * 10 + j, v3_min=30.0)
            for m in H.METRICS:
                r.update({f"v3_{m}": 5.0, f"dec_mean_{m}": 5.0, f"dec_med_{m}": 5.0, f"p10_{m}": 1.0, f"p90_{m}": 9.0})
            pr.append(r)
    pd.DataFrame(pr).to_csv(rec / "shadow_projections.csv", index=False)
    pd.DataFrame([dict(player_id=h * 10 + 1, team_id=h, status="out", observed_at="", source="", player="Um, Jogador")]).to_csv(rec / "status_pre_jogo.csv", index=False)
    day = root / "day"
    day.mkdir()
    # escalação: jogador h*10+2 inativo; titulares 0,3,4,5,6
    esc = dict(ok=True, dados=dict(games=[dict(gameId="x", gameStatus=1, homeTeam=dict(teamId=h, players=(
        [dict(personId=h * 10 + k, playerName=f"P{k}", lineupStatus="Confirmed", position="G", rosterStatus="Active") for k in (0, 3, 4, 5, 6)]
        + [dict(personId=h * 10 + 2, playerName="P2", lineupStatus="Confirmed", position="", rosterStatus="Inactive")])))]))
    (day / f"BDH_{TARGET}_T30_ESCALACAO_20261210T230000Z.json").write_text(json.dumps(esc))
    names = {h * 10 + j: f"Casa {j}" for j in range(8)} | {a * 10 + j: f"Fora {j}" for j in range(8)}
    _odds(day, "BDH_%s_T60_ODDS_RAW_20261210T220000Z.json" % TARGET, "2026-12-10T22:00:00+00:00", 14.5, "-110", "-110")
    _odds(day, "BDH_%s_PRELIMINAR_ODDSMANHA_20261210T103000Z.json" % TARGET, "2026-12-10T10:30:00+00:00", 13.5, "-120", "+100")
    _odds(day, "BDH_%s_T15_ODDSE1_20261211T000500Z.json" % TARGET, "2026-12-11T00:05:00+00:00", 20.5, "-110", "-110")   # depois do início
    return dict(root=root, p=root / "players.parquet", t=root / "teams.parquet", rec=rec, day=day, names=names, h=h, a=a)


def _odds(day, name, fetched, line, o, u):
    d = dict(fetched_at_utc=fetched, data=[dict(eventID="E1", status=dict(startsAt="2026-12-11T00:00:00Z"),
                                                players={"P1": dict(name="Casa 0", teamID="X")},
                                                odds={"points-P1-game-ou-over": dict(betTypeID="ou", periodID="game", statID="points", sideID="over", statEntityID="P1",
                                                                                     opposingOddID="points-P1-game-ou-under", bookOverUnder=str(line), bookOdds=o,
                                                                                     byBookmaker=dict(fanduel=dict(odds=o, overUnder=str(line), lastUpdatedAt="2026-12-10T09:00:00Z"),
                                                                                                      draftkings=dict(odds=o, overUnder=str(line + 1), lastUpdatedAt=fetched))),
                                                      "points-P1-game-ou-under": dict(betTypeID="ou", periodID="game", statID="points", sideID="under", statEntityID="P1",
                                                                                      bookOverUnder=str(line), bookOdds=u,
                                                                                      byBookmaker=dict(fanduel=dict(odds=u, overUnder=str(line)),
                                                                                                       draftkings=dict(odds=u, overUnder=str(line + 1))))})])
    (day / name).write_text(json.dumps(d))


@pytest.fixture(scope="module")
def doc(env):
    now = datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc)
    return DS.build(env["p"], env["t"], env["rec"], env["day"], None, "T30", now=now, names=env["names"])


# ------------------------------------------------------------------ vazamento temporal
def test_no_future_games_in_history(env, doc):
    for gm in doc["games"]:
        for pl in gm["players"]:
            for x in (pl.get("metrics") or {}).values():
                assert max(x["vals"]) < 999          # o jogo do dia (pts = 999) nunca entra
            if pl.get("log"):
                assert all(pd.to_datetime(r[0], format="%d/%m/%y") < pd.Timestamp(TARGET) for r in pl["log"]["rows"])


def test_pregame_tables_exclude_same_day():
    p, t = _box()
    g = H.PT.team_games(t)
    tab = H.pregame_tables(g, TARGET)["2026-27"]["conc_pts"]
    d = sorted(g.game_date.unique())[12]
    pre = g[g.game_date < d]
    tid = TEAMS[0]
    x = pre[pre.team_id == tid]
    exp = 100 * x.al_pts.sum() / x.al_poss.sum()
    assert tab.loc[d, tid] == pytest.approx(exp)


# ------------------------------------------------------------------ identificadores
def test_ids_unique_and_stable(env, doc, tmp_path):
    f1, r1 = BK.write(tmp_path, doc, "20261210T230000Z", "prospectivo")
    ids = [r["thesis_id"] for r in r1]
    assert len(ids) == len(set(ids))
    assert all(r["thesis_id"].split("|")[0] == TARGET and r["game_id"] == "espn:1" for r in r1)
    doc2 = dict(doc, mode="T15", generated_utc="2026-12-10T23:45:00+00:00")
    f2, r2 = BK.write(tmp_path, doc2, "20261210T234500Z", "prospectivo")
    assert {r["thesis_id"] for r in r2} == set(ids)
    assert not ({r["record_id"] for r in r1} & {r["record_id"] for r in r2})
    assert all(r["revisa"] is not None and r["estado"] in ("mantida", "revisada") for r in r2)
    with pytest.raises(SystemExit):
        BK.write(tmp_path, doc, "20261210T230000Z", "prospectivo")     # nunca sobrescreve


# ------------------------------------------------------------------ curva
def test_curve_monotone_and_levels(doc):
    n = 0
    for gm in doc["games"]:
        for pl in gm["players"]:
            for x in (pl.get("metrics") or {}).values():
                st = x["curve"]["steps"]
                assert H.monotone(st, "f") and H.monotone(st, "f10") and H.monotone(st, "f5")
                o, u = x["curve"]["over_level"], x["curve"]["under_level"]
                if o is not None and u is not None:
                    assert o < u
                n += 1
    assert n > 0


def test_pushes_integer_line():
    s = H.level_stats([10, 10, 11, 9, 12], 10)
    assert (s["over"], s["under"], s["push"]) == (2, 1, 2)
    assert s["f_over"] == pytest.approx(2 / 3, abs=1e-3)
    p = [1.0] * 10 + [0.6, 0.4, 0.2] + [0.0] * 48        # P(X > k + 0,5)
    hi, push = DS.v71_prob(dict(p=p), 11)                 # linha inteira 11: P(X ≥ 12) e P(X = 11)
    assert hi == pytest.approx(0.4) and push == pytest.approx(0.2)
    assert MK.breakeven(0.4, 0.2) == pytest.approx(2.0)   # 0,4·(odd−1) = 0,4 → odd 2,0


# ------------------------------------------------------------------ dados ausentes e escalação
def test_missing_and_lineups(env, doc):
    gm = doc["games"][0]
    pls = {pl["pid"]: pl for pl in gm["players"]}
    h = env["h"]
    assert pls[h * 10 + 1]["status"] == "out"                       # boletim
    assert pls[h * 10 + 2]["status"] == "out"                       # inativo na escalação
    for pid in (h * 10 + 1, h * 10 + 2):
        for x in pls[pid]["metrics"].values():
            assert x["thesis"]["Over"]["cls"] == "F" and x["thesis"]["Under"]["cls"] == "F"
    assert pls[h * 10]["lineup"].startswith("titular")
    assert pls[h * 10 + 7]["projected"] is False and pls[h * 10 + 7]["metrics"]   # sem projeção, mas analisado
    js = json.dumps(H.clean(doc), allow_nan=False)
    assert "NaN" not in js


def test_insufficient_coverage_listed(env):
    p, t = _box()
    p = p[~((p.player_id == TEAMS[0] * 10 + 5) & (p.game_date < p.game_date.max() - pd.Timedelta(days=3)))]
    g = H.PT.team_games(t)
    pre = H.pregame_tables(g, TARGET)
    fr, info = H.player_games(H.PT.load(p, t)[0], t.assign(game_date=pd.to_datetime(t.game_date)), g, TEAMS[0] * 10 + 5, TEAMS[0], TARGET, pre, H.team_rest(g), pd.Series(dtype=float))
    assert len(fr) < H.PAR["history"]["min_games_any"]


# ------------------------------------------------------------------ mercado
def test_market_capture_rules(env):
    ed = datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc)
    C = MK.captures(env["day"], before=ed)
    assert set(C.kind) == {"ODDS_RAW", "ODDSMANHA"}               # T-15 depois do início e depois da edição fica fora
    x = dict(vals=[12, 15, 16, 10, 20, 14, 13, 18, 11, 17], identity=dict(windows=dict(temporada=dict(med=14.5, mean=14.6), L5=dict(mean=15))))
    mk = MK.read(C, dict(n="Casa 0"), "pts", x, "2026-12-11T00:00:00+00:00", ed)
    assert mk["line"] == 14.5 and mk["capture_kind"] == "T-60/T-30" and mk["movement"]["first_line"] == 13.5
    assert any(b["stale"] for b in mk["books"])                     # fanduel sem atualização desde 09h
    assert {z["L"] for z in mk["ladder"] if z["in_last"]} == {14.5, 15.5}   # linha alternativa de outra casa (última captura)
    old = [z for z in mk["ladder"] if not z["in_last"]]
    assert [z["L"] for z in old] == [13.5] and old[0]["best_over"] is None and old[0]["hist_over_utc"] < mk["capture_utc"]   # linha retirada: sem preço atual, só histórico
    late = datetime(2026, 12, 11, 2, 0, tzinfo=timezone.utc)
    assert MK.read(C, dict(n="Casa 0"), "pts", x, "2026-12-11T00:00:00+00:00", late)["stale"] is True


def test_sport_frozen_before_market(env, doc):
    import copy
    d = copy.deepcopy(doc)
    before = {(pl["pid"], m, s): (x["thesis"][s]["level"], x["thesis"][s]["cls"], json.dumps(x["thesis"][s]["flags"]))
              for gm in d["games"] for pl in gm["players"] for m, x in (pl.get("metrics") or {}).items() for s in ("Over", "Under")}
    RUN.apply_market(d, env["day"], datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc))
    after = {(pl["pid"], m, s): (x["thesis"][s]["level"], x["thesis"][s]["cls"], json.dumps(x["thesis"][s]["flags"]))
             for gm in d["games"] for pl in gm["players"] for m, x in (pl.get("metrics") or {}).items() for s in ("Over", "Under")}
    assert before == after
    assert all(x["thesis"][s].get("integrated") for gm in d["games"] for pl in gm["players"] for x in (pl.get("metrics") or {}).values() for s in ("Over", "Under"))


def test_integrate_rules():
    import thesis as TH
    A = dict(side="Over", level=12.5, cls="A", flags=[])
    assert TH.integrate(A, None, None)[0] == "Inconclusiva"
    assert TH.integrate(A, dict(line=14.5), 0.4)[0] == "Inconclusiva"                         # casa não oferece o nível
    assert TH.integrate(A, dict(line=11.5, div_pp=0.02), 0.8)[0] == "Tese fundamentada para investigação"
    assert TH.integrate(A, dict(line=11.5, div_pp=0.2), 0.8)[0] == "Alerta ou contradição material"
    assert TH.integrate(dict(A, cls="D"), dict(line=11.5), 0.8)[0] == "Alerta ou contradição material"
    assert TH.integrate(dict(A, side="Under", level=20.5), dict(line=19.5), 0.8)[0] == "Inconclusiva"


# ------------------------------------------------------------------ IA e página
def _valid_sport(it, i=0):
    F = it["fatos"]
    nums = [dict(fato=k, valor=F[k]) for k in ("mediana_temporada", "media_temporada") if k in F]
    return dict(key=it["key"], respostas={q: f"Resposta própria {i}-{q} sobre {it['jogador']} com base na curva e na matriz deste item." for q in PK.SPORT_Q},
                conclusao_esportiva=f"Conclusão esportiva própria do item {i} baseada na curva.", niveis_investigar=["Over 1.5"], a_favor=["curva"],
                contra=["fase"], confirmar_se=["minutos"], invalidar_se=["fora"], numeros=nums, fontes=["curva", "matriz"],
                tese=dict(lado="Over", nivel=1.5, mecanismo_principal="exposição", direcoes=dict(exposicao="estável", oportunidade="estável",
                          participacao="estável", eficiencia="incerto"), condicoes_necessarias=["minutos habituais"], contradicoes=["fase recente"],
                          criterios_invalidacao=["fora do jogo"], evidencias=["curva"], dados_ausentes=["tracking"]))


def _resp(pk, items, etapa="esporte"):
    return dict(etapa=etapa, protocol=pk["protocol"], pack_id=pk["pack_id"], pack_sha256=pk.get("pack_sha256"), interpreter="ChatGPT teste", items=items)


def test_sport_pack_has_no_market(env, doc):
    import copy
    d = copy.deepcopy(doc)
    RUN.apply_market(d, env["day"], datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc))
    pk = PK.build_sport(d)
    txt = json.dumps(pk["items"], ensure_ascii=False)
    for k in ('"odd', '"nv_over"', '"market"', '"integrated', '"best_over"', '"p_house"', '"mercado"'):
        assert k not in txt, k
    assert pk["etapa"] == "esporte" and set(pk["questions"]) == set(PK.SPORT_Q)


def test_two_stage_import_and_validation(env, doc, tmp_path):
    import copy
    d = copy.deepcopy(doc)
    d["edition_stamp"] = "20261210T230000Z"
    RUN.apply_market(d, env["day"], datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc))
    BK.write(tmp_path, d, d["edition_stamp"], "prospectivo")
    pk = PK.build_sport(d)
    pf = tmp_path / "esporte.json"
    pf.write_text(json.dumps(H.clean(pk)))
    # INTEL-1.1: a ordem do pacote não depende mais do mercado; para conferir odds citadas, o item válido precisa ter captura
    withmk = {PK._key(d["target_date"], gm, pl, m) for gm, pl, m, x in PK._iter(d) if (x.get("market") or {}).get("available")}
    pk["items"].sort(key=lambda i: i["key"] not in withmk)
    pf.write_text(json.dumps(H.clean(pk)))
    it0, it1 = pk["items"][0], pk["items"][1]
    assert it0["key"] in withmk
    good = _valid_sport(it0)
    swapped = _valid_sport(it1, 1)                                       # erro do exemplo Jenkins: média × mediana
    F1 = it1["fatos"]
    if F1.get("media_temporada") != F1.get("mediana_temporada"):
        swapped["respostas"]["1"] = f"A média de {F1['mediana_temporada']} pontos mostra o comportamento habitual do jogador."
    else:
        swapped["numeros"] = [dict(fato="mediana_temporada", valor=F1["mediana_temporada"] + 3), dict(fato="media_temporada", valor=F1["media_temporada"])]
    mkt = dict(_valid_sport(pk["items"][2], 2))
    mkt["respostas"]["5"] = "Contra defesas fortes a odd de 1.90 da casa mostra o mercado desconfiado deste jogador."
    dup = _valid_sport(it0)
    rf = tmp_path / "r.json"
    rf.write_text(json.dumps(_resp(pk, [good, swapped, mkt, dup, dict(good, key="nao|existe")])))
    fo, rec = PK.import_response(pf, rf, tmp_path, now=datetime(2026, 12, 10, 23, 30, tzinfo=timezone.utc))
    assert rec["accepted"] == 1 and len(rec["rejected"]) == 4, rec["rejected"]
    j = " ".join(rec["rejected"])
    assert "duplicado" in j and "inexistente" in j and "cita mercado" in j
    assert "trocadas" in j or "citado" in j
    it = rec["items"][0]
    assert it["record_id"] and it["temporal"] == "prospectivo" and it["niveis"]
    with pytest.raises(SystemExit):                                     # nunca sobrescreve
        PK.import_response(pf, rf, tmp_path, now=datetime(2026, 12, 10, 23, 30, tzinfo=timezone.utc))
    # etapa 2: mercado com a interpretação congelada
    mp = PK.build_market(d, rec)
    assert mp["items"][0]["esportiva_congelada"]["conclusao"] == good["conclusao_esportiva"]
    mi = mp["items"][0]
    mf = tmp_path / "mercado.json"
    mf.write_text(json.dumps(H.clean(mp)))
    F = mi["fatos"]
    ans = {q: f"Resposta de mercado própria {q} para {mi['jogador']} sem repetir o texto." for q in PK.MARKET_Q}
    nums = [dict(fato="escalacao", valor=F["escalacao"]), dict(fato="media_temporada", valor=F["media_temporada"])]
    ok_m = dict(key=mi["key"], respostas=ans, classe_integrada="Inconclusiva", linha_acompanhar="nenhuma", numeros=nums, fontes=["mercado"])
    wrong = copy.deepcopy(ok_m)
    wrong["respostas"]["20"] = "A linha subiu e a escalação confirmada do titular reforça; odd 9.99 é maior que 1.50."
    wrong["conclusao_esportiva"] = "alterada"
    ok, errs = PK.validate(json.loads(mf.read_text()), _resp(mp, [ok_m], "mercado"))
    assert len(ok) == 1, errs
    ok, errs = PK.validate(json.loads(mf.read_text()), _resp(mp, [wrong], "mercado"))
    j = " ".join(errs)
    assert not ok and "não pode ser alterado" in j and "odd 9.99" in j
    if F.get("escalacao") != "confirmada":
        assert "confirmada" in j
    if F.get("direcao_linha") != "subiu":
        assert "direção da linha" in j
    ok, errs = PK.validate(json.loads(mf.read_text()), _resp(pk, [ok_m], "mercado"))   # pacote de outra etapa/edição
    assert not ok and errs


def test_ai_never_attached_to_other_edition(doc):
    import copy
    d = copy.deepcopy(doc)
    d["edition_stamp"] = "20261210T230000Z"
    gm = d["games"][0]
    pl = next(p for p in gm["players"] if p.get("metrics"))
    m = next(iter(pl["metrics"]))
    k = f"{d['target_date']}|{gm['id']}|{pl['pid']}|{m}"
    old = dict(etapa="esporte", mode="T60", edition_stamp="20261210T220000Z", interpreter="x", imported_utc="t", items=[dict(key=k, conclusao_esportiva="c")])
    PK.merge_ai(d, [old])
    assert "ai" not in pl["metrics"][m] and pl["metrics"][m]["ai_prev"]["esporte"]["edicao"] == "T60 20261210T220000Z"
    cur = dict(old, mode=d["mode"], edition_stamp=d["edition_stamp"])
    PK.merge_ai(d, [old, cur])
    assert pl["metrics"][m]["ai"]["esporte"] and "ai_prev" not in pl["metrics"][m]


def test_mechanism_not_confirmed_by_hit():
    C = dict(exposicao=[30, 31, "normal"], oportunidade=[100, 98, "normal"], participacao=[20, 21, "normal"], eficiencia=[0.55, 0.80, "acima"],
             adversario=["—", "—", "sem dado"], roteiro=["—", 3, "normal"])
    # bateu só por causa da eficiência muito acima do habitual
    assert BK.classify_mechanism(C, True, "Over", "A", 22.0, 18.5, "pts")[0] == "acerto por mecanismo diferente"
    assert BK.classify_mechanism(C, True, "Over", "A", 40.0, 18.5, "pts")[0] == "acerto pelo mecanismo previsto"
    C2 = dict(C, participacao=[None, None, "sem dado"])
    assert BK.classify_mechanism(C2, True, "Over", "A", 40.0, 18.5, "pts")[0].startswith("inconclusivo")
    C3 = dict(C, exposicao=[30, 18, "abaixo"], eficiencia=[0.55, 0.55, "normal"], roteiro=["—", 25, "elástico"])
    r = BK.classify_mechanism(C3, False, "Over", "A", 12.0, 18.5, "pts")
    assert r[0] == "erro por reação ao roteiro" and r[1] == ["reação (roteiro/minutos)"]
    C4 = dict(C, eficiencia=[0.55, 0.53, "normal"])
    assert BK.classify_mechanism(C4, False, "Over", "A", 18.0, 18.5, "pts")[0] == "erro apesar do mecanismo compatível"


def test_engine_and_operation_preserved():
    """O PR só toca ops/intel, docs/INTELIGENCIA.md e workflows; no workflow da operação só ACRESCENTA linhas."""
    import subprocess
    root = HERE.parents[2]
    try:
        base = subprocess.run(["git", "merge-base", "HEAD", "origin/bdh/game-reports"], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
        names = subprocess.run(["git", "diff", "--name-only", base], cwd=root, capture_output=True, text=True, check=True).stdout.split()
    except Exception:   # noqa: BLE001
        pytest.skip("sem histórico git da base")
    allowed = ("ops/intel/", "docs/INTELIGENCIA.md", "docs/MOTOR_BDH.md", "docs/README.md", ".github/workflows/bdh-game-reports.yml", ".github/workflows/bdh-intel-importar.yml",
               "ops/odds_compare.py",
               # INTEL-1.2 (diretriz 09/12): piloto de tracking isolado (pesquisa, workflow só da branch)
               "research/tracking/", ".github/workflows/bdh-tracking-piloto.yml", "research/intel12_demo/", ".github/workflows/bdh-intel12-demo.yml",
               # Motor BDH (09/12): relatório único, só exibição (ops/tests/test_motor_report.py prova que os números não mudam)
               "ops/ui/motor.", "ops/ui/motor_check.cjs", "ops/pendentes.py", "ops/scheduler.py", "ops/tests/test_ops.py", "ops/tests/test_pendentes.py", ".github/workflows/bdh-intel12-demo.yml", ".github/workflows/bdh-tracking-piloto.yml", "ops/tests/test_motor_report.py",
               # Leitura esportiva por aposta (11/12, site FDH): passo isolado sobre o ENXUTO; não toca motor nem seleção
               "ops/leitura.", "ops/tests/test_leitura.py", "docs/LEITURA.md", "research/leitura_demo/", ".github/workflows/bdh-leitura-demo.yml",
               # Edição pós-escalação (11/12, site FDH): página e registro próprios; não grava seleção, banca nem stakes
               "ops/pos_escalacao.", "ops/tests/test_pos_escalacao.py", "docs/POS_ESCALACAO.md", "research/posesc_demo/", ".github/workflows/bdh-posesc-demo.yml",
               # Camadas radar D+2 / prévia D+1 (12/12, site FDH): páginas e registro próprios; no ENXUTO de hoje só meta.camada = "decisao"
               "ops/camadas.", "ops/tests/test_camadas.py", "docs/CAMADAS.md", "ops/ui/lean.py", "research/camadas_demo/", ".github/workflows/bdh-camadas-demo.yml",
               # Preço Betano/bet365 na A1 (decisão do Eduardo 12/12): coletor próprio pós-modelo + troca da fonte do status A1 na auditoria
               "ops/odds_br.", "ops/tests/test_odds_br.py", "ops/book_audit.py", "ops/routine.py", "docs/ODDS_BR.md",
               # Contrato da página com o site FDH (auditoria do site, 12/12): só nomeia e cruza; + bug da perna em duas múltiplas na banca
               "ops/site_contrato.", "ops/tests/test_site_contrato.py", "docs/SITE_CONTRATO.md", "ops/mercado_agente.py", "ops/ui/lean_tpl.html",
               # Uma linha por tese na banca (Eduardo 12/12 18:33Z)
               "agente_mercado_portatil/agente_mercado/banca.py",
               # Onda 1 do site (12/12 19:23Z): só expõe no D o que já foi coletado (disp, cobertura, escada da casa, roteiro)
               "ops/site_campos.", "ops/tests/test_site_campos.py",
               # Ondas 2 e 3 do site (12/12 19:32Z): só descrevem; correlações só marcam; pós-jogo e promovidos com página/campos próprios
               "ops/site_onda2.", "ops/tests/test_site_onda2.py", "ops/posjogo.", "ops/tests/test_posjogo.py",
               "ops/site_promovidos.",
               # Confronto jogador × defesa (18/12): pesquisa em sombra, branch própria; não toca motor, operação nem registros
               "research/confronto/", ".github/workflows/bdh-confronto.yml")
    assert names and all(n.startswith(allowed) for n in names), [n for n in names if not n.startswith(allowed)]
    # INTEL-1.1: na coleta, só o parâmetro includeAltLines (mesmo custo de objetos); nada mais muda em odds_compare
    oc = subprocess.run(["git", "diff", "-U0", base, "--", "ops/odds_compare.py"], cwd=root, capture_output=True, text=True).stdout
    ch = [ln for ln in oc.splitlines() if ln[:1] in "+-" and not ln.startswith(("+++", "---")) and not ln[1:].strip().startswith("#")]
    assert all("includeAltLines" in ln or "params = dict(leagueID" in ln for ln in ch), ch
    # Motor BDH (09/12): a consolidação das rotinas altera passos da operação; o que não pode mudar é o motor fixado e a sua execução
    # (a prova completa de motor/seleção/parâmetros inalterados é research/intel12_demo/prova_inalterado.sh)
    wf = (root / ".github/workflows/bdh-game-reports.yml").read_text(encoding="utf-8")
    assert "ENGINE_SHA: c75efdd48414a22fd63c6e7685ee2c2e0086739a" in wf and "scripts/run_daily.sh records | tee daily.log" in wf


def test_page_new_file_never_overwrites(env, doc, tmp_path):
    src = tmp_path / "ENXUTO.html"
    orig = '<nav class="tabs" id="tabs"></nav><section class="band"><div class="wrap"><footer id="foot"></footer></div></section><script>' + PG.ROUTE_OLD + '</script></body>'
    src.write_text(orig)
    out = PG.inject_file(src, doc, None, tmp_path / "INTEL.html")
    assert src.read_text() == orig                                  # o ENXUTO original não muda
    h = out.read_text()
    assert 'id="p-intel"' in h and PG.ROUTE_NEW in h and h.index('id="p-intel"') < h.index("<footer")
    with pytest.raises(SystemExit):
        PG.inject_file(src, doc, None, out)


def test_workflow_step_is_optional():
    wf = (HERE.parents[2] / ".github" / "workflows" / "bdh-game-reports.yml").read_text()
    i = wf.find("ops_src/ops/intel/run.py pre")
    assert i > 0, "passo da inteligência ausente no workflow"
    step = wf[wf.rfind("- name:", 0, i):i]
    assert "continue-on-error: true" in step
    assert wf.find("ops_src/ops/intel/run.py pre") > wf.find("Gravar registros e relatórios") or "Gravar registros" in wf


def test_audit_mechanisms(env, doc, tmp_path):
    import copy
    d = copy.deepcopy(doc)
    RUN.apply_market(d, env["day"], datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc))
    BK.write(tmp_path, d, "20261210T230000Z", "prospectivo")
    A = BK.audit(tmp_path, TARGET, env["p"], env["t"])
    assert A is not None and len(A)
    assert set(A[A.played == True].mechanism) <= {"acerto pelo mecanismo previsto", "acerto por mecanismo diferente", "erro apesar do mecanismo compatível",   # noqa: E712
                                                  "erro com risco sinalizado", "erro de interpretação", "erro por reação ao roteiro",
                                                  "inconclusivo (evidência insuficiente)"}
    assert all(isinstance(c, dict) and "exposicao" in c for c in A[A.played == True].components)   # noqa: E712
    S = BK.summarize(A)
    assert S["geral"]["n"] == int((A.played == True).sum())   # noqa: E712
    _ = gzip


# ------------------------------------------------------------------ validador: regressão das rejeições de 07/12 (ChatGPT)
_F0712 = dict(media_temporada=12.75, mediana_temporada=14.0, media_L10=15.9, mediana_L10=16.5, media_L5=15.6, mediana_L5=17.0,
              minutos_media_temporada=25.15, minutos_mediana_temporada=23.6, escalacao="não publicada")


@pytest.mark.parametrize("txt", [
    "Kelly Oubre Jr.: pontos; centro histórico 14,0 pela mediana, dispersão 5,22 em 20 jogos.",      # dispersão não é mediana
    "23/11/26 20.0 (28.4 min): atípico explicado; 28 min (mediana 24); pontos por tentativa +25%.",  # mediana de minutos (23,6)
    "tentativas/min -85% da mediana | 09/11/26 2.0 (8.1 min)",                                         # data depois do '|'
    "3PA/min +22% da mediana | 17/11/26 5.0 (32.0 min)",
    "A mediana de 14 pontos e a média de 12,75 descrevem o centro; no L10 a mediana é 16,5.",
])
def test_validator_accepts_0712_examples(txt):
    assert PK.check_text(dict(fatos=_F0712), txt, "esporte") == []


@pytest.mark.parametrize("txt,frag", [
    ("A média de 14,0 pontos mostra o comportamento habitual.", "trocadas"),       # Jenkins: média × mediana
    ("A mediana de 12,75 pontos mostra o centro.", "trocadas"),
    ("A mediana de 31 pontos sustenta a tese.", "não confere"),                      # número inventado
    ("28 min (mediana 40); pontos por tentativa +25%.", "minutos"),                  # mediana de minutos errada
    ("centro histórico 14,0 pela mediana, mediana 22 em 20 jogos.", "não confere"),
])
def test_validator_still_rejects_real_errors(txt, frag):
    e = PK.check_text(dict(fatos=_F0712), txt, "esporte")
    assert e and frag in " ".join(e), e


def test_partial_reimport_builds_full_market_pack(env, doc, tmp_path):
    """Reimportação só dos casos rejeitados: o registro original fica, nada é duplicado e o pacote de mercado sai completo."""
    import copy
    d = copy.deepcopy(doc)
    d["edition_stamp"] = "20261210T230000Z"
    RUN.apply_market(d, env["day"], datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc))
    BK.write(tmp_path, d, d["edition_stamp"], "prospectivo")
    pk = PK.build_sport(d)
    pf = tmp_path / "esporte.json"
    pf.write_text(json.dumps(H.clean(pk)))
    a, b = _valid_sport(pk["items"][0]), _valid_sport(pk["items"][1], 1)
    r1, r2 = tmp_path / "r1.json", tmp_path / "r2.json"
    r1.write_text(json.dumps(_resp(pk, [a])))
    r2.write_text(json.dumps(_resp(pk, [b])))
    f1, rec1 = PK.import_response(pf, r1, tmp_path, now=datetime(2026, 12, 10, 23, 10, tzinfo=timezone.utc))
    f2, rec2 = PK.import_response(pf, r2, tmp_path, now=datetime(2026, 12, 10, 23, 20, tzinfo=timezone.utc))
    assert f1.exists() and f2.exists() and rec1["accepted"] == rec2["accepted"] == 1
    u = RUN.sport_union(tmp_path, rec2)
    assert sorted(i["key"] for i in u["items"]) == sorted([a["key"], b["key"]])
    reg = {i["key"]: (i["registro"], i["importada_utc"][:16]) for i in u["items"]}
    assert reg[a["key"]] == (f1.name, "2026-12-10T23:10") and reg[b["key"]] == (f2.name, "2026-12-10T23:20")
    mp = PK.build_market(d, u)
    assert mp["n_items"] == 2
    assert {i["esportiva_congelada"]["registro"] for i in mp["items"]} == {f1.name, f2.name}
