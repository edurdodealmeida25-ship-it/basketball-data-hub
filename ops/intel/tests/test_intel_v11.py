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
    assert F["idade_cotacao_min"] > 300 and F["desatualizada"] is True and "odd_consenso_over" in F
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
    assert BK.classify_ai(tz, C("normal", "normal", "abaixo"), 15, True)[0] == "risco previamente sinalizado que se concretizou"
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
    alt = MK.alt_lines("fanduel", bo, uo)
    assert [(a["line"], a["alt"]) for a in alt] == [(12.5, True), (17.5, True)]       # principal e indisponível ficam fora
    assert alt[0]["over"] == pytest.approx(1.5) and alt[0]["under"] == pytest.approx(2.6)
    assert MK.alt_lines("x", dict(odds="-110", overUnder="10.5"), {}) == []          # sem altLines: nada muda
