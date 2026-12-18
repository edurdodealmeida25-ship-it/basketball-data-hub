"""Motor de confronto (SOMBRA) — identidade do jogador, normalização dos adversários enfrentados,
defesa por perfil semelhante e transferência do efeito do adversário em unidades.

Pesquisa. Nada aqui altera o motor oficial (V3/V7.1 congelado em c75efdd): as peças do motor são
importadas de `challengers/` sem modificação e as variantes novas são comparadas a ele.

Regra temporal: toda variável de uma linha (jogador, jogo) usa só jogos de DATAS anteriores.
- Fator do adversário de uma linha: observações de jogadores contra aquela defesa em datas anteriores,
  na mesma temporada. O mesmo número serve de "próximo adversário" (quando a linha é o alvo) e de
  "adversário enfrentado" (quando a linha entra no histórico de jogos posteriores do jogador).
- Taxa neutra: média móvel (EWMA, deslocada) de cada jogo dividido pelo fator do adversário daquele jogo.

O que NÃO existe na base (não é inventado): posição oficial, tracking (catch-and-shoot, assistências
potenciais, chances de rebote, pick-and-roll, transição), zonas antes de 2026-27. O "perfil" aqui é o
vetor de taxas do box score (uso, criação, arremesso de 3, lances livres, rebote, toco, minutos), um
perfil estatístico contínuo — não é uma função observada.
"""
import numpy as np
import pandas as pd

from challengers import features as ft, model as md

STATS = ["pts", "reb", "ast", "fg3m"]           # mercados que o motor atual cobre
EXTRA = ["stl", "blk", "fga", "fg3a"]           # mercados novos (sem motor atual)
COMBOS = dict(pra=("pts", "reb", "ast"), pr=("pts", "reb"), pa=("pts", "ast"), ra=("reb", "ast"))
VOL = ["tsa", "fga", "fg3a", "fta", "reb", "oreb", "ast", "stl", "blk"]   # volume por minuto
EFF = dict(pps=("pts", "tsa", "eff_pps"), fg3p=("fg3m", "fg3a", "eff_fg3"))   # eficiência: feito, tentado, eficiência do jogador
# fator do adversário de cada mercado = produto de componentes (volume × eficiência)
STAT_COMP = dict(pts=("tsa", "pps"), fg3m=("fg3a", "fg3p"), reb=("reb",), ast=("ast",), stl=("stl",), blk=("blk",), fga=("fga",), fg3a=("fg3a",))
PROFILE = ["usg_e10", "ast36", "fg3_share", "fta_rate", "reb36", "oreb_share", "blk36", "v3_min"]
HL_RATE = 10


def _no_pairs(p, t):
    return p


def _no_functional(p, roles):
    return p


def base_features(p, t):
    """Variáveis do motor congelado (challengers.features.build) sem os blocos de similaridade e
    concessão por função, que custam caro e não entram na média V7.1 (testados antes: não agregaram)."""
    old = ft._pairs, ft._functional
    ft._pairs, ft._functional = _no_pairs, _no_functional
    try:
        F, R = ft.build(p, t)
    finally:
        ft._pairs, ft._functional = old
    F = F.sort_values(["player_id", "season_label", "game_date", "game_id"]).reset_index(drop=True)
    gs = F.groupby(["player_id", "season_label"])
    ew = lambda c, h: gs[c].transform(lambda x: x.shift().ewm(halflife=h).mean())
    e_min = ew("minutes_numeric", HL_RATE)
    for c in ["fta", "oreb", "dreb", "stl", "blk", "tov"]:
        F["r_" + c] = ew(c, HL_RATE) / e_min
    for s in EXTRA:
        F["v3_" + s] = ew(s, HL_RATE)            # referência simples (EWMA) para mercados sem motor atual
    F["fg3_share"] = F.r_fg3a / F.r_fga.where(F.r_fga > 0)
    F["fta_rate"] = F.r_fta / F.r_fga.where(F.r_fga > 0)
    F["oreb_share"] = F.r_oreb / F.r_reb.where(F.r_reb > 0)
    F["ast36"], F["reb36"], F["blk36"] = 36 * F.r_ast, 36 * F.r_reb, 36 * F.r_blk
    return F, R


def _expected(F, c):
    """Valor esperado da linha (com os minutos REALIZADOS, para isolar a concessão por minuto)."""
    if c in EFF:
        made, att, eff = EFF[c]
        return F[att] * F[eff], F[made]
    return F.minutes_numeric * F["r_" + c], F[c]


def unit_expected(F, s):
    """Esperado do mercado em unidades, com minutos realizados: base do efeito aditivo."""
    m = F.minutes_numeric
    if s == "pts":
        return m * F.r_tsa * F.eff_pps
    if s == "fg3m":
        return m * F.r_fg3a * F.eff_fg3
    return m * F["r_" + s]


def profile_matrix(F, ref_mask):
    Z = F[PROFILE].astype(float)
    mu, sd = Z[ref_mask].mean(), Z[ref_mask].std().replace(0, 1)
    return ((Z - mu) / sd).fillna(0.0).to_numpy()


def opponent_sums(F, hs=(0.75, 1.5), min_prior=5):
    """Somas ponto-no-tempo por defesa e temporada: para cada linha, observações de jogadores
    contra o mesmo adversário em datas anteriores (mesma temporada).
    Retorna, por componente c: SA/SP (todas as observações) e, por largura h do núcleo de perfil,
    SWA/SWP (ponderadas pela semelhança de perfil), além de resíduos em unidades por mercado."""
    comps = VOL + list(EFF)
    ok = (~F.synthetic) & (F.prior_games >= min_prior) & (F.minutes_numeric > 0)
    A, P = {}, {}
    for c in comps:
        e, a = _expected(F, c)
        v = ok & e.notna() & a.notna()
        A[c] = np.where(v, a, 0.0); P[c] = np.where(v, e, 0.0)
    U = {}
    for s in STATS + EXTRA:
        e = unit_expected(F, s)
        v = ok & e.notna() & F[s].notna()
        U[s] = (np.where(v, F[s] - e, 0.0), v.to_numpy().astype(float), np.where(v, (F[s] > e).astype(float), 0.0))
    ref = F.season_label == sorted(F.season_label.unique())[0]
    Z = profile_matrix(F, ref)
    n = len(F)
    out = {f"SA_{c}": np.zeros(n) for c in comps} | {f"SP_{c}": np.zeros(n) for c in comps}
    for h in hs:
        for c in comps:
            out[f"SWA{h}_{c}"] = np.zeros(n); out[f"SWP{h}_{c}"] = np.zeros(n)
        for s in U:
            out[f"SWR{h}_{s}"] = np.zeros(n); out[f"SW{h}_{s}"] = np.zeros(n); out[f"SWO{h}_{s}"] = np.zeros(n)
    out["N_obs"] = np.zeros(n)
    days = F.game_date.to_numpy()
    for _, idx in F.groupby(["opp_team_id", "season_label"]).indices.items():
        idx = idx[np.argsort(days[idx], kind="stable")]
        d = days[idx]
        starts = np.flatnonzero(np.r_[True, d[1:] != d[:-1]])
        ends = np.r_[starts[1:], len(idx)]
        okv = ok.to_numpy()[idx].astype(float)
        cumA = {c: np.r_[0.0, np.cumsum(A[c][idx])] for c in comps}
        cumP = {c: np.r_[0.0, np.cumsum(P[c][idx])] for c in comps}
        cumN = np.r_[0.0, np.cumsum(okv)]
        for a, b in zip(starts, ends):
            tg = idx[a:b]
            for c in comps:
                out[f"SA_{c}"][tg] = cumA[c][a]; out[f"SP_{c}"][tg] = cumP[c][a]
            out["N_obs"][tg] = cumN[a]
            if a == 0:
                continue
            pr = idx[:a]
            d2 = ((Z[tg][:, None, :] - Z[pr][None, :, :]) ** 2).sum(-1)
            for h in hs:
                w = np.exp(-d2 / (2 * h * h))
                for c in comps:
                    out[f"SWA{h}_{c}"][tg] = w @ A[c][pr]; out[f"SWP{h}_{c}"][tg] = w @ P[c][pr]
                for s, (r, v, o) in U.items():
                    out[f"SWR{h}_{s}"][tg] = w @ r[pr]; out[f"SW{h}_{s}"][tg] = w @ v[pr]; out[f"SWO{h}_{s}"][tg] = w @ o[pr]
    pbar = {c: float(P[c][ref.to_numpy() & (P[c] > 0)].mean()) for c in comps}
    return pd.DataFrame(out, index=F.index), pbar


def factors(S, pbar, h, kt, kp):
    """Fator hierárquico: perfil semelhante → defesa inteira → 1 (liga).
    f_time = (ΣA + kt·P̄)/(ΣP + kt·P̄);  f_perfil = (Σw·A + kp·P̄·f_time)/(Σw·P + kp·P̄).
    h = None: só a defesa inteira (equivale à concessão agregada já testada)."""
    f = pd.DataFrame(index=S.index)
    for c, pb in pbar.items():
        ft_ = (S[f"SA_{c}"] + kt * pb) / (S[f"SP_{c}"] + kt * pb)
        if h is None:
            f["f_" + c] = ft_
        else:
            f["f_" + c] = (S[f"SWA{h}_{c}"] + kp * pb * ft_) / (S[f"SWP{h}_{c}"] + kp * pb)
        f["ft_" + c] = ft_
    for s, comp in STAT_COMP.items():
        f["fs_" + s] = np.prod([f["f_" + c] for c in comp], axis=0)
        f["fst_" + s] = np.prod([f["ft_" + c] for c in comp], axis=0)
    return f


def additive(S, h, ku):
    """Efeito aditivo em unidades: resíduo médio (real − esperado) dos jogadores de perfil
    semelhante contra a defesa, encolhido para 0 com ku pseudo-observações."""
    hh = 1.5 if h is None else h
    return pd.DataFrame({"u_" + s: S[f"SWR{hh}_{s}"] / (S[f"SW{hh}_{s}"] + ku) for s in STATS + EXTRA} |
                        {"ov_" + s: S[f"SWO{hh}_{s}"] / S[f"SW{hh}_{s}"].replace(0, np.nan) for s in STATS + EXTRA} |
                        {"nw_" + s: S[f"SW{hh}_{s}"] for s in STATS + EXTRA}, index=S.index)


def neutral_rates(F, f):
    """Identidade normalizada: cada jogo do histórico dividido pelo fator do adversário que o
    jogador enfrentou NAQUELE jogo (calculado com dados anteriores a ele)."""
    G = F[["player_id", "season_label", "minutes_numeric", "synthetic"]].copy()
    gs_key = [G.player_id, G.season_label]
    e_min = G.groupby(gs_key).minutes_numeric.transform(lambda x: x.shift().ewm(halflife=HL_RATE).mean())
    out = pd.DataFrame(index=F.index)
    for c in VOL:
        x = F[c] / f["f_" + c].where(np.isfinite(f["f_" + c]) & (f["f_" + c] > 0), 1.0)
        out["rn_" + c] = x.groupby(gs_key).transform(lambda v: v.shift().ewm(halflife=HL_RATE).mean()) / e_min
    # eficiência neutra: somas decaídas na carreira (mesma regra do motor), feito ÷ fator de eficiência
    gp = F.groupby("player_id")
    n = gp.cumcount() + 1
    W = (1 - ft.LAM_CAREER ** n) / (1 - ft.LAM_CAREER)
    for c, (made, att, eff) in EFF.items():
        x = F[made] / f["f_" + c].where(np.isfinite(f["f_" + c]) & (f["f_" + c] > 0), 1.0)
        s_made = x.groupby(F.player_id).transform(lambda v: v.ewm(alpha=1 - ft.LAM_CAREER, adjust=True, ignore_na=True).mean()) * W
        s_made = s_made.groupby(F.player_id).shift()
        k, lg = (ft.K_TSA, F.lg_pps) if c == "pps" else (ft.K_3PA, F.lg_fg3)
        out["en_" + c] = (s_made.fillna(0) + k * lg) / (F["S_" + att].fillna(0) + k)
    return out


def decomp(F, N, mn, neutral):
    """Minutos × volume por minuto × eficiência (cru ou neutro)."""
    r = (lambda c: N["rn_" + c]) if neutral else (lambda c: F["r_" + c])
    pps = N.en_pps if neutral else F.eff_pps
    fg3 = N.en_fg3p if neutral else F.eff_fg3
    d = pd.DataFrame(index=F.index)
    d["pts"] = mn * r("tsa") * pps
    d["fg3m"] = mn * r("fg3a") * fg3
    for s in ["reb", "ast", "stl", "blk", "fga", "fg3a"]:
        d[s] = mn * r(s)
    for s in d:
        d[s] = d[s].fillna(F["v3_" + s])
    return d


def ctx_minutes_matrix(F):
    m = F.v3_min
    return np.column_stack([m, F.min_e10.fillna(m), F.b2b.fillna(0) * m, F.exp_margin.abs().fillna(0) * m / 10,
                            F.opp_b2b.fillna(0) * m, F.home_c.fillna(0) * m])


VARIANTS = {
    "V0_motor_atual": "V3 + decomposição crua (réplica do V7.1)",
    "V1_normalizacao": "V3 + decomposição com histórico normalizado pelos adversários; próximo adversário neutro",
    "V2_perfil": "V3 + decomposição crua + efeito do próximo adversário por perfil (coeficiente livre)",
    "V2t_defesa_inteira": "igual ao V2, mas com a defesa inteira (sem perfil): referência da concessão agregada já testada",
    "V3m_transfer_mult": "V3 + normalizada × fator do próximo adversário (transferência integral, multiplicativa)",
    "V3a_transfer_adit": "V3 + normalizada + resíduo em unidades dos semelhantes contra a defesa (aditiva)",
    "V3r_transfer_reg": "V3 + normalizada + normalizada × (fator − 1) com coeficiente regularizado",
    "V4_contexto": "V3m com minutos ajustados por contexto (back-to-back, desnível esperado, mando)",
    "V5_completo": "V3 + decomposição crua + normalizada × fator × minutos de contexto (ajuste conjunto)",
}


def design(F, N, f, U, s, variant, mctx=None):
    """Matriz de cada variante para o mercado s. O ajuste conjunto (ridge) é o controle de dupla
    contagem: nenhum efeito entra somado por fora."""
    mn = F.v3_min
    raw = decomp(F, N, mn, False)[s]
    neu = decomp(F, N, mn, True)[s]
    fs = f["fs_" + s].where(np.isfinite(f["fs_" + s]), 1.0)
    fst = f["fst_" + s].where(np.isfinite(f["fst_" + s]), 1.0)
    v3 = F["v3_" + s]
    cols = {"v3": v3}
    if variant == "V0_motor_atual":
        cols["decomp"] = raw
    elif variant == "V1_normalizacao":
        cols["neutra"] = neu
    elif variant == "V2_perfil":
        cols["decomp"] = raw; cols["efeito"] = raw * (fs - 1)
    elif variant == "V2t_defesa_inteira":
        cols["decomp"] = raw; cols["efeito"] = raw * (fst - 1)
    elif variant == "V3m_transfer_mult":
        cols["transfer"] = neu * fs
    elif variant == "V3a_transfer_adit":
        cols["neutra"] = neu; cols["unid"] = U["u_" + s].fillna(0)
    elif variant == "V3r_transfer_reg":
        cols["neutra"] = neu; cols["efeito"] = neu * (fs - 1)
    elif variant == "V4_contexto":
        cols["transfer"] = neu * fs * (mctx / mn.where(mn > 0)).fillna(1.0)
    elif variant == "V5_completo":
        cols["decomp"] = raw; cols["transfer"] = neu * fs * (mctx / mn.where(mn > 0)).fillna(1.0)
    else:
        raise KeyError(variant)
    X = pd.DataFrame(cols)
    return X.fillna(0.0).to_numpy(float)   # NaN só em linhas inelegíveis; sem mediana global (evita vazamento)


def fit_mean(X, y, fit):
    m = md.fit_lin(X[fit], y[fit])
    return np.clip(md.pred_lin(m, X), 0, None), m


class Dist:
    """Distribuição preditiva congelada do motor: empírica por faixa (pontos e combinados) ou
    binomial negativa por faixa (contagens). Ajustada em resíduos FORA da amostra.
    Mesma matemática de challengers.model (Uncertainty, CountNB); aqui só vetorizada, porque a
    base não tem scipy e o laço por linha do original é lento para o backtest inteiro."""

    def __init__(self, kind):
        self.kind = kind
        self._cache = (None, None)

    def fit(self, pred, y):
        self.emp = md.Uncertainty().fit(pred, y)
        if self.kind == "nb":
            self.nb = md.CountNB().fit(pred, y)
        return self

    def _cdf(self, pred):
        key = (id(pred), len(pred), float(np.nansum(pred)))
        if self._cache[0] == key:
            return self._cache[1]
        nb = self.nb
        mu = np.clip(pred, 0.05, None)[:, None]
        r = nb.r[np.searchsorted(nb.edges, pred)][:, None]
        q = mu / (r + mu)
        k = np.arange(nb.kmax)[None, :]
        logp0 = r * np.log(r / (r + mu))
        steps = np.log((k + r) / (k + 1.0)) + np.log(q)          # razão p(k+1)/p(k)
        logp = np.concatenate([logp0, logp0 + np.cumsum(steps, axis=1)], axis=1)
        c = np.cumsum(np.exp(logp), axis=1)
        self._cache = (key, c)
        return c

    def prob_over(self, pred, thr):
        pred = np.asarray(pred, float)
        thr = np.broadcast_to(np.asarray(thr, float), pred.shape)
        if self.kind == "nb":
            c = self._cdf(pred)
            k = np.clip(np.floor(thr).astype(int), 0, self.nb.kmax)
            return 1.0 - c[np.arange(len(k)), k]
        e = self.emp
        b = e._bin(pred)
        out = np.empty(len(pred))
        for i, res in enumerate(e.res):
            m = b == i
            if m.any():
                out[m] = 1.0 - np.searchsorted(res, thr[m] - pred[m], side="right") / len(res)
        return out

    def quantile(self, pred, q):
        pred = np.asarray(pred, float)
        if self.kind == "nb":
            return (self._cdf(pred) < q).sum(1).astype(float)
        e = self.emp
        b = e._bin(pred)
        qs = np.array([np.quantile(r, q) for r in e.res])
        return np.clip(pred + qs[b], 0, None)


DIST_KIND = dict(pts="emp", reb="nb", ast="nb", fg3m="nb", stl="nb", blk="nb", fga="nb", fg3a="nb",
                 pra="emp", pr="emp", pa="emp", ra="emp")
