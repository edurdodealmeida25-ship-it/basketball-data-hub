"""INTEL-1.2 (diretriz consolidada de 09/12, §19): regressões das ressalvas da auditoria do PR 56, reproduzidas no código de 2326125.
Cada teste falhava antes da correção correspondente."""
import copy
import gzip
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_intel import doc, env  # noqa: E402,F401
from test_intel_v11 import ED, _bk, _cap, _mk_read  # noqa: E402

import book as BK  # noqa: E402
import pack as PK  # noqa: E402


# ------------------------------------------------------------------ 1. idade individual da cotação
def test_old_quote_in_fresh_capture_is_not_executable(tmp_path):
    # captura das 22h50 (fresca), mas a cotação da fanduel não é atualizada desde 19h: idade 240 min na edição das 23h
    _cap(tmp_path, "20261210T225000Z", dict(fanduel=_bk(14.5, "+120", upd="2026-12-10T19:00:00Z"), draftkings=_bk(14.5, "-110")),
         dict(fanduel=_bk(14.5, "-140", upd="2026-12-10T19:00:00Z"), draftkings=_bk(14.5, "-110")))
    MK, x, mk = _mk_read(tmp_path)
    z = {r["L"]: r for r in mk["ladder"]}[14.5]
    assert z["best_over"] == pytest.approx(1.909, abs=0.01) and z["best_over_book"] == "draftkings"    # 2,20 antiga não é executável
    assert any(e["book"] == "fanduel" and "vencida" in e["motivo"] for e in z["excl_over"])          # mas fica registrada, com motivo
    sv = MK.side_view(mk, x, "Over", 14.5, "B")
    assert sv["exec_book"] == "draftkings" and sv["exec_age_min"] <= 30


def test_unknown_quote_age_is_not_executable(tmp_path):
    b = _bk(14.5, "-110")
    b.pop("lastUpdatedAt")
    b["altLines"] = []
    _cap(tmp_path, "20261210T225000Z", dict(fanduel=b), dict(fanduel=dict(b)))
    MK, x, mk = _mk_read(tmp_path)
    z = {r["L"]: r for r in mk["ladder"]}[14.5]
    assert z["best_over"] is None and z["excl_over"][0]["motivo"].startswith("idade desconhecida")


def test_withdrawn_offer_not_inherited_from_older_capture(tmp_path):
    # 22h: oferta presente; 22h40: o MESMO evento é capturado de novo, mas sem este jogador/métrica → oferta retirada
    _cap(tmp_path, "20261210T220000Z", dict(fanduel=_bk(14.5, "-110")), dict(fanduel=_bk(14.5, "-110")))
    ev = dict(eventID="E1", status=dict(startsAt="2026-12-11T00:00:00Z"), players=dict(P9=dict(name="Outro")), odds={})
    (tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T224000Z.json").write_text(json.dumps(dict(fetched_at_utc="2026-12-10T22:40:00+00:00", data=[ev])))
    MK, x, mk = _mk_read(tmp_path)
    assert mk["offer_state"].startswith("retirada")
    assert all(z["best_over"] is None and z["best_under"] is None for z in mk["ladder"])
    sv = MK.side_view(mk, x, "Over", 14.5, "B")
    assert sv["exec_odd"] is None and sv["offered"] == []


def test_event_missing_from_later_capture_is_partial_not_withdrawn(tmp_path):
    _cap(tmp_path, "20261210T224500Z", dict(fanduel=_bk(14.5, "-110")), dict(fanduel=_bk(14.5, "-110")))
    ev = dict(eventID="E2", status=dict(startsAt="2026-12-11T02:00:00Z"), players={}, odds={})
    (tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T225500Z.json").write_text(json.dumps(dict(fetched_at_utc="2026-12-10T22:55:00+00:00", data=[ev])))
    MK, x, mk = _mk_read(tmp_path)
    assert mk["offer_state"].startswith("evento ausente")
    assert {r["L"]: r for r in mk["ladder"]}[14.5]["best_over"] is not None    # idade da própria cotação ainda é válida


def test_stale_capture_not_executable(tmp_path):
    _cap(tmp_path, "20261210T180000Z", dict(fanduel=_bk(14.5, "-110", upd="2026-12-10T17:59:00Z")), dict(fanduel=_bk(14.5, "-110", upd="2026-12-10T17:59:00Z")))
    MK, x, mk = _mk_read(tmp_path)
    assert mk["stale"] and all(z["best_over"] is None for z in mk["ladder"])
    assert {r["L"]: r for r in mk["ladder"]}[14.5]["hist_over"] is not None     # preço preservado como histórico


# ------------------------------------------------------------------ 2. devolução (push): mesma definição dos dois lados
def test_divergence_uses_same_push_definition_on_integer_line(tmp_path):
    _cap(tmp_path, "20261210T225000Z", dict(fanduel=_bk(14, "-110")), dict(fanduel=_bk(14, "-110")), line=14)
    MK, x, mk = _mk_read(tmp_path)
    for z in mk["ladder"]:
        if z["L"] == 14:
            z["v71_over"], z["v71_push"] = 0.45, 0.10        # incondicional: 45% Over, 10% devolução, 45% Under
    sv = MK.side_view(mk, x, "Over", 14, "B")
    assert mk["nv_over"] == pytest.approx(0.5)
    assert sv["v71_sem_devolucao"] == pytest.approx(0.5) and sv["div_pp"] == pytest.approx(0.0)   # antes: 0,45 − 0,50 = −5 p.p. espúrio
    su = MK.side_view(mk, x, "Under", 14, "B")
    assert su["div_pp"] == pytest.approx(0.0)


# ------------------------------------------------------------------ 3. reconstrução nunca substitui o prospectivo
def _rec(tid, kind, gen, stamp, cls="A", level=10.5):
    side = dict(level=level, cls=cls, market={})
    return dict(thesis_id=tid, record_id=BK._rid(tid, "T60", stamp + kind), kind=kind, mode="T60", generated_utc=gen, start_utc="2026-12-11T00:00:00+00:00",
                sides=dict(Over=side, Under=dict(side, level=None)))


def test_last_pregame_keeps_prospective_separate():
    tid = "2026-12-10|espn:1|10|pts"
    rows = [_rec(tid, "prospectivo", "2026-12-10T22:00:00+00:00", "a"), _rec(tid, "reconstruído", "2026-12-10T23:30:00+00:00", "b", cls="D")]
    P = BK.last_pregame(rows)
    assert {v["last"]["kind"] for v in P.values()} == {"prospectivo", "reconstruído"}
    pros = [v for v in P.values() if v["last"]["kind"] == "prospectivo"][0]
    assert pros["last"]["sides"]["Over"]["cls"] == "A" and pros["n"] == 1


def test_previous_does_not_link_across_kinds(tmp_path, doc):
    d = copy.deepcopy(doc)
    BK.write(tmp_path, d, "20261210T220000Z", "reconstruído")
    f, recs = BK.write(tmp_path, d, "20261210T230000Z", "prospectivo")
    assert all(r["revisa"] is None and r["estado"] == "nova" for r in recs)       # antes: 'mantida' apontando para a reconstrução


def test_summary_general_is_prospective_only():
    A = pd.DataFrame([dict(played=True, hit=True, sport_cls="A", kind="prospectivo", mechanism="m", errors=[], f_hist=0.7, integrated=None, ret_unit=None, p_house=None),
                      dict(played=True, hit=False, sport_cls="A", kind="reconstruído", mechanism="m", errors=[], f_hist=0.7, integrated=None, ret_unit=None, p_house=None)])
    S = BK.summarize(A)
    assert S["geral"]["n"] == 1 and S["geral"]["hits"] == 1 and S["reconstruído (à parte)"]["n"] == 1


def test_ai_audit_dedup_per_temporal():
    AI = pd.DataFrame([dict(key="k", player_id=1, game_id="g", temporal="prospectivo", interpreted_utc="2026-12-10T21:00:00Z", imported_utc=None,
                            category="acerto pelo mecanismo previsto", hit=True, real=10.0, risk_text_match=False),
                       dict(key="k", player_id=1, game_id="g", temporal="reconstruído", interpreted_utc="2026-12-11T12:00:00Z", imported_utc=None,
                            category="erro de interpretação", hit=False, real=10.0, risk_text_match=False)])
    S = BK.summarize_v11(None, AI)
    assert S["ia_teses: prospectivo"]["n"] == 1 and S["ia_teses: reconstruído"]["n"] == 1   # antes: a reconstrução apagava o prospectivo


def test_reconstructed_ai_never_reaches_prospective_doc(doc):
    d = copy.deepcopy(doc)
    d.update(kind="prospectivo", edition_stamp="20261210T230000Z")
    gm, pl = d["games"][0], d["games"][0]["players"][0]
    m = next(iter(pl["metrics"]))
    key = f"{d['target_date']}|{gm['id']}|{pl['pid']}|{m}"
    rec = dict(etapa="esporte", mode=d["mode"], edition_stamp="20261210T220000Z", kind="reconstruído", items=[dict(key=key, x=1)])
    PK.merge_ai(d, [rec])
    assert "ai_prev" not in pl["metrics"][m] and "ai" not in pl["metrics"][m]
    rec["kind"] = "prospectivo"
    PK.merge_ai(d, [rec])
    assert "ai_prev" in pl["metrics"][m]


# ------------------------------------------------------------------ 4. CLV ligado ao evento da tese
def test_clv_ignores_other_event_of_same_player(tmp_path):
    _cap(tmp_path, "20261210T220000Z", dict(fanduel=_bk(14.5, "-110")), dict(fanduel=_bk(14.5, "-110")))
    ev = dict(eventID="E9", status=dict(startsAt="2026-12-12T00:00:00Z"), players=dict(P1=dict(name="Jogador Teste")),
              odds=json.loads((tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T220000Z.json").read_text())["data"][0]["odds"])
    for o in ev["odds"].values():
        o["bookOverUnder"] = "30.5"
    (tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T230000Z.json").write_text(json.dumps(dict(fetched_at_utc="2026-12-10T23:00:00+00:00", data=[ev])))
    A = pd.DataFrame([dict(player="Jogador Teste", metric="pts", side="Over", market_line=14.5, start_utc="2026-12-11T00:00:00+00:00")])
    out = BK.clv(A, tmp_path)
    assert out.close_line.iloc[0] == 14.5 and out.clv_line.iloc[0] == 0      # antes: 30.5 do jogo seguinte (CLV −16)


# ------------------------------------------------------------------ 5. zonas (pbp ESPN) e calendário dos adversários — descritivos, sem vazamento
import zonas as ZZ  # noqa: E402
import dossier as DS  # noqa: E402

INV = {v: k for k, v in ZZ.ESPN_NBA.items()}


def _pbp_cache(p, root):
    """Cache ESPN sintético a partir do box: um arremesso por FGA, 3 pontos de canto para os jogadores pares, frontal para os ímpares."""
    d = root / "pbp" / "2026-27"
    d.mkdir(parents=True)
    G, S, PL = [], [], []
    for (gid0, dt), x in p.groupby(["game_id", "game_date"]):
        gid = f"{gid0}{dt:%m%d}"   # o box sintético repete o game_id no dia da rodada; na ESPN cada jogo tem id próprio
        h = x[x.home.astype(bool)].team_id.iloc[0]
        a = x[~x.home.astype(bool)].team_id.iloc[0]
        G.append(dict(game_id="e" + gid, date=str(x.game_date.iloc[0].date()), home=INV[int(h)], away=INV[int(a)], home_id=str(h - 1610612700), away_id=str(a - 1610612700)))
        seq = 0
        for r in x.itertuples():
            PL.append(dict(game_id="e" + gid, team_id=str(r.team_id - 1610612700), athlete=str(r.player_id + 5000000), name=f"Jogador {r.player_id}", pos="G", starter=True, dnp=False))
            for k in range(int(r.fga)):
                seq += 1
                three = k < r.fg3a
                made = int(k < r.fg3m) if three else int(k - r.fg3a < r.fgm - r.fg3m)
                xx, yy = ((2, 3) if r.player_id % 2 == 0 else (25, 26)) if three else ((25, 2) if k % 2 else (25, 16))
                S.append(dict(game_id="e" + gid, seq=seq, period=1, clock="1:00", team_id=str(r.team_id - 1610612700), type="Jump Shot",
                              athlete=str(r.player_id + 5000000), made=made, value=3 if three else 2, x=xx, y=yy,
                              text=("makes" if made else "misses") + (" 24-foot three point jumper" if three else " jumper")))
    for kind, rows in (("games", G), ("shots", S), ("players", PL)):
        pd.DataFrame(rows).to_csv(d / f"{kind}_0semente.csv.gz", index=False)
    return root / "pbp"


@pytest.fixture(scope="module")
def zenv(env, tmp_path_factory):
    root = tmp_path_factory.mktemp("zon")
    p = pd.read_parquet(env["p"])
    p["player_name"] = p.player_id.map(lambda i: f"Jogador {i}")
    p.to_parquet(root / "players.parquet")
    return dict(p=p, pp=root / "players.parquet", pbp=_pbp_cache(p, root))


def test_zones_link_profile_and_no_leak(zenv):
    p = zenv["p"].rename(columns={"minutes_numeric": "mins"})
    zn = ZZ.Zones(zenv["pbp"], p, "2026-12-10", "2026-27")
    assert zn.ok and zn.cover["jogadores_casados"] > 0.9
    assert zn.S.date.max() < pd.Timestamp("2026-12-10")                       # jogo do dia (box com 999) não entra
    pid = int(p.player_id.iloc[0])
    pr = zn.player(pid)
    pre = p[(p.player_id == pid) & (p.game_date < "2026-12-10")]
    assert pr["n"] == int(pre.fga.sum())                                     # todo arremesso do box casado (pelo vetor, não só nome)
    three = {z["z"]: z for z in pr["zonas"]}
    assert (three["c3_a"]["share"] or 0) + (three["ab3"]["share"] or 0) > 0  # canto (x < 25) ou frontal conforme a coordenada


def test_defense_profile_uses_opponents_shots_only(zenv):
    p = zenv["p"].rename(columns={"minutes_numeric": "mins"})
    zn = ZZ.Zones(zenv["pbp"], p, "2026-12-10", "2026-27")
    tid = int(p.team_id.iloc[0])
    d = zn.defense(tid)
    pre = p[(p.game_date < "2026-12-10") & (p.opp_team_id == tid)]
    assert d["arremessos"] == int(pre.fga.sum())                             # arremessos dos ADVERSÁRIOS contra ela (nunca os dela)
    c = ZZ.compat(zn.player(int(p[p.team_id != tid].player_id.iloc[0])), d)
    assert c and all("leitura" in r for r in c["zonas"]) and "multiplicador" in c["txt"]


def test_dossier_attaches_zones_and_agenda(env, zenv):
    now = datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc)
    d = DS.build(zenv["pp"], env["t"], env["rec"], env["day"], None, "T30", now=now, names=env["names"], pbp_dir=zenv["pbp"])
    gm = d["games"][0]
    assert all("defesa_zonas" in t for t in gm["teams"].values())
    pl = next(q for q in gm["players"] if q.get("metrics"))
    assert pl["zonas"]["compat"] is not None
    ag = pl["metrics"]["pts"]["agenda"]
    assert ag["temporada"]["adv_rel"] is not None and "não causa" in ag["txt"]
    it = PK.sport_item(gm, pl, "pts", pl["metrics"]["pts"], d["target_date"])
    assert it["zonas"]["compat"] and it["adversarios_anteriores"]["L5"]
    assert PK.sport_item(gm, pl, "reb", pl["metrics"]["reb"], d["target_date"])["zonas"] is None   # rebote não usa zonas de arremesso
    # sem cache: a camada segue sem zonas (fonte complementar ausente não interrompe)
    d0 = DS.build(zenv["pp"], env["t"], env["rec"], env["day"], None, "T30", now=now, names=env["names"], pbp_dir="/nao/existe")
    assert "zonas" not in d0["games"][0]["players"][0] and d0["sources"]["zonas"].startswith("cache")


def test_zones_link_with_name_registry_when_box_has_no_names(zenv):
    p = zenv["p"].rename(columns={"minutes_numeric": "mins"}).drop(columns=["player_name"])
    names = {int(i): f"Jogador {i}" for i in p.player_id.unique()}
    zn = ZZ.Zones(zenv["pbp"], p, "2026-12-10", "2026-27", names=names)
    assert zn.cover["jogadores_casados"] > 0.9 and zn.player(int(p.player_id.iloc[0]))["n"] > 0


# ------------------------------------------------------------------ 6. auditoria do ChatGPT (09/12): regressões dos pontos confirmados
def test_three_without_coordinates_is_unknown_not_above_the_break():
    S = pd.DataFrame([dict(type="Jump Shot", text="misses 26-foot three point jumper", x=-214748340, y=-214748365, made=0),
                      dict(type="Jump Shot", text="makes three point jumper", x=None, y=None, made=1),
                      dict(type="Jump Shot", text="makes 25-foot three point jumper", x=25, y=26, made=1),
                      dict(type="Jump Shot", text="misses jumper", x=None, y=None, made=0)])
    z = ZZ.classify(S).zone.tolist()
    assert z == ["desconhecida", "desconhecida", "ab3", "desconhecida"]
    assert "aproxima" in ZZ.LBL["garrafao"]                                     # faixa radial, não o garrafão geométrico


def _dz(freq, eff, n=200, n_fg=None):
    return dict(z="aro", lbl="aro", n=n, n_ref=n, n_ref_fg=n if n_fg is None else n_fg, freq_rel=freq, eff_pp=eff)


def test_compatibility_separates_volume_efficiency_mixed_and_insufficient():
    M = ZZ._mark
    assert M(_dz(1.2, 0.05)) == "cede volume e eficiência"
    assert M(_dz(1.2, -0.05)).startswith("misto")                              # cede volume mas restringe a conversão ≠ favorável
    assert M(_dz(0.8, 0.05)).startswith("misto")
    assert M(_dz(1.2, None)) == "cede volume (eficiência sem referência)"       # eficiência ausente nunca vira zero
    assert M(_dz(None, None)) == "informação insuficiente"
    assert M(_dz(1.2, 0.05, n=10)) == "informação insuficiente"
    prof = dict(zonas=[dict(z=k, lbl=k, share=s, share_l10=s, fg=0.5, fg_liga=0.5) for k, s in (("aro", 0.5), ("c3_a", 0.3), ("ab3", 0.2))])
    dfn = dict(zonas=[dict(_dz(1.2, -0.05), z="aro"), dict(_dz(1.2, None), z="c3_a"), dict(_dz(0.8, -0.05), z="ab3")]
               + [dict(_dz(None, None), z=k) for k in ZZ.ZONES if k not in ("aro", "c3_a", "ab3")])
    c = ZZ.compat(prof, dfn)
    assert c["peso_cede"] == 0 and c["peso_misto"] == pytest.approx(0.5) and c["peso_restringe"] == pytest.approx(0.2)
    assert c["peso_insuficiente"] == pytest.approx(0.3)
    assert ZZ.vulnerabilities(dfn, [], {}) == []                                # misto e sem referência não viram vulnerabilidade


def _zobj(S):
    z = ZZ.Zones.__new__(ZZ.Zones)
    z.ok, z.S, z._def = True, S, {}
    return z


def test_defense_excludes_opponents_without_reference_from_denominators():
    rows = []
    # time 2: hábito longo contra outros times (50% aro), e 10 arremessos contra o time 1, todos no aro
    for g in range(250):
        rows.append(dict(game_id=f"h{g // 10}", team=2, opp=9, zone="aro" if g % 2 else "ab3", made=1, pts=2))
    rows += [dict(game_id="d1", team=2, opp=1, zone="aro", made=1, pts=2) for _ in range(10)]
    # time 3: sem hábito (só 5 arremessos fora do jogo contra o time 1) e 90 arremessos frontais contra o time 1
    rows += [dict(game_id="h3", team=3, opp=9, zone="aro", made=0, pts=0) for _ in range(5)]
    rows += [dict(game_id="d2", team=3, opp=1, zone="ab3", made=0, pts=0) for _ in range(90)]
    d = _zobj(pd.DataFrame(rows)).defense(1)
    z = {r["z"]: r for r in d["zonas"]}
    assert d["arremessos"] == 100 and d["arremessos_com_referencia"] == 10
    assert z["aro"]["freq_rel"] == pytest.approx(2.0)                          # 10 no aro / esperado 5: só o adversário com referência
    assert z["ab3"]["n"] == 90 and z["ab3"]["n_ref"] == 0 and z["ab3"]["cobertura_ref"] == 0   # os 90 do time 3 não entram em nada
    assert z["ab3"]["freq_rel"] == 0 and ZZ._mark(z["ab3"]) == "informação insuficiente"      # sem amostra com referência: não "restringe"


def test_rank_ignores_zones_below_sample_limit():
    z = _zobj(None)
    z._def = {1: dict(zonas=[dict(z=k, n_ref=200, freq_rel=1.1) for k in ZZ.ZONES]),
              2: dict(zonas=[dict(z=k, n_ref=5, freq_rel=3.0) for k in ZZ.ZONES])}
    r, n = z.ranks([1, 2])
    assert n == 2 and r[1]["aro"] == 1 and 2 not in r                         # 5 arremessos não lideram o ranking


def test_agenda_requires_minimum_opponent_coverage():
    import history as H
    fr = pd.DataFrame(dict(pts=[20.0] * 20, mins=[30.0] * 20, oppr_pts=[1.0] * 15 + [None, None, 1.1, None, 1.1]))
    ag = H.agenda(fr, "pts")
    assert ag["cobertura_ok"] is False and "L5_var" not in ag and "insuficiente" in ag["txt"]
    fr["oppr_pts"] = [1.0] * 15 + [1.1] * 5
    fr.loc[15:, "pts"] = 24.0
    ag = H.agenda(fr, "pts")
    assert ag["cobertura_ok"] and ag["L5_por36_var"] is not None and ag["L5_min_var"] == 0
    assert "não é efeito individual" in ag["txt"] and "Exposição: minutos" in ag["txt"]


def test_alt_line_without_own_timestamp_has_unknown_age(tmp_path):
    bk = _bk(14.5, "-110", [(12.5, "+150")])
    for a in bk["altLines"]:
        a.pop("lastUpdatedAt")
    _cap(tmp_path, "20261210T225000Z", dict(fanduel=bk), dict(fanduel=_bk(14.5, "-110")))
    MK, x, mk = _mk_read(tmp_path)
    z = {r["L"]: r for r in mk["ladder"]}[12.5]
    assert z["best_over"] is None and any("desconhecida" in e["motivo"] for e in z["excl_over"])   # não herda a hora da principal


def test_future_timestamp_and_invalid_price_are_not_executable(tmp_path):
    _cap(tmp_path, "20261210T225000Z", dict(fanduel=_bk(14.5, "+130", upd="2026-12-10T23:30:00Z"), draftkings=_bk(14.5, "+50")),
         dict(fanduel=_bk(14.5, "-110"), draftkings=_bk(14.5, "-110")))
    MK, x, mk = _mk_read(tmp_path)
    z = {r["L"]: r for r in mk["ladder"]}[14.5]
    assert z["best_over"] is None
    assert any("futuro" in e["motivo"] for e in z["excl_over"])
    fd = next(b for b in mk["books"] if b["book"] == "fanduel")
    assert fd["nv_over"] is None                                               # sem margem só com os dois lados executáveis


def test_under_only_market_is_read(tmp_path):
    ev = dict(eventID="E1", status=dict(startsAt="2026-12-11T00:00:00Z"), players=dict(P1=dict(name="Jogador Teste")),
              odds=dict(u1=dict(oddID="under1", betTypeID="ou", periodID="game", statID="points", sideID="under", statEntityID="P1",
                                bookOverUnder="14.5", bookOdds="-110", byBookmaker=dict(fanduel=_bk(14.5, "-120")))))
    (tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T225000Z.json").write_text(json.dumps(dict(fetched_at_utc="2026-12-10T22:50:00+00:00", data=[ev])))
    MK, x, mk = _mk_read(tmp_path)
    z = {r["L"]: r for r in mk["ladder"]}[14.5]
    assert mk["available"] and z["best_under"] == pytest.approx(1.833, abs=0.01) and z["best_over"] is None


def test_clv_uses_event_id_and_is_unavailable_when_ambiguous(tmp_path):
    _cap(tmp_path, "20261210T220000Z", dict(fanduel=_bk(14.5, "-110")), dict(fanduel=_bk(14.5, "-110")))
    raw = json.loads((tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T220000Z.json").read_text())
    ev = copy.deepcopy(raw["data"][0])
    ev["eventID"] = "E2"
    for o in ev["odds"].values():
        o["bookOverUnder"] = "16.5"
    (tmp_path / "BDH_2026-12-10_ODDS_RAW_20261210T221000Z.json").write_text(json.dumps(dict(fetched_at_utc="2026-12-10T22:10:00+00:00", data=[ev])))
    A = pd.DataFrame([dict(player="Jogador Teste", metric="pts", side="Over", market_line=14.5, start_utc="2026-12-11T00:00:00+00:00", market_event="E1"),
                      dict(player="Jogador Teste", metric="pts", side="Over", market_line=14.5, start_utc="2026-12-11T00:00:00+00:00", market_event=None),
                      dict(player="Jogador Teste", metric="pts", side="Over", market_line=14.5, start_utc=None, market_event=None)])
    out = BK.clv(A, tmp_path)
    assert out.close_line.iloc[0] == 14.5                                      # pelo eventID da oferta da tese
    assert out.close_line.iloc[1:].isna().all()  # dois eventos no mesmo horário/nome: CLV indisponível


def test_quote_age_rechecked_at_import():
    F = {"linha_principal": 14.5, "melhor_atual_over_14.5": 1.91, "idade_melhor_atual_over_14.5_min": 20,
         "melhor_atual_under_14.5": 1.91, "idade_melhor_atual_under_14.5_min": 5}
    now = datetime(2026, 12, 10, 23, 15, tzinfo=timezone.utc)
    r = PK.price_age_at_import(F, "2026-12-10T23:00:00+00:00", now)
    assert r["idade_over_na_importacao_min"] == 35 and r["executavel_over_na_importacao"] is False   # válida no pacote, vencida na importação
    assert r["executavel_under_na_importacao"] is True
    F["idade_melhor_atual_under_14.5_min"] = None
    assert PK.price_age_at_import(F, "2026-12-10T23:00:00+00:00", now)["executavel_under_na_importacao"] is False


def test_compat_text_never_shows_unknown_efficiency_as_zero():
    prof = dict(zonas=[dict(z="aro", lbl="aro", share=0.6, share_l10=0.6, fg=0.6, fg_liga=0.6)])
    dfn = dict(zonas=[dict(_dz(1.2, None), z="aro")] + [dict(_dz(None, None), z=k) for k in ZZ.ZONES if k != "aro"])
    t = ZZ.compat(prof, dfn)["txt"]
    assert "FG sem referência" in t and "+0.0 p.p." not in t
