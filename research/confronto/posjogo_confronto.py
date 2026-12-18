"""Auditoria pós-jogo do confronto (item 14): de onde veio o erro e se o efeito do adversário se confirmou.

Gera HIPÓTESES, não ajuste: nada aqui muda parâmetro do motor. Cada hipótese sai com o tamanho da amostra
e o intervalo, e só vira mudança depois de um teste próprio fora da amostra.

Decomposição (escala log, por jogo e mercado): real/projetado = (minutos) × (volume por minuto) × (eficiência).
Projeção de referência: transferência multiplicativa (V3m) com os minutos do motor (V3).
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

COMP = dict(pts=("tsa", "pps", "pts"), fg3m=("fg3a", "fg3p", "fg3m"), reb=("reb", None, "reb"), ast=("ast", None, "ast"))
EFF_COL = dict(pps=("pts", "tsa"), fg3p=("fg3m", "fg3a"))
EPS = 0.5


def boot_slope(x, y, dates, reps=1000, seed=9):
    X = np.column_stack([np.ones(len(x)), x])
    b0 = float(np.linalg.lstsq(X, y, rcond=None)[0][1])
    ud = np.unique(dates)
    rng = np.random.default_rng(seed)
    idx = {d: np.flatnonzero(dates == d) for d in ud}
    bs = []
    for _ in range(reps):
        k = np.concatenate([idx[d] for d in rng.choice(ud, len(ud))])
        bs.append(np.linalg.lstsq(X[k], y[k], rcond=None)[0][1])
    return b0, float(np.quantile(bs, .05)), float(np.quantile(bs, .95))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True); ap.add_argument("--out", required=True)
    z = ap.parse_args()
    out = Path(z.out); out.mkdir(parents=True, exist_ok=True)
    P = pd.read_csv(Path(z.pred) / "previsoes_janela.csv.gz", dtype={"game_id": str}, parse_dates=["game_date"])
    P = P[P.minutes_numeric > 0].copy()
    rows, calib, fontes = [], [], []
    for m, (vol, eff, made) in COMP.items():
        d = P.copy()
        pm = d.v3_min
        pv = d["rn_" + vol] * d["f_" + vol]
        rv = d[vol] / d.minutes_numeric
        lm = np.log((d.minutes_numeric + EPS) / (pm + EPS))
        lv = np.log((rv * 36 + EPS) / (pv * 36 + EPS))
        if eff:
            mk, at = EFF_COL[eff]
            pe = d["en_" + eff] * d["f_" + eff]
            re_ = d[mk] / d[at].where(d[at] > 0)
            le = np.log((re_.fillna(pe) + 0.05) / (pe + 0.05))
        else:
            le = pd.Series(0.0, index=d.index)
        mu = d[f"{m}_V3m"]
        lo, hi = d[f"{m}_V3m_p10"], d[f"{m}_V3m_p90"]
        fora = (d[m] < lo) | (d[m] > hi)
        parts = pd.DataFrame(dict(minutos=lm, volume=lv, eficiencia=le))
        fonte = parts.abs().idxmax(axis=1).where(fora, "dentro da faixa")
        r = pd.DataFrame(dict(game_date=d.game_date, game_id=d.game_id, player_id=d.player_id, mercado=m, real=d[m], projetado=mu,
                              p10=lo, p90=hi, log_minutos=lm, log_volume=lv, log_eficiencia=le, fonte_do_erro=fonte,
                              fator_volume=d["f_" + vol], obs_defesa=d.obs_defesa))
        rows.append(r)
        for f_ in ["dentro da faixa", "minutos", "volume", "eficiencia"]:
            fontes.append(dict(mercado=m, fonte=f_, n=int((fonte == f_).sum()), parte=float((fonte == f_).mean())))
        # o fator do adversário se confirmou? volume realizado contra o adversário ÷ volume neutro do jogador
        ok = (d["rn_" + vol] > 0) & d["f_" + vol].notna() & (d.minutes_numeric >= 10)
        x = (d["f_" + vol] - 1)[ok].to_numpy()
        y = (rv / d["rn_" + vol] - 1)[ok].to_numpy()
        y = np.clip(y, -1.5, 3)
        b, blo, bhi = boot_slope(x, y, d.game_date[ok].to_numpy())
        xt = (d["ft_" + vol] - 1)[ok].to_numpy()
        bt, btlo, bthi = boot_slope(xt, y, d.game_date[ok].to_numpy())
        calib.append(dict(mercado=m, componente=vol, n=int(ok.sum()), desvio_fator=float(np.std(x)),
                          inclinacao_perfil=b, ic90_perfil=f"[{blo:+.2f}, {bhi:+.2f}]", inclinacao_defesa_inteira=bt, ic90_defesa=f"[{btlo:+.2f}, {bthi:+.2f}]"))
    R = pd.concat(rows, ignore_index=True)
    R.to_csv(out / "posjogo_linhas.csv.gz", index=False)
    F = pd.DataFrame(fontes); C = pd.DataFrame(calib)
    F.to_csv(out / "posjogo_fontes.csv", index=False); C.to_csv(out / "posjogo_fator.csv", index=False)
    # hipóteses automáticas (só descrição; cada uma pede teste próprio)
    hip = []
    for r in C.itertuples():
        lo, hi = [float(v) for v in r.ic90_perfil.strip("[]").split(",")]
        if lo <= 0:
            hip.append(f"{r.mercado}: sem evidência firme de que o fator do adversário ({r.componente}) antecipe o volume real nesta janela "
                       f"(inclinação {r.inclinacao_perfil:.2f}, IC90 {r.ic90_perfil}).")
        elif hi < 1:
            hip.append(f"{r.mercado}: o fator do adversário ({r.componente}) se confirmou só em parte (inclinação {r.inclinacao_perfil:.2f}, IC90 {r.ic90_perfil}); "
                       f"hipótese: encolher mais o fator (kp maior) para este componente.")
        elif lo > 1:
            hip.append(f"{r.mercado}: o efeito do adversário veio maior que o previsto (inclinação {r.inclinacao_perfil:.2f}); hipótese: encolhimento excessivo.")
        else:
            hip.append(f"{r.mercado}: o fator do adversário ({r.componente}) se confirmou na escala prevista (inclinação {r.inclinacao_perfil:.2f}, IC90 {r.ic90_perfil}), "
                       f"mas varia pouco entre adversários (desvio {r.desvio_fator:.1%}).")
    for m, g in F[F.fonte != "dentro da faixa"].groupby("mercado"):
        top = g.sort_values("n").iloc[-1]
        hip.append(f"{m}: a maior fonte dos erros fora da faixa 10–90 é {top.fonte} ({top.n} de {int(g.n.sum())} casos).")
    (out / "posjogo_hipoteses.json").write_text(json.dumps(hip, indent=1, ensure_ascii=False))
    print(F.to_string()); print(C.to_string()); print("\n".join(hip))


if __name__ == "__main__":
    main()
