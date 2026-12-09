"""INTEL-1.1 (Eduardo 07/12, P0/P1): triagem de todo o universo, independência da leitura esportiva, combinados, regimes,
idade das cotações, linhas reais com melhor preço/casa/horário, tese estruturada da IA e sua auditoria, contexto qualitativo."""
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_intel import _resp, _valid_sport, doc, env  # noqa: E402,F401 — mesmas bases sintéticas

import book as BK  # noqa: E402
import contexto as CX  # noqa: E402
import history as H  # noqa: E402
import pack as PK  # noqa: E402
import regime as RG  # noqa: E402
import run as RUN  # noqa: E402
import triage as TR  # noqa: E402

ED = datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc)


def test_combos_are_sum_of_same_game(doc):
    for gm in doc["games"]:
        for pl in gm["players"]:
            M = pl.get("metrics") or {}
            if "pra" in M:
                v = np.array(M["pts"]["vals"]) + np.array(M["reb"]["vals"]) + np.array(M["ast"]["vals"])
                assert np.allclose(v, M["pra"]["vals"]) and M["pra"]["combo"] is True
                assert set(pl["combo_dep"]["pra"]["corr"]) == {"pts×reb", "pts×ast", "reb×ast"}
                assert M["pra"]["refs"]["v71_mean"] is None               # combinado sem modelo probabilístico
                return
    pytest.fail("nenhum combinado calculado")


def test_triage_covers_universe_and_ignores_market_and_engine(env, doc):
    d0 = copy.deepcopy(doc)
    a = TR.run(d0)
    n = sum(len(pl.get("metrics") or {}) for gm in d0["games"] for pl in gm["players"])
    assert len(a) >= n and {v["decision"] for v in a.values()} <= {"aprofundar", "triagem", "sem leitura"}
    assert all(v["reason"] for v in a.values() if v["decision"] == "sem leitura")
    d1 = copy.deepcopy(doc)
    RUN.apply_market(d1, env["day"], ED)                                  # com mercado
    for gm in d1["games"]:
        for pl in gm["players"]:
            for x in (pl.get("metrics") or {}).values():
                x["refs"]["sel"] = dict(side="Over", line=1.5, chance=0.9, klass="A")   # e com seleção do V7.1
    assert TR.run(d1) == a                                                # a triagem não muda
    cov = TR.coverage(a)
    assert cov["universo"] == len(a) and cov["aprofundados"] + cov["triados"] + cov["sem_leitura"] == len(a)


def test_sport_pack_has_no_motor_and_lists_everything(env, doc):
    d = copy.deepcopy(doc)
    RUN.apply_market(d, env["day"], ED)
    pk = PK.build_sport(d)
    txt = json.dumps(dict(i=pk["items"], t=pk["triagem"]), ensure_ascii=False)
    for k in ('"v3"', '"v71_media"', '"selecao_v71"', '"e1_min"', '"v71_p_nos_niveis"', '"odd'):
        assert k not in txt, k
    assert "14" not in pk["questions"] and "15" not in pk["questions"]
    listed = len(pk["items"]) + len(pk["triagem"]["linhas"]) + len([r for r in pk["sem_leitura"]["linhas"] if not r[0].endswith("|*")])
    assert listed == pk["n_universo"]
    assert pk["cobertura"]["universo"] == pk["n_universo"]


def test_tese_and_triage_validation(env, doc, tmp_path):
    d = copy.deepcopy(doc)
    d["edition_stamp"] = "20261210T230000Z"
    BK.write(tmp_path, d, d["edition_stamp"], "prospectivo")
    pk = PK.build_sport(d)
    pf = tmp_path / "e.json"
    pf.write_text(json.dumps(H.clean(pk)))
    good = _valid_sport(pk["items"][0])
    bad = _valid_sport(pk["items"][1], 1)
    bad["tese"] = dict(lado="Acima", nivel=3, mecanismo_principal="sorte", direcoes={})
    r = _resp(pk, [good, bad])
    tk = pk["triagem"]["linhas"][0][0]
    r["triagem"] = dict(revisada=True, excecoes=[dict(key=tk, decisao="aprofundar", lado="Under", nivel=7.5, mecanismo="exposição",
                                                      motivo="minutos caíram desde a mudança de função"),
                                                 dict(key="x|y", decisao="aprofundar", lado="Over", nivel=1.5, mecanismo="exposição", motivo="motivo longo o bastante")])
    rf = tmp_path / "r.json"
    rf.write_text(json.dumps(r))
    fo, rec = PK.import_response(pf, rf, tmp_path, now=ED)
    j = " ".join(rec["rejected"])
    assert rec["accepted"] == 1 and "tese.lado" in j and "mecanismo_principal" in j and "fora da lista" in j
    assert rec["triagem"]["excecoes"][0]["key"] == tk and rec["horarios"]["importacao_utc"].startswith("2026-12-10T23")
    assert tk in RUN.deepen_requests(tmp_path, d["target_date"])         # próxima edição aprofunda o caso pedido
    pk2 = PK.build_sport(d, force={tk})
    assert tk in {i["key"] for i in pk2["items"]}


def test_market_pack_age_measured_at_generation(env, doc, tmp_path):
    d = copy.deepcopy(doc)
    d["edition_stamp"] = "20261210T103900Z"
    RUN.apply_market(d, env["day"], datetime(2026, 12, 10, 10, 39, tzinfo=timezone.utc))
    k = next(PK._key(d["target_date"], gm, pl, m) for gm, pl, m, x in PK._iter(d) if (x.get("market") or {}).get("available"))
    rec = dict(pack_id="p", record_file="IA.json", imported_utc="2026-12-10T16:12:00+00:00", items=[dict(key=k, conclusao_esportiva="c")])
    late = datetime(2026, 12, 10, 16, 12, tzinfo=timezone.utc)
    mp = PK.build_market(d, rec, now=late)                                # sem reler: cotação da manhã, idade medida às 16h12
    F = mp["items"][0]["fatos"]
    assert F["idade_cotacao_min"] > 300 and F["desatualizada"] is True and "odd_consenso_fonte_nao_e_preco_over" in F and "odd_over" not in F
    d2 = copy.deepcopy(d)
    mp2 = PK.build_market(d2, rec, refresh=lambda keys: RUN.apply_market(d2, env["day"], datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc), keys),
                          now=datetime(2026, 12, 10, 23, 0, tzinfo=timezone.utc))
    F2 = mp2["items"][0]["fatos"]
    assert F2["captura_utc"] > F["captura_utc"] and F2["idade_cotacao_min"] == 60   # releu a coleta das 22h
    assert mp2["horarios"]["coletas_relidas"] and mp2["horarios"]["importacao_esportiva_utc"] == rec["imported_utc"]
    ln = mp2["items"][0]["mercado"]["linhas"]
    assert all("eval_over" in z and "best_over_book" in z for z in ln)


def test_ai_audit_categories():
    C = lambda e, p, f: dict(exposicao=[30, 30, e], oportunidade=[1, 1, "normal"], participacao=[1, 1, p], eficiencia=[1, 1, f],   # noqa: E731
                             adversario=["—", "—", "sem dado"], roteiro=["—", 3, "normal"])
    tz = dict(lado="Over", nivel=20.5, mecanismo_principal="participação", direcoes=dict(exposicao="estável", oportunidade="estável",
              participacao="sobe", eficiencia="estável"), contradicoes=["eficiência abaixo do habitual pode derrubar"], criterios_invalidacao=["menos minutos"])
    assert BK.classify_ai(tz, C("normal", "acima", "normal"), 25, True)[0] == "acerto com mecanismo observado compatível"
    assert BK.classify_ai(tz, C("acima", "normal", "acima"), 25, True)[0] == "acerto por mecanismo diferente"
    # palavra-chave no texto livre não basta: sem declaração estruturada do componente, é erro (e fica só a marcação de referência)
    assert BK.classify_ai(tz, C("normal", "normal", "abaixo"), 15, True)[0] == "erro de produção ou eficiência"
    assert BK.risk_text_match(tz, C("normal", "normal", "abaixo")) is True
    tzr = dict(tz, riscos_componentes=["eficiencia"])
    assert BK.classify_ai(tzr, C("normal", "normal", "abaixo"), 15, True)[0] == "risco previamente sinalizado que se concretizou"
    # roteiro: margem final elástica não comprova o roteiro previsto
    tzs = dict(tz, mecanismo_principal="roteiro")
    Cr = C("normal", "normal", "normal")
    Cr["roteiro"] = ["—", 25, "elástico"]
    assert BK.classify_ai(tzs, Cr, 25, True)[0] == "mecanismo não verificável com os dados disponíveis"
    assert BK.classify_ai(dict(tz, contradicoes=[], criterios_invalidacao=[]), Cr, 15, True)[0] == "mecanismo não verificável com os dados disponíveis"
    tz2 = dict(tz, contradicoes=[], criterios_invalidacao=[])
    assert BK.classify_ai(tz2, C("abaixo", "normal", "normal"), 15, True)[0] == "erro de antecipação do contexto"
    assert BK.classify_ai(tz2, C("normal", "abaixo", "normal"), 15, True)[0] == "erro de interpretação da função ou participação"
    assert BK.classify_ai(tz2, C("normal", "normal", "abaixo"), 15, True)[0] == "erro de produção ou eficiência"
    assert BK.classify_ai(tz2, C("normal", "normal", "normal"), 15, True)[0] == "variância dentro do comportamento habitual"
    assert BK.classify_ai(tz2, {}, None, False)[0] == "erro de antecipação do contexto"


def test_regime_detects_role_change_by_mechanism():
    n = 30
    rng = np.random.default_rng(3)
    mins = np.r_[rng.normal(22, 2, 20), rng.normal(33, 2, 10)]
    fr = pd.DataFrame(dict(game_date=pd.date_range("2026-10-21", periods=n), game_id=[f"g{i}" for i in range(n)], season_label="2026-27",
                           mins=mins, starter=np.r_[np.zeros(20), np.ones(10)], fga=mins / 2, fta=mins / 10, fg3a=mins / 6, ast=mins / 9, reb=mins / 5,
                           pts=mins / 1.6, fg3m=mins / 15, t_fga=88.0, glen=48.0))
    fr["tsa"] = fr.fga + 0.44 * fr.fta
    fr["reb_opp"], fr["ast_opp"] = fr.mins * 1.8, fr.mins * 0.8
    reg = RG.detect(fr, today=dict(starter=True))
    kinds = {c["kind"]: c for c in reg["changes"]}
    assert "titularidade" in kinds and kinds["titularidade"]["start"] == "10/11/26" and kinds["titularidade"]["current"].startswith("vigente")
    assert "minutos" in kinds and kinds["minutos"]["n_post"] == 10
    rv = RG.regime_view(fr, reg, dict(pts=[20.5, None]))
    assert rv["metrics"]["pts"]["parts"]["exposicao"] > 0.3          # a mudança vem da exposição, não da conversão
    flat = fr.assign(mins=30.0, starter=1.0)
    assert not [c for c in RG.detect(flat)["changes"] if c["kind"] in ("minutos", "titularidade")]


def test_context_import_never_changes_projections(env, doc, tmp_path):
    f = tmp_path / "ctx.json"
    f.write_text(json.dumps(dict(etapa="contexto", target_date="2026-12-10", interpreter="ChatGPT teste", items=[
        dict(equipe="", jogador="Casa 0", tipo="restrição de minutos", status="esperado", fonte="beat writer", url="https://x",
             publicado_utc="2026-12-10T18:00:00Z", informacao="Treinador disse que ele jogará cerca de 24 minutos.",
             interpretacao="Exposição menor que a habitual.", confianca="média", consequencias=["menos minutos"]),
        dict(jogador="Casa 0", tipo="boato", status="certeza", fonte="x", informacao="y", interpretacao="z")])))
    fo, rec = CX.import_file(f, tmp_path, now=ED)
    assert rec["accepted"] == 1 and len(rec["rejected"]) == 1
    with pytest.raises(SystemExit):
        CX.import_file(f, tmp_path, now=ED)
    assert CX.load(tmp_path, "2026-12-10", before=datetime(2026, 12, 10, 22, 0, tzinfo=timezone.utc)) == []   # não antecipa a edição anterior
    d = copy.deepcopy(doc)
    before = json.dumps([pl.get("metrics") for gm in d["games"] for pl in gm["players"]], default=str)
    CX.attach(d, CX.load(tmp_path, "2026-12-10"))
    assert json.dumps([pl.get("metrics") for gm in d["games"] for pl in gm["players"]], default=str) == before
    it = PK.sport_item(d["games"][0], next(pl for pl in d["games"][0]["players"] if pl["n"] == "Casa 0" and pl.get("metrics")), "pts",
                       next(pl for pl in d["games"][0]["players"] if pl["n"] == "Casa 0")["metrics"]["pts"], d["target_date"])
    assert it["contexto_qualitativo"] and it["contexto_qualitativo"][0]["status"] == "esperado"


def test_v71_no_longer_sets_sport_class(doc):
    for gm in doc["games"]:
        for pl in gm["players"]:
            for x in (pl.get("metrics") or {}).values():
                for s in ("Over", "Under"):
                    for f in x["thesis"][s]["flags"]:
                        if f["k"] in ("V7.1", "V3 minutos"):
                            assert f["w"] == "M"


def test_alt_lines_parsed_and_counted_apart():
    import market as MK
    bo = dict(odds="-110", overUnder="14.5", lastUpdatedAt="2026-12-10T21:00:00Z",
              altLines=[dict(odds="-200", overUnder="12.5", available=True), dict(odds="+150", overUnder="17.5", available=True),
                        dict(odds="-110", overUnder="14.5"), dict(odds="+300", overUnder="20.5", available=False)])
    uo = dict(odds="-110", overUnder="14.5", altLines=[dict(odds="+160", overUnder="12.5"), dict(odds="-190", overUnder="17.5")])
    bl = {b["line"]: b for b in MK.book_lines("fanduel", bo, uo)}
    assert sorted(bl) == [12.5, 14.5, 17.5] and not bl[14.5]["alt"] and bl[12.5]["alt"]          # indisponível (20.5) fica fora
    assert bl[12.5]["over"] == pytest.approx(1.5) and bl[12.5]["under"] == pytest.approx(2.6)
    assert [b["line"] for b in MK.book_lines("x", dict(odds="-110", overUnder="10.5"), {})] == [10.5]   # sem altLines: só a principal


# ------------------------------------------------------------------ regressões da auditoria do PR 56 (mercado)
def _ou(side, line, odds, books, opp):
    return dict(oddID=f"{side}1", betTypeID="ou", periodID="game", statID="points", sideID=side, statEntityID="P1", opposingOddID=opp,
                bookOverUnder=str(line), bookOdds=odds, byBookmaker=books)


def _cap(day, stamp, over_books, under_books, line=14.5):
    ev = dict(eventID="E1", status=dict(startsAt="2026-12-11T00:00:00Z"), players=dict(P1=dict(name="Jogador Teste")),
              odds=dict(o1=_ou("over", line, "-110", over_books, "u1"), u1=_ou("under", line, "-110", under_books, "o1")))
    t = datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    (day / f"BDH_2026-12-10_ODDS_RAW_{stamp}.json").write_text(json.dumps(dict(fetched_at_utc=t.isoformat(), data=[ev])))


def _mk_read(day, ed=ED):
    import market as MK
    x = dict(vals=[12, 15, 16, 10, 20, 14, 13, 18, 11, 17], matrix=[],
             identity=dict(windows=dict(temporada=dict(med=14.5, mean=14.6), L10=dict(med=14.5), L5=dict(mean=15))))
    C = MK.captures(day, before=ed)
    return MK, x, MK.read(C, dict(n="Jogador Teste"), "pts", x, "2026-12-11T00:00:00+00:00", ed)


def _bk(o_line, o_odds, alts=(), upd="2026-12-10T22:50:00Z", available=True):
    return dict(odds=o_odds, overUnder=str(o_line), available=available, lastUpdatedAt=upd,
                altLines=[dict(odds=od, overUnder=str(ln), available=True, lastUpdatedAt=upd) for ln, od in alts])


def test_withdrawn_line_and_older_higher_price_not_current(tmp_path):
    # 20h: fanduel Over 12.5 a +150 (2,50) e Over 14.5 a +120 (2,20); 22h: 12.5 retirada, 14.5 caiu para -110 (1,91)
    _cap(tmp_path, "20261210T200000Z", dict(fanduel=_bk(14.5, "+120", [(12.5, "+150")], upd="2026-12-10T19:55:00Z")),
         dict(fanduel=_bk(14.5, "-140", upd="2026-12-10T19:55:00Z")))
    _cap(tmp_path, "20261210T220000Z", dict(fanduel=_bk(14.5, "-110")), dict(fanduel=_bk(14.5, "-110")))
    MK, x, mk = _mk_read(tmp_path)
    lad = {z["L"]: z for z in mk["ladder"]}
    assert lad[12.5]["in_last"] is False and lad[12.5]["best_over"] is None and lad[12.5]["hist_over"] == pytest.approx(2.5)
    assert lad[14.5]["best_over"] == pytest.approx(1.909, abs=0.01) and lad[14.5]["hist_over"] == pytest.approx(2.2)   # preço maior antigo fica no histórico
    assert lad[14.5]["best_over_age"] == 10                                  # idade da própria cotação (22h50 → edição 23h; INTEL-1.2: > 30 min deixa de ser executável)
    sv = MK.side_view(mk, x, "Over", 14.5, "B")
    assert 12.5 not in sv["offered"] and sv["exec_line"] == 14.5 and sv["exec_odd"] == pytest.approx(1.909, abs=0.01) and sv["exec_book"] == "fanduel"


def test_under_only_alternative_and_unavailable_side(tmp_path):
    # draftkings: Under 16.5 só no Under (sem Over na linha); Over principal indisponível
    _cap(tmp_path, "20261210T220000Z",
         dict(draftkings=_bk(14.5, "-110", available=False)),
         dict(draftkings=dict(_bk(14.5, "-110"), altLines=[dict(odds="+105", overUnder="16.5", available=True, lastUpdatedAt="2026-12-10T22:50:00Z")])))
    MK, x, mk = _mk_read(tmp_path)
    lad = {z["L"]: z for z in mk["ladder"]}
    assert 16.5 in lad and lad[16.5]["best_under"] == pytest.approx(2.05) and lad[16.5]["best_over"] is None     # alternativa só do Under entra
    assert lad[14.5]["best_over"] is None and lad[14.5]["best_under"] is not None                                # lado indisponível sem preço
    b = next(b for b in mk["books"] if b["line"] == 14.5)
    assert b["over"] is None and b["nv_over"] is None and mk["nv_over"] is None       # sem margem só com os dois lados válidos da mesma casa
    sv_o = MK.side_view(mk, x, "Over", 15.5, "B")
    assert sv_o["offered"] == [] and sv_o["exec_odd"] is None                         # Over não é "oferecido" sem preço válido do Over
    sv_u = MK.side_view(mk, x, "Under", 15.5, "B")
    assert sv_u["offered"] == [16.5] and sv_u["exec_line"] == 16.5
    assert all(sc["line"] == 16.5 for sc in sv_u["scenarios"])                        # equilíbrio na linha do preço, não na principal
    assert "Under 16.5 a 2.05 (draftkings" in sv_u["answers"]["23"]


# ------------------------------------------------------------------ regressões da auditoria do PR 56 (integridade, cobertura, auditoria)
def test_pack_sha_binds_exact_pack(env, doc, tmp_path):
    d = copy.deepcopy(doc)
    d["edition_stamp"] = "20261210T230000Z"
    RUN.apply_market(d, env["day"], ED)
    BK.write(tmp_path, d, d["edition_stamp"], "prospectivo")
    pk = PK.build_sport(d)
    assert pk["triagem"]["linhas"]
    pk_t = copy.deepcopy(pk)
    pk_t["triagem"]["linhas"] = pk_t["triagem"]["linhas"][1:]
    assert PK.build_sport(d)["pack_sha256"] == pk["pack_sha256"]                    # determinístico
    assert PK._sha(dict(items=pk_t["items"], triagem=pk_t["triagem"]["linhas"])) != pk["pack_sha256"]   # triagem entra no hash
    pf = tmp_path / "esporte.json"
    pf.write_text(json.dumps(H.clean(pk)))
    it = _valid_sport(pk["items"][0])
    r = _resp(pk, [it])
    r.pop("pack_sha256")
    rf = tmp_path / "sem_hash.json"
    rf.write_text(json.dumps(r))
    _, rec = PK.import_response(pf, rf, tmp_path, now=datetime(2026, 12, 10, 23, 5, tzinfo=timezone.utc))
    assert rec["accepted"] == 0 and "pack_sha256" in " ".join(rec["rejected"])     # INTEL-1.1 exige o hash do pacote interpretado
    rf2 = tmp_path / "com_hash.json"
    rf2.write_text(json.dumps(_resp(pk, [it])))
    _, rec2 = PK.import_response(pf, rf2, tmp_path, now=datetime(2026, 12, 10, 23, 6, tzinfo=timezone.utc))
    assert rec2["accepted"] == 1 and rec2["items"][0]["interpretation_id"].endswith(it["key"])
    # dois pacotes de mercado da mesma edição: mesmo pack_id, hashes diferentes; a resposta escolhe o pacote exato
    day = tmp_path / "day"
    day.mkdir()
    m1 = PK.build_market(d, rec2, now=datetime(2026, 12, 10, 23, 7, tzinfo=timezone.utc))
    m2 = PK.build_market(d, rec2, now=datetime(2026, 12, 10, 23, 30, tzinfo=timezone.utc))
    assert m1["pack_id"] == m2["pack_id"] and m1["pack_sha256"] != m2["pack_sha256"] and m1["sport_pack_sha256"] == pk["pack_sha256"]
    base = f"BDH_{d['target_date']}_{d['mode']}_INTEL_PACOTE_MERCADO_{d['edition_stamp']}"
    (day / f"{base}__a.json").write_text(json.dumps(H.clean(m1)))
    (day / f"{base}__b.json").write_text(json.dumps(H.clean(m2)))
    assert RUN.pack_for(day, m1["pack_id"], m1["pack_sha256"]).name.endswith("__a.json")
    assert RUN.pack_for(day, m1["pack_id"], m2["pack_sha256"]).name.endswith("__b.json")
    assert RUN.pack_for(day, m1["pack_id"], "0" * 16) is None
    assert RUN.pack_for(day, m1["pack_id"]).name.endswith("__b.json")              # resposta INTEL-1.0 sem hash: compatível


def test_intel10_pack_does_not_require_hash():
    pk = dict(etapa="esporte", protocol="INTEL-1.0", pack_id="p", pack_sha256="abc", items=[], questions=PK.SPORT_Q)
    ok, errs = PK.validate(pk, dict(etapa="esporte", protocol="INTEL-1.0", pack_id="p", interpreter="x", items=[]))
    assert not any("pack_sha256" in e for e in errs)


def test_coverage_layers_separate_automatic_from_ai():
    dec = {f"k{i}": dict(decision=("aprofundar" if i < 2 else "triagem" if i < 8 else "sem leitura"), reason="r") for i in range(10)}
    cov = TR.coverage(dec)
    assert cov["cobertura_automatica"] == 0.8 and cov["disponibilizados_triagem"] == 6 and "aprofundados_aceitos_ia" not in cov
    recs = [dict(etapa="esporte", mode="T60", edition_stamp="S", items=[dict(key="k0")],
                 triagem=dict(revisada=True, excecoes=[dict(key="k3"), dict(key="k0")])),
            dict(etapa="esporte", mode="T60", edition_stamp="OUTRA", items=[dict(key="k1")])]
    c2 = TR.coverage_ia(cov, recs, "T60", "S")
    assert c2["aprofundados_aceitos_ia"] == 1 and c2["revisao_excecao_registrada"] and c2["excecoes_registradas"] == 1
    assert c2["nao_interpretados_ia"] == 8 and c2["cobertura_ia"] == 0.2 and c2["cobertura_automatica"] == 0.8


def test_ai_summary_splits_temporal_and_dedups_revisions():
    AI = pd.DataFrame([
        dict(key="a", game_id="g", player_id=1, temporal="prospectivo", interpreted_utc="2026-12-10T20:00", imported_utc="x", category="erro de produção ou eficiência", hit=False, real=10.0, risk_text_match=True),
        dict(key="a", game_id="g", player_id=1, temporal="prospectivo", interpreted_utc="2026-12-10T22:00", imported_utc="x", category="acerto por mecanismo diferente", hit=True, real=10.0, risk_text_match=False),
        dict(key="b", game_id="g", player_id=1, temporal="prospectivo", interpreted_utc="2026-12-10T22:00", imported_utc="x", category="variância dentro do comportamento habitual", hit=False, real=3.0, risk_text_match=False),
        dict(key="c", game_id="h", player_id=2, temporal="reconstruído", interpreted_utc="2026-12-11T10:00", imported_utc="x", category="acerto por mecanismo diferente", hit=True, real=9.0, risk_text_match=False)])
    S = BK.summarize_v11(None, AI)
    assert S["ia_teses"]["interpretacoes"] == 4 and S["ia_teses"]["casos_unicos"] == 3 and S["ia_teses"]["jogador_jogo"] == 2
    p, r = S["ia_teses: prospectivo"], S["ia_teses: reconstruído"]
    assert p["n"] == 2 and p["jogador_jogo"] == 1 and p["hits"] == 1 and p["risco_citado_so_no_texto"] == 0   # vale a última interpretação de 'a'
    assert r["n"] == 1 and r["hits"] == 1
