import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import book_audit as BA  # noqa: E402
import odds_compare as OC  # noqa: E402
import odds_t15 as T  # noqa: E402

NOW = pd.Timestamp("2026-12-07T00:45:00Z")


def _clock():
    t = [NOW + pd.Timedelta(seconds=1), NOW + pd.Timedelta(seconds=3)]
    return lambda: t.pop(0) if len(t) > 1 else t[0]


def _day(tmp_path, starts=("2026-12-07T01:00:00Z", "2026-12-07T01:00:00Z"), gen="2026-12-07T00:44:30+00:00", later=0):
    dd = tmp_path / "reports" / "2026-12-06"; dd.mkdir(parents=True)
    sf = dd / "BDH_2026-12-06_T15_SOMBRAE1_20261207T004430Z.csv"
    pd.DataFrame(dict(game_id=["g1", "g2"], player_id=[1, 2], start_utc=list(starts), generated_utc=gen, lineup_ts="2026-12-06T19:40:00",
                      lineup_status="Confirmed", escalacao="BDH_2026-12-06_T15_ESCALACAO_x.json")).to_csv(sf, index=False)
    rec = tmp_path / "rec"; rec.mkdir()
    g = ["g1", "g2"] + [f"L{i}" for i in range(later)]
    pd.DataFrame(dict(game_id=g, start_utc=list(starts) + ["2026-12-07T03:30:00Z"] * later)).to_csv(rec / "shadow_projections.csv", index=False)
    return dd, sf, rec


def _fetch(calls):
    def f(key, a, b, limit):
        calls.append((a, b, limit))
        return 200, dict(startsAfter=a), dict(success=True, data=[dict(eventID="e1"), dict(eventID="e2")])
    return f


def test_ordem_escalacao_projecao_odds_e_arquivo_isolado(tmp_path):
    (dd, sf, rec), led, calls = _day(tmp_path), tmp_path / "ops" / "odds_usage.csv", []
    r = T.collect(dd, led, sombra_file=sf, rec_dir=rec, now=NOW, fetch=_fetch(calls), key="k", run_id="77", clock=_clock())
    assert r["ok"] and r["eventos"] == 2 and len(calls) == 1
    o = json.loads((dd / r["arquivo"]).read_text())["ordem"]
    t = [pd.Timestamp(o[k]) for k in ("projecoes_gravadas_utc", "requisicao_iniciada_utc", "resposta_recebida_utc")]
    assert t[0] < t[1] < t[2] < pd.Timestamp(min(o["jogos"].values()))
    assert o["run_id"] == "77" and o["projecoes_arquivo"] == sf.name
    assert o["por_jogo"]["g1"]["escalacao_arquivo"].endswith("ESCALACAO_x.json") and o["por_jogo"]["g1"]["escalacao_status"] == ["Confirmed"]
    assert "ODDS_RAW" not in r["arquivo"] and BA.load_market(dd).empty          # nenhuma rotina existente enxerga a coleta
    lg = pd.read_csv(led)
    assert lg["mode"].tolist() == ["T15E1"] and lg.objects.tolist() == [2]


def test_so_coleta_com_projecao_desta_execucao(tmp_path):
    dd, sf, rec = _day(tmp_path); calls = []
    kw = dict(rec_dir=rec, now=NOW, fetch=_fetch(calls), key="k")
    assert not T.collect(dd, tmp_path / "l.csv", sombra_file=None, **kw)["ok"]                  # o fluxo não achou arquivo desta execução
    assert not T.collect(dd, tmp_path / "l.csv", sombra_file=dd / "outro.csv", **kw)["ok"]
    old = pd.read_csv(sf); old["generated_utc"] = "2026-12-07T00:10:00+00:00"; old.to_csv(sf, index=False)   # projeção de outra execução (35 min)
    r = T.collect(dd, tmp_path / "l.csv", sombra_file=sf, **kw)
    assert not r["ok"] and "não é desta execução" in r["motivo"] and not calls


def test_nao_busca_jogo_iniciado_nem_projecao_posterior(tmp_path):
    dd, sf, rec = _day(tmp_path, starts=("2026-12-07T00:30:00Z", "2026-12-07T00:40:00Z")); calls = []
    assert not T.collect(dd, tmp_path / "l.csv", sombra_file=sf, rec_dir=rec, now=NOW, fetch=_fetch(calls), key="k")["ok"] and not calls
    x = pd.read_csv(sf); x["start_utc"] = "2026-12-07T01:00:00Z"; x["generated_utc"] = "2026-12-07T00:50:00+00:00"; x.to_csv(sf, index=False)
    assert not T.collect(dd, tmp_path / "l.csv", sombra_file=sf, rec_dir=rec, now=NOW, fetch=_fetch(calls), key="k")["ok"] and not calls


def test_reserva_protege_todas_as_faixas_futuras(tmp_path):
    # dia de 15 jogos em 3 faixas de 5: manhã 15 + T-60/T-30 da 1ª faixa 10 = 25; ainda faltam T-60 e T-30 de 10 jogos (20 objetos)
    assert T.allowed(5, 25, 100, 0, reserva_dia=20)[0]                          # 25 + 5 + 20 = 50 ≤ 60
    assert T.allowed(5, 40, 100, 5, reserva_dia=10)[0]                          # 2ª faixa: 40 + 5 + 10 = 55
    assert T.allowed(5, 55, 100, 10, reserva_dia=0)[0]                          # 3ª faixa: 60, no teto
    assert not T.allowed(5, 36, 100, 0, reserva_dia=20)[0]                      # passaria do teto se as faixas futuras rodarem
    assert not T.allowed(2, 10, OC.MONTH_CAP - T.RESERVA_MES - 1, 0, reserva_dia=0)[0]
    assert not T.allowed(2, 10, 100, T.T15_DAY_CAP - 1, reserva_dia=0)[0]
    dd, sf, rec = _day(tmp_path, later=10); led = tmp_path / "l.csv"; calls = []
    assert T.reserve(rec, pd.Timestamp("2026-12-07T01:00:00Z")) == (20, 10)
    assert T.reserve(None, NOW)[0] == T.RESERVA_SEM_AGENDA
    OC.log_usage(led, dict(fetched_at_utc=NOW.isoformat(), run_id="x", mode="T30", http=200, requests=1, objects=39, games_requested=1))
    r = T.collect(dd, led, sombra_file=sf, rec_dir=rec, now=NOW, fetch=_fetch(calls), key="k")     # 39 + 2 + 20 > 60
    assert not r["ok"] and "faixas futuras" in r["motivo"] and not calls and len(pd.read_csv(led)) == 1


def test_sem_chave_nao_falha(tmp_path, monkeypatch):
    monkeypatch.delenv("SPORTSGAMEODDS_API_KEY", raising=False)
    dd, sf, rec = _day(tmp_path)
    assert not T.collect(dd, tmp_path / "l.csv", sombra_file=sf, rec_dir=rec, now=NOW, fetch=_fetch([]))["ok"]


def test_so_os_jogos_desta_faixa(tmp_path):
    # 1ª execução real (06/12): o registro trazia os 7 jogos do dia e o coletor buscou todos. Agora só a faixa; os demais viram reserva.
    dd, sf, rec = _day(tmp_path, starts=("2026-12-07T01:00:00Z", "2026-12-07T03:30:00Z"), later=4); calls = []
    r = T.collect(dd, tmp_path / "l.csv", sombra_file=sf, rec_dir=rec, now=NOW, fetch=_fetch(calls), key="k", clock=_clock())
    o = json.loads((dd / r["arquivo"]).read_text())["ordem"]
    assert r["jogos"] == 1 and list(o["jogos"]) == ["g1"] and list(o["por_jogo"]) == ["g1"]
    assert o["orcamento"]["jogos_futuros"] == 5 and o["orcamento"]["reserva_dia"] == 10      # g2 + 4 jogos das faixas seguintes
    assert calls[0][2] == 3
