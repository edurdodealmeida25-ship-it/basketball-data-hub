import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import book_audit as BA  # noqa: E402
import odds_compare as OC  # noqa: E402
import odds_t15 as T  # noqa: E402

NOW = pd.Timestamp("2026-12-07T00:45:00Z")


def _day(tmp_path, starts=("2026-12-07T01:00:00Z", "2026-12-07T01:00:00Z"), gen="2026-12-07T00:44:30+00:00"):
    dd = tmp_path / "reports" / "2026-12-06"; dd.mkdir(parents=True)
    pd.DataFrame(dict(game_id=["g1", "g2"], player_id=[1, 2], start_utc=list(starts), generated_utc=gen, lineup_ts="2026-12-06T19:40:00",
                      escalacao="BDH_2026-12-06_T15_ESCALACAO_x.json")).to_csv(dd / "BDH_2026-12-06_T15_SOMBRAE1_20261207T004430Z.csv", index=False)
    return dd


def _fetch(calls):
    def f(key, a, b, limit):
        calls.append((a, b, limit))
        return 200, dict(startsAfter=a), dict(success=True, data=[dict(eventID="e1"), dict(eventID="e2")])
    return f


def test_coleta_depois_das_projecoes_e_arquivo_isolado(tmp_path):
    dd = _day(tmp_path); led = tmp_path / "ops" / "odds_usage.csv"; calls = []
    r = T.collect(dd, led, now=NOW, fetch=_fetch(calls), key="k")
    assert r["ok"] and r["eventos"] == 2 and len(calls) == 1
    raw = json.loads((dd / r["arquivo"]).read_text())
    o = raw["ordem"]
    assert pd.Timestamp(o["projecoes_gravadas_utc"]) <= pd.Timestamp(o["odds_coletadas_utc"]) < pd.Timestamp(min(o["jogos"].values()))
    assert "ODDS_RAW" not in r["arquivo"] and BA.load_market(dd).empty          # nenhuma rotina existente enxerga a coleta
    lg = pd.read_csv(led)
    assert lg["mode"].tolist() == ["T15E1"] and lg.objects.tolist() == [2]


def test_nao_busca_jogo_iniciado_nem_sem_sombra(tmp_path):
    dd = _day(tmp_path, starts=("2026-12-07T00:30:00Z", "2026-12-07T00:40:00Z")); calls = []
    r = T.collect(dd, tmp_path / "l.csv", now=NOW, fetch=_fetch(calls), key="k")
    assert not r["ok"] and not calls
    empty = tmp_path / "reports" / "2026-12-05"; empty.mkdir()
    assert not T.collect(empty, tmp_path / "l.csv", now=NOW, fetch=_fetch(calls), key="k")["ok"] and not calls


def test_projecao_posterior_a_coleta_invalida(tmp_path):
    dd = _day(tmp_path, gen="2026-12-07T00:50:00+00:00"); calls = []
    assert not T.collect(dd, tmp_path / "l.csv", now=NOW, fetch=_fetch(calls), key="k")["ok"] and not calls


def test_cede_a_vez_ao_orcamento_das_rotinas(tmp_path):
    assert T.allowed(2, 10, 100, 0)[0]
    assert not T.allowed(2, OC.DAY_CAP - T.RESERVA_DIA - 1, 100, 0)[0]          # reserva do dia para T-60/T-30
    assert not T.allowed(2, 10, OC.MONTH_CAP - T.RESERVA_MES - 1, 0)[0]         # reserva dos 30 dias
    assert not T.allowed(2, 10, 100, T.T15_DAY_CAP - 1)[0]                      # teto próprio
    assert not T.allowed(0, 0, 0, 0)[0]
    dd = _day(tmp_path); led = tmp_path / "l.csv"; calls = []
    OC.log_usage(led, dict(fetched_at_utc=NOW.isoformat(), run_id="x", mode="T30", http=200, requests=1, objects=OC.DAY_CAP - T.RESERVA_DIA, games_requested=1))
    r = T.collect(dd, led, now=NOW, fetch=_fetch(calls), key="k")
    assert not r["ok"] and not calls and len(pd.read_csv(led)) == 1


def test_sem_chave_nao_falha(tmp_path, monkeypatch):
    monkeypatch.delenv("SPORTSGAMEODDS_API_KEY", raising=False)
    assert not T.collect(_day(tmp_path), tmp_path / "l.csv", now=NOW, fetch=_fetch([]))["ok"]
