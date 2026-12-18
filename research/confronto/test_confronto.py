"""Testes do motor de confronto (sombra) com base sintética. Rodar:
    python -m pytest -q research/confronto
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1])); sys.path.insert(0, str(HERE))
from challengers import bdh_io  # noqa: E402
import confronto as cf  # noqa: E402
import sintetico  # noqa: E402

TEAM0 = sintetico.TEAM0


@pytest.fixture(scope="module")
def base():
    P, T = sintetico.make()
    p, t = bdh_io.standardize(P, "players"), bdh_io.standardize(T, "teams")
    F, _ = cf.base_features(p, t)
    S, pbar = cf.opponent_sums(F)
    return P, T, F, S, pbar


def _pipeline(P, T, h=1.5):
    p, t = bdh_io.standardize(P, "players"), bdh_io.standardize(T, "teams")
    F, _ = cf.base_features(p, t)
    S, pbar = cf.opponent_sums(F)
    f = cf.factors(S, pbar, h, 80, 20)
    N = cf.neutral_rates(F, f)
    key = F[["game_id", "player_id"]]
    return key.assign(**{c: f[c].to_numpy() for c in ["f_ast", "f_reb", "fs_pts"]},
                      rn_ast=N.rn_ast.to_numpy(), en_pps=N.en_pps.to_numpy()).set_index(["game_id", "player_id"])


def test_ponto_no_tempo_futuro_nao_muda_passado():
    """Mudar estatísticas de datas futuras não pode mudar fatores nem taxas neutras de antes."""
    P, T = sintetico.make()
    cut = P.game_date.sort_values().unique()[int(0.8 * P.game_date.nunique())]
    a = _pipeline(P, T)
    P2 = P.copy()
    fut = P2.game_date >= cut
    P2.loc[fut, "ast"] = P2.loc[fut, "ast"] * 3 + 5
    P2.loc[fut, "reb"] = 0
    P2.loc[fut, "pts"] = P2.loc[fut, "pts"] + 40
    b = _pipeline(P2, T)
    past = P.set_index(["game_id", "player_id"]).game_date.reindex(a.index) < cut
    pd.testing.assert_frame_equal(a[past.to_numpy()], b[past.to_numpy()])
    # e na própria data de corte (antes do jogo) também nada muda
    same = (P.set_index(["game_id", "player_id"]).game_date.reindex(a.index) == cut).to_numpy()
    pd.testing.assert_frame_equal(a[same], b[same])


def test_fator_recupera_fraqueza_plantada(base):
    _, _, F, S, pbar = base
    f = cf.factors(S, pbar, 1.5, 80, 20)
    late = (F.prior_games >= 20).to_numpy()
    arm = F.usg_e10.between(0.24, 0.32).to_numpy()   # armadores (uso plantado 0,27)
    vs0 = (F.opp_team_id == TEAM0).to_numpy()
    fa = f.f_ast.to_numpy()
    assert np.nanmean(fa[late & arm & vs0]) > 1.12            # plantado 1,35, encolhido
    assert abs(np.nanmean(fa[late & arm & ~vs0 & (F.opp_team_id > TEAM0 + 2).to_numpy()]) - 1) < 0.06
    # a defesa inteira dilui a fraqueza (perfil > defesa inteira para o armador)
    assert np.nanmean(fa[late & arm & vs0]) > np.nanmean(f.ft_ast.to_numpy()[late & arm & vs0])


def test_sem_perfil_igual_defesa_inteira(base):
    _, _, F, S, pbar = base
    f = cf.factors(S, pbar, None, 80, 20)
    np.testing.assert_allclose(f.f_ast, f.ft_ast)


def test_normalizacao_corrige_calendario(base):
    """Logo depois de pegar a defesa que cede assistência, a taxa crua do armador sobe; a neutra
    desconta esse jogo. Calendário equilibrado: na média os dois ficam iguais."""
    _, _, F, S, pbar = base
    f = cf.factors(S, pbar, 1.5, 80, 20)
    N = cf.neutral_rates(F, f)
    ok = (F.prior_games >= 20).to_numpy() & F.usg_e10.between(0.24, 0.32).to_numpy()
    last_vs0 = (F.groupby(["player_id", "season_label"]).opp_team_id.shift() == TEAM0).to_numpy()
    gap = (F.r_ast / N.rn_ast).to_numpy()
    assert np.nanmean(gap[ok & last_vs0]) > np.nanmean(gap[ok & ~last_vs0]) + 0.01
    assert abs(np.nanmean(N.rn_ast.to_numpy()[ok]) / np.nanmean(F.r_ast.to_numpy()[ok]) - 1) < 0.03


def test_variantes_e_distribuicao(base):
    _, _, F, S, pbar = base
    f = cf.factors(S, pbar, 1.5, 80, 20)
    N = cf.neutral_rates(F, f)
    U = cf.additive(S, 1.5, 10.0)
    mctx = F.v3_min
    sea = F.season_label.to_numpy()
    E = ((F.prior_games >= 10) & F.same_team_prev & F.v3_pts.notna()).to_numpy()
    fit, ev = E & np.isin(sea, ["2023-24", "2024-25"]), E & (sea == "2025-26")
    for s in cf.STATS + cf.EXTRA:
        for v in cf.VARIANTS:
            X = cf.design(F, N, f, U, s, v, mctx)
            assert np.isfinite(X).all(), (s, v)
            mean, _ = cf.fit_mean(X, F[s].to_numpy(float), fit)
            assert (mean[ev] >= 0).all()
    y = F.ast.to_numpy(float)
    X0 = cf.design(F, N, f, U, "ast", "V0_motor_atual", mctx)
    X3 = cf.design(F, N, f, U, "ast", "V3m_transfer_mult", mctx)
    m0, _ = cf.fit_mean(X0, y, fit); m3, _ = cf.fit_mean(X3, y, fit)
    vs0 = ev & (F.opp_team_id == TEAM0).to_numpy() & F.usg_e10.between(0.24, 0.32).to_numpy()
    # contra a defesa fraca, a transferência erra menos para o perfil afetado
    assert np.abs(m3[vs0] - y[vs0]).mean() < np.abs(m0[vs0] - y[vs0]).mean()
    for kind, s in (("nb", "ast"), ("emp", "pts")):
        yy = F[s].to_numpy(float)
        X = cf.design(F, N, f, U, s, "V0_motor_atual", mctx)
        m, _ = cf.fit_mean(X, yy, fit)
        d = cf.Dist(kind).fit(m[fit], yy[fit])
        pe = m[ev]
        p_lo, p_hi = d.prob_over(pe, np.full(len(pe), 2.5)), d.prob_over(pe, np.full(len(pe), 8.5))
        assert ((p_lo >= p_hi - 1e-12) & (p_lo <= 1) & (p_hi >= 0)).all()
        assert (d.quantile(pe, .1) <= d.quantile(pe, .9)).all()


def test_nb_vetorizada_igual_motor(base):
    """A binomial negativa vetorizada reproduz challengers.model.CountNB."""
    _, _, F, *_ = base
    y = F.reb.to_numpy(float)
    pred = F.v3_reb.fillna(5).to_numpy()
    d = cf.Dist("nb").fit(pred, y)
    thr = np.full(len(pred), 6.5)
    np.testing.assert_allclose(d.prob_over(pred, thr), d.nb.prob_over(pred, thr), atol=1e-9)
    e = cf.Dist("emp").fit(pred, y)
    np.testing.assert_allclose(e.prob_over(pred[:300], thr[:300]), e.emp.prob_over(pred[:300], thr[:300]))
    np.testing.assert_allclose(e.quantile(pred[:300], .1), np.clip(e.emp.quantile(pred[:300], .1), 0, None))
