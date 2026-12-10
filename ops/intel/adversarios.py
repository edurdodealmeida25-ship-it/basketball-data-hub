"""BDH · Motor BDH — forma recente contextualizada pelos adversários enfrentados (pedido do Eduardo, 10/12/2026).

DESCRITIVO E EM INVESTIGAÇÃO (pré-registro em research/contexto_adversarios/PREREGISTRO.md). Não altera projeções, probabilidades,
seleções, parâmetros, stakes, a classe esportiva nem o pré-registro da P2. Não aplica multiplicadores à produção individual.

O que muda em relação à agenda do INTEL-1.2 (history.agenda): a dificuldade dos adversários anteriores deixa de ser só a concessão
COLETIVA e passa a ser a concessão à POSIÇÃO do jogador (G/F/C), com a mesma lógica do ops/matchup.concession — produção real dos
jogadores daquela posição contra a defesa ÷ produção esperada deles (a própria taxa por minuto ANTES daquele jogo × minutos jogados).
Cada concessão é calculada só com jogos anteriores à data do confronto histórico (sem vazamento). A função estatística aparece apenas
como leitura de sinal fraco (validação de 30/11: split-half 0,05–0,19) e nunca entra na síntese.

Regras de interpretação (pedido de 10/12):
- Forma recente e adversário do dia NÃO são duas evidências independentes quando a forma recente foi construída contra defesas
  permissivas à posição: a síntese diz isso explicitamente ("mesma evidência"), em vez de somá-las.
- A parte da variação "associada ao calendário" é uma referência proporcional, não um efeito causal estimado.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import evidence as EV  # noqa: E402

METRICS = ["pts", "reb", "ast", "fg3m"]
ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
POS_LBL = dict(G="armadores (G)", F="alas (F)", C="pivôs (C)")
# mesmo encolhimento do ops/matchup (unidades esperadas que puxam a razão para 1,0)
SHRINK = dict(pts=60.0, reb=25.0, ast=15.0, fg3m=8.0)
MIN_PRIOR = 5            # jogos anteriores do jogador na temporada para ter taxa esperada
REL_CHG = 0.10           # variação recente relevante (mesma régua do evidence.driver)
ENV_TOL = 0.05           # diferença de ambiente (concessão) que conta como "melhor/pior"
L5_MIN_COVER = 4         # adversários do L5 com concessão conhecida (mesma régua da agenda)
ROLE_MIN_E = 2.0         # função só é exibida com ≥ 2× o encolhimento em produção esperada na célula


# ------------------------------------------------------------------ função estatística ATÉ A VÉSPERA (sem vazamento)
def role_rule(pts36, reb36, ast36, fg3a36, fga36, blk36, n, mpg):
    """Mesmas regras de ops/matchup.season_role_table, aplicadas às somas ANTERIORES ao jogo."""
    if n < MIN_PRIOR or mpg < 10 or not np.isfinite(pts36):
        return None
    if ast36 >= 7:
        return "Criador primário"
    if reb36 >= 10 or blk36 >= 1.8:
        return "Pivô/reboteiro"
    vol = fga36 >= 15 or pts36 >= 20
    if vol:
        return "Pontuador de volume"
    if fg3a36 >= 7:
        return "Arremessador"
    return "Coadjuvante"


def player_games_pre(p, date):
    """Jogos anteriores a `date` (duas últimas temporadas), com produção esperada PRÉ-JOGO e função até a véspera."""
    d = pd.Timestamp(date)
    seasons = sorted(p[p.game_date < d].season_label.unique())[-2:]
    q = p[(p.game_date < d) & (p.mins > 0) & p.season_label.isin(seasons)].copy()
    q = q.sort_values(["player_id", "game_date", "game_id"]).reset_index(drop=True)
    grp = q.groupby(["player_id", "season_label"])
    for c in METRICS + ["mins", "fga", "fg3a"] + (["blk"] if "blk" in q else []):
        q["cum_" + c] = grp[c].cumsum() - q[c]
    q["prior_n"] = grp.cumcount()
    cm = q.cum_mins.replace(0, np.nan)
    for c in METRICS:
        q["exp_" + c] = np.where(q.prior_n >= MIN_PRIOR, q["cum_" + c] / cm * q.mins, np.nan)
    blk = q["cum_blk"] if "cum_blk" in q else pd.Series(0.0, index=q.index)
    per = lambda c: (c / cm * 36).to_numpy()   # noqa: E731
    q["role_pre"] = [role_rule(a, b, c_, e, f_, g_, n, mp) for a, b, c_, e, f_, g_, n, mp in zip(
        per(q.cum_pts), per(q.cum_reb), per(q.cum_ast), per(q.cum_fg3a), per(q.cum_fga), per(blk), q.prior_n,
        (q.cum_mins / q.prior_n.replace(0, np.nan)).to_numpy())]
    return q


# ------------------------------------------------------------------ posições (ESPN por jogo, cache de pbp já usado pelas zonas)
def positions_from_pbp(pbp_dir, p, target, seasons, names):
    """player_id → G/F/C: posição de elenco que a ESPN registrou nos jogos ANTERIORES a `target` (moda por jogador).
    Vínculo ESPN → NBA pelo mesmo critério das zonas (nome no mesmo jogo e time, confirmado pelos arremessos)."""
    import zonas as ZZ
    out, cov = {}, {}
    for s in seasons:
        try:
            Z = ZZ.Zones(pbp_dir, p, target, s, names=names)
            if not Z.ok or not getattr(Z, "a2p", None):
                continue
            C = ZZ.load_cache(pbp_dir, s)
            PL = C["players"]
            G = C["games"].copy()
            G = G[pd.to_datetime(G.date) < pd.Timestamp(target)]
            PL = PL[PL.game_id.isin(set(G.game_id)) & PL.pos.isin(["G", "F", "C"])].copy()
            PL["pid"] = PL.athlete.astype(str).map(Z.a2p)
            PL = PL.dropna(subset=["pid"])
            for pid, v in PL.groupby("pid").pos:
                out.setdefault(int(pid), []).extend(v.tolist())
            cov[s] = Z.cover.get("jogadores_casados")
        except Exception as ex:   # noqa: BLE001
            print("::warning::posições pbp", s, repr(ex))
    pos = {pid: pd.Series(v).mode().iloc[0] for pid, v in out.items() if v}
    return pd.Series(pos, dtype=object), cov


# ------------------------------------------------------------------ concessão por grupo ATÉ A VÉSPERA de cada data
class AsOf:
    """Concessão de cada defesa a cada grupo (posição ou função), acumulada só com jogos ANTERIORES à data consultada."""

    def __init__(self, q, group, label):
        self.label = label
        c = q.dropna(subset=["exp_pts"]).copy()
        if isinstance(group, str):
            c["grp"] = c[group]
        else:
            c["grp"] = c.player_id.map(group)
        c = c.dropna(subset=["grp"])
        cols = {}
        for m in METRICS:
            cols["A_" + m] = (m, "sum")
            cols["E_" + m] = ("exp_" + m, "sum")
        d = c.groupby(["season_label", "opp_team_id", "grp", "game_date"]).agg(n=("game_id", "nunique"), **cols).reset_index()
        self.T = {}
        for k, v in d.groupby(["season_label", "opp_team_id", "grp"]):
            v = v.sort_values("game_date")
            self.T[(k[0], int(k[1]), k[2])] = (v.game_date.to_numpy(dtype="datetime64[ns]"),
                                              {c_: v[c_].cumsum().to_numpy(float) for c_ in ["n"] + [f"{a}_{m}" for a in "AE" for m in METRICS]})

    def get(self, season, defense, grp, date, m):
        """(razão encolhida, razão bruta, jogos, esperado) com jogos ESTRITAMENTE anteriores a `date`."""
        t = self.T.get((season, int(defense), grp))
        if t is None:
            return np.nan, np.nan, 0, 0.0
        dates, cum = t
        i = int(np.searchsorted(dates, np.datetime64(pd.Timestamp(date), "ns"), side="left")) - 1
        if i < 0:
            return np.nan, np.nan, 0, 0.0
        A, E = cum["A_" + m][i], cum["E_" + m][i]
        k = SHRINK[m]
        return (A + k) / (E + k), (A / E if E > 0 else np.nan), int(cum["n"][i]), float(E)


# ------------------------------------------------------------------ leitura integrada por jogador × mercado
def _pct(x, d=0):
    return "—" if x is None or not np.isfinite(x) else f"{x * 100:+.{d}f}%"


def _amb(x):
    return "—" if x is None or not np.isfinite(x) else f"{x * 100:.0f}%"


def _env_word(r):
    return "permissivo" if r > 1 + ENV_TOL else "restritivo" if r < 1 - ENV_TOL else "neutro"


def reading(fr, m, pos, role, oid, target, POS, ROLE, similar=None, abbr=None):
    """Responde às 9 perguntas de 10/12 para um jogador e um mercado. `fr` = quadro de history.player_games (só jogos < target)."""
    abbr = abbr or {}
    if m not in METRICS or fr is None or len(fr) < 8:
        return None
    S, L5 = fr, fr.tail(5)
    base, rec = float(S[m].mean()), float(L5[m].mean())
    out = dict(pos=pos, role=role, n=int(len(S)))
    # 1–2: habitual e recente
    obs = rec / base - 1 if base >= 1 else np.nan
    d = EV.driver(EV.wstats(S), EV.wstats(L5), m)
    out.update(base=round(base, 2), l5=round(rec, 2), var=None if not np.isfinite(obs) else round(obs, 3))
    # 3–4: adversários do L5 e da temporada, concessão à POSIÇÃO até a véspera de cada jogo
    cp = [POS.get(s, o, pos, dt, m)[0] if pos else np.nan for s, o, dt in zip(fr.season_label, fr.opp_team_id, fr.game_date)]
    cr = [ROLE.get(s, o, role, dt, m)[0] if (role and ROLE) else np.nan for s, o, dt in zip(fr.season_label, fr.opp_team_id, fr.game_date)]
    cc = fr.get(f"oppr_{m}", pd.Series(np.nan, index=fr.index)).to_numpy(float)   # coletiva (metodologia atual)
    cp, cr = np.asarray(cp, float), np.asarray(cr, float)
    c5, cS = np.nanmean(cp[-5:]) if np.isfinite(cp[-5:]).any() else np.nan, np.nanmean(cp) if np.isfinite(cp).any() else np.nan
    cover5 = int(np.isfinite(cp[-5:]).sum())
    out["adv_L5"] = [dict(opp=abbr.get(int(o), str(int(o))), d=f"{dt:%d/%m}", v=float(getattr(r, m)), pos=None if not np.isfinite(a) else round(a, 3),
                          col=None if not np.isfinite(b) else round(b, 3))
                     for (o, dt, a, b, r) in zip(L5.opp_team_id, L5.game_date, cp[-5:], cc[-5:], L5.itertuples())]
    out.update(pos_L5=None if not np.isfinite(c5) else round(c5, 3), pos_temp=None if not np.isfinite(cS) else round(cS, 3), cover_L5=cover5)
    if pos is None or cover5 < L5_MIN_COVER or not np.isfinite(cS) or not np.isfinite(obs):
        out["sintese"] = "insuficiente"
        out["txt"] = ("Leitura integrada indisponível: " + ("posição do jogador não identificada" if pos is None else
                      "média baixa demais para variação percentual" if not np.isfinite(obs) else
                      f"concessão à posição conhecida em só {cover5} dos 5 últimos adversários") + ".")
        return out
    cal = c5 / cS - 1
    out["cal_pos"] = round(cal, 3)
    if np.isfinite(cc[-5:]).sum() >= L5_MIN_COVER and np.isfinite(cc).any():
        out["cal_col"] = round(np.nanmean(cc[-5:]) / np.nanmean(cc) - 1, 3)
    rv5 = np.nanmean(cr[-5:]) if np.isfinite(cr[-5:]).any() else np.nan
    # 5: exposição, volume, participação, eficiência (decomposição do evidence.driver; soma das partes = variação)
    parts = {p_["lab"].split(" ")[0]: p_["part"] for p_ in (d or {}).get("parts") or []}
    out["partes"] = parts
    mins_part = parts.get("minutos")
    vol_part = next((v for k, v in parts.items() if k in ("volume", "oportunidades")), None)
    struct = False
    if np.isfinite(obs) and abs(obs) >= REL_CHG and d and d.get("parts"):
        delta = d["delta"]
        se = sum(v for v in (mins_part, vol_part) if v is not None and np.sign(v) == np.sign(delta))
        struct = abs(se) >= 0.5 * abs(delta)
    # 6: próximo adversário
    s_now = fr.season_label.iloc[-1]
    nx, nx_raw, nx_n, _ = POS.get(s_now, oid, pos, target, m)
    out.update(prox=None if not np.isfinite(nx) else round(nx, 3), prox_n=nx_n)
    cmp_ = (nx / c5 - 1) if np.isfinite(nx) else np.nan
    cond = "melhores" if cmp_ > ENV_TOL else "piores" if cmp_ < -ENV_TOL else "semelhantes" if np.isfinite(cmp_) else "desconhecidas"
    out["prox_vs_L5"], out["prox_cond"] = (None if not np.isfinite(cmp_) else round(cmp_, 3)), cond
    # 7: o próprio jogador diante de ambientes semelhantes ao do próximo jogo (mesma faixa de concessão à posição)
    own = None
    if np.isfinite(nx):
        band = _env_word(nx)
        mk = np.array([np.isfinite(x) and _env_word(x) == band for x in cp])
        if mk.sum():
            v = S[m].to_numpy(float)[mk]
            own = dict(faixa=band, n=int(mk.sum()), media=round(float(v.mean()), 2), rel=round(float(v.mean() / base - 1), 3) if base else None)
    out["proprio_semelhantes"] = own
    # 8: produtores semelhantes contra a defesa atual (reaproveita history.Opp.similar)
    out["semelhantes_defesa"] = (similar or {}).get("ratio") if similar else None
    # 9: síntese
    up = obs > 0
    if abs(obs) < REL_CHG:
        sint = "sem tendência recente"
        why = f"L5 {_pct(obs)} contra a temporada: sem mudança recente relevante (< 10%); o próximo ambiente é {_env_word(nx) if np.isfinite(nx) else 'desconhecido'} para {POS_LBL.get(pos, pos)}."
    elif struct:
        sint = "estrutural — contexto sustenta" if (cond != "piores" if up else cond != "melhores") else "estrutural — contexto atenua"
        why = ("A mudança vem sobretudo de exposição ou volume (" + ", ".join(f"{k} {v:+.1f}" for k, v in parts.items() if v is not None) +
               f"), não só dos adversários; as condições do próximo jogo são {cond} que as do L5.")
    elif np.sign(cal) == np.sign(obs) and abs(cal) >= 0.5 * abs(obs):
        easier = cal > 0
        if (cond in ("melhores", "semelhantes")) == easier and cond != "desconhecidas":
            sint = "mesma evidência"
            why = (f"A variação recente ({_pct(obs)}) acompanha o calendário: os adversários do L5 cederam {_amb(c5)} do esperado a {POS_LBL.get(pos, pos)} "
                   f"(temporada {_amb(cS)}). O próximo adversário cede {_amb(nx)}, condição {cond}: forma recente e adversário são a MESMA evidência e não se somam.")
        else:
            sint = "contexto contradiz"
            why = (f"A variação recente ({_pct(obs)}) acompanha o calendário ({'mais fácil' if easier else 'mais difícil'} para {POS_LBL.get(pos, pos)}: "
                   f"{_amb(c5)} × {_amb(cS)} na temporada), e o próximo adversário oferece condições {cond} ({_amb(nx)}): o contexto não sustenta a continuidade.")
    else:
        sint = "sem explicação no contexto"
        why = (f"A variação recente ({_pct(obs)}) não acompanha minutos, volume nem o calendário à posição ({_pct(cal)}); vem de eficiência/participação "
               "ou oscilação, que historicamente persiste pouco (excesso do L5 persiste ~13–30%).")
    out["sintese"] = sint
    role_txt = ""
    if role and np.isfinite(rv5):
        role_txt = f" Função ({role}, sinal fraco): adversários do L5 cederam {_amb(rv5)} do esperado."
    col_txt = f" Pela concessão coletiva (metodologia atual), a variação do calendário seria {_pct(out['cal_col'])}." if out.get("cal_col") is not None else ""
    ow = f" Ele mesmo, contra defesas de ambiente {own['faixa']} à posição: {own['media']:.1f} em {own['n']} jogos ({_pct(own['rel'])} da média)." if own else ""
    sm = f" Produtores semelhantes contra esta defesa: {_pct((similar or {}).get('ratio', np.nan) - 1)} da própria média ({similar.get('n')} jogos)." if similar and similar.get("ratio") else ""
    out["txt"] = (f"Habitual {base:.1f} {ML[m]}; L5 {rec:.1f} ({_pct(obs)}). Adversários do L5 ({', '.join(a['opp'] for a in out['adv_L5'])}) cederam {_amb(c5)} "
                  f"do esperado a {POS_LBL.get(pos, pos)}, contra {_amb(cS)} na temporada ({_pct(cal)})." + col_txt + role_txt +
                  f" Próximo adversário: {_amb(nx)} ({cond} que o L5)." + ow + sm + f" Síntese: {sint}. {why} Leitura descritiva, sem multiplicador e sem causalidade.")
    return out
