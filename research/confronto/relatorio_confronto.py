"""Relatório comparativo do confronto (itens 11 a 13): resultados do backtest, do mercado e do pós-jogo,
mais exemplos reais por jogo (ordenados pelo horário) no formato do item 12.

Os exemplos são REPLAY: a projeção é a do backtest (minutos do V3, sem status de lesão nem escalação do
dia) contra as odds da Betano gravadas antes do jogo. Servem para mostrar o método, não para apostar.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from challengers.bdh_io import TEAM_ALIAS   # noqa: E402

ML = dict(pts="pontos", reb="rebotes", ast="assistências", fg3m="cestas de 3")
SHOW = ["V1_normalizacao", "V2_perfil", "V2t_defesa_inteira", "V3m_transfer_mult", "V3a_transfer_adit", "V4_contexto", "V5_completo"]
SP = "America/Sao_Paulo"


def pct(x, d=2):
    return "—" if pd.isna(x) else f"{x * 100:+.{d}f}%".replace(".", ",")


def taxa(x, d=1):
    return "—" if pd.isna(x) else f"{x * 100:.{d}f}%".replace(".", ",")


def ic(s_):
    return str(s_).replace(".", ",").replace(", +", "; +").replace(", -", "; -")


def ic_pct(s_):
    a, b = (float(v) for v in str(s_).strip("[]").split(","))
    return f"[{a * 100:+.1f}%; {b * 100:+.1f}%]".replace(".", ",")


def num(x, d=1):
    return "—" if pd.isna(x) else f"{x:.{d}f}".replace(".", ",")


def classe(r, ver):
    """Classificação do item 11, regra fixa (documentada em research/confronto/LEIA.md)."""
    if r.prior_games < 15 or r.obs_defesa < 40:
        return "dados insuficientes"
    if not r.passa_V3m:
        return "sem valor"
    validado = ver.get((r.metric, "V3m_transfer_mult")) == "melhorou"
    if r.passa_V0 and r.side_V0 == r.side:
        if validado and abs(r.min_ctx - r.v3_min) <= 3:
            return "fundamentada"
        return "condicional"
    return "experimental"


def exemplos(B, P, ver, dias):
    P = P.copy()
    rows = []
    for m in ML:
        b = B[B.metric == m].copy()
        if b.empty:
            continue
        ev = b.p_V3m * b.odd - 1
        b["ev"] = ev
        # mesma regra do painel: odd ≥ 1,50, odd ≥ odd mínima do modelo e chance > casa sem margem + 12 p.p.
        b["ok3"] = (b.odd >= 1.5) & (ev >= 0) & b.nv.notna() & (b.p_V3m > b.nv + 0.12)
        b["ok0"] = (b.odd >= 1.5) & (b.p_V0 * b.odd - 1 >= 0) & b.nv.notna() & (b.p_V0 > b.nv + 0.12)
        for (event, key), g in b.groupby(["event", "key"]):
            r0 = g.iloc[0]
            best = g[g.ok3].sort_values("ev").tail(1)
            if best.empty:                                       # sem sinal: mostra a linha principal, lado do modelo
                mm = g[(g.line == g.linha_principal) & g.nv.notna()]
                best_show = mm.assign(pp=mm.p_V3m).sort_values("pp").tail(1)
            else:
                best_show = best
            best0 = g[g.ok0].assign(ev0=g.p_V0 * g.odd - 1).sort_values("ev0").tail(1)
            pr = P.iloc[int(r0.row)]
            main = g[g.line == g.linha_principal]
            rec = dict(event=event, start=r0.start, game_date=r0.game_date, player=pr.player_name, team=TEAM_ALIAS.get(int(pr.team_id), ""),
                       opp=TEAM_ALIAS.get(int(pr.opp_team_id), ""), home=pr.home, metric=m, prior_games=pr.prior_games, obs_defesa=pr.obs_defesa,
                       temporada=pr[f"{m}_temporada"], L10=pr[f"{m}_L10"], neutro=pr[f"{m}_neutro"], fator=pr[f"{m}_fator"],
                       fator_defesa=pr[f"{m}_fator_defesa"], v3_min=pr.v3_min, min_ctx=pr.min_ctx, mu_V0=pr[f"{m}_V0"], mu_V3m=pr[f"{m}_V3m"],
                       mu_V5=pr[f"{m}_V5"], p10=pr[f"{m}_V3m_p10"], p90=pr[f"{m}_V3m_p90"], real=pr[m],
                       linha_principal=r0.linha_principal, nv_over=main.nv_over.iloc[0] if len(main) else np.nan,
                       passa_V3m=len(best) > 0, passa_V0=len(best0) > 0, side_V0=best0.side.iloc[0] if len(best0) else None)
            if len(best_show):
                x = best_show.iloc[0]
                rec.update(side=x.side, line=x.line, odd=x.odd, p=x.p_V3m, p_V0=x.p_V0, nv=x.nv, ev=x.ev, win=x.win, min_antes=x.min_antes)
            else:
                rec.update(side=None, line=np.nan, odd=np.nan, p=np.nan, p_V0=np.nan, nv=np.nan, ev=np.nan, win=np.nan, min_antes=np.nan)
            rows.append(rec)
    E = pd.DataFrame(rows)
    E = E[E.game_date.isin(dias)]
    E["classe"] = [classe(r, ver) for r in E.itertuples()]
    E["efeito_pct"] = E.fator - 1
    E["efeito_unid"] = E.neutro * (E.fator - 1)
    E["ctx_unid"] = E.mu_V3m * (E.min_ctx / E.v3_min - 1)
    return E


def bloco_exemplos(E, limite_por_jogo=6):
    L = []
    order = ["fundamentada", "condicional", "experimental", "sem valor", "dados insuficientes"]
    for (start, event), g in E.sort_values("start").groupby(["start", "event"], sort=False):
        r0 = g.iloc[0]
        hora = pd.Timestamp(start).tz_convert(SP).strftime("%d/%m %Hh%M")
        times = sorted({(r.team, r.home) for r in g.itertuples()}, key=lambda t: t[1])
        jogo = " @ ".join(t[0] for t in times) if len(times) == 2 else r0.team
        cont = g.classe.value_counts().reindex(order).fillna(0).astype(int)
        L.append(f"\n### {jogo} · {hora} (Brasília)\n")
        L.append("Mercados cobertos: " + ", ".join(f"{k} {v}" for k, v in cont.items() if v) + ".\n")
        g = g.assign(o=g.classe.map({k: i for i, k in enumerate(order)})).sort_values(["o", "ev"], ascending=[True, False]).head(limite_por_jogo)
        L.append("| Jogador · mercado | Habitual (temp. / L10) | Normalizada | Adversário cede (perfil / defesa) | Efeito | Contexto | Esperado (sombra / oficial) | Faixa 10–90 | Melhor linha Betano | Chance sombra / oficial / casa s/ margem | Classe | Real |")
        L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for r in g.itertuples():
            linha = "—" if r.side is None else f"{'Mais' if r.side == 'over' else 'Menos'} {num(r.line)} @ {num(r.odd, 2)} ({num(r.min_antes, 0)} min antes)"
            ch = "—" if r.side is None else f"{num(r.p * 100, 0)}% / {num(r.p_V0 * 100, 0)}% / {num(r.nv * 100, 0) + '%' if pd.notna(r.nv) else 's/ dois lados'}"
            res = "" if pd.isna(r.win) else (" ✓" if r.win == 1 else " ✗")
            L.append(f"| {r.player} · {ML[r.metric]} | {num(r.temporada)} / {num(r.L10)} | {num(r.neutro)} | {pct(r.fator - 1, 1)} / {pct(r.fator_defesa - 1, 1)} | "
                     f"{pct(r.efeito_pct, 1)} = {num(r.efeito_unid, 2)} un. | {num(r.ctx_unid, 2)} un. ({num(r.min_ctx)} min) | {num(r.mu_V3m)} / {num(r.mu_V0)} | "
                     f"{num(r.p10, 0)}–{num(r.p90, 0)} | {linha} | {ch} | {r.classe} | {num(r.real, 0)}{res} |")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bt", required=True); ap.add_argument("--mkt", required=True); ap.add_argument("--pj", required=True)
    ap.add_argument("--names"); ap.add_argument("--out", required=True); ap.add_argument("--dias", default="2026-12-16,2026-12-17")
    z = ap.parse_args()
    bt, mk, pj = Path(z.bt), Path(z.mkt), Path(z.pj)
    meta = json.loads((bt / "meta.json").read_text())
    V = pd.read_csv(bt / "veredito.csv")
    M = pd.read_csv(bt / "metricas.csv")
    ver = {(r.mercado, r.variante): r.veredito for r in V.itertuples()}
    L = ["# Confronto jogador × defesa: relatório comparativo (sombra)\n",
         f"Base até {meta['base_ultima_data']} · DESENV {', '.join(meta['desenv'])} · VALID {meta['valid']} · TESTE {meta['teste']} · "
         f"{format(meta['elegiveis'], ',').replace(',', '.')} linhas elegíveis · núcleo de perfil escolhido na VALID: h = {num(meta['fator_escolhido']['h'], 2)}, kp = {meta['fator_escolhido']['kp']}.\n",
         "Régua (a mesma das rodadas anteriores): ganho ≥ 0,5% do erro absoluto médio do motor atual com IC 95% < 0 na VALID, confirmado no TESTE "
         "com IC < 0 e p de Holm < 0,05 na família de 96 comparações. IC por reamostragem de datas.\n",
         "## 1. Erro da média (MAE) contra o motor atual\n", "Variação relativa do MAE (negativo = erra menos). VALID / TESTE.\n"]
    mk_ = ["pts", "reb", "ast", "fg3m", "stl", "blk", "fga", "fg3a", "pra", "pr", "pa", "ra"]
    L.append("| Variante | " + " | ".join(mk_) + " |"); L.append("|---" * (len(mk_) + 1) + "|")
    for v in SHOW:
        cells = []
        for m in mk_:
            r = V[(V.mercado == m) & (V.variante == v)].iloc[0]
            star = "**" if r.veredito == "melhorou" else ""
            cells.append(f"{star}{pct(r.valid_rel)} / {pct(r.teste_rel)}{star}")
        L.append(f"| {v} | " + " | ".join(cells) + " |")
    base = M[(M.variante == "V0_motor_atual") & M.mercado.isin(["pts", "reb", "ast", "fg3m"])][["temporada", "mercado", "mae", "vies", "n"]]
    L.append("\nMAE do motor atual (réplica) para referência: " + "; ".join(f"{r.mercado} {r.temporada} {num(r.mae, 3)}" for r in base.itertuples()) + ".\n")
    L.append("Vereditos: " + ", ".join(f"{k} {v}" for k, v in V.veredito.value_counts().items()) + ".\n")
    L.append("Atenção: a primeira rodada do TESTE usou p empírico da reamostragem (400 réplicas) e deu 0 \"melhorou\" e 10 \"precisa de mais evidência\". "
             "Depois de ver esse resultado, o p passou para a aproximação normal (1000 réplicas), porque o p empírico tem piso que impede qualquer item de passar no Holm com 96 testes. "
             "O único \"melhorou\" (fg3a, V5_completo, p de Holm 0,048) só aparece com o método novo. Trate como indício, não como confirmação.\n")
    for f, title in (("calibracao_vs_casa.csv", "## 2. Probabilidade contra o mercado sem margem (consenso das casas americanas)\n"),):
        C = pd.read_csv(mk / f)
        L.append(title)
        L.append("Brier na linha principal do consenso, última coleta antes do jogo. Positivo = o modelo erra mais que a casa. "
                 "A coluna “combinação” mede se o modelo acrescenta algo ao mercado (regressão logística casa + modelo, deixando um dia de fora).\n")
        L.append("| Mercado | n | Brier casa | Δ oficial (V0) | Δ sombra (V3m) | Combinação − casa (V3m) | Peso do modelo |")
        L.append("|---|---|---|---|---|---|---|")
        for r in C.itertuples():
            L.append(f"| {r.mercado} | {r.n} | {num(r.brier_casa, 4)} | {num(r.d_V0_vs_casa, 4)} {ic(r.d_V0_ic90)} | {num(r.d_V3m_vs_casa, 4)} {ic(r.d_V3m_ic90)} | "
                     f"{num(r.combo_V3m_menos_casa, 5)} {ic(r.combo_V3m_ic90)} | {num(r.peso_modelo_V3m, 2)} |")
    R = pd.read_csv(mk / "betano_retorno.csv")
    L.append("\n## 3. Retorno com as odds reais da Betano (12 a 17/12)\n")
    L.append("Uma entrada por jogador e mercado (a de maior valor esperado). Regra do painel: odd ≥ 1,50, odd ≥ odd mínima do motor e chance > casa sem margem + 12 p.p. IC 90% por reamostragem de datas.\n")
    L.append("| Variante | Critério | n | Acerto | Chance média | Odd média | Retorno por unidade |"); L.append("|---|---|---|---|---|---|---|")
    for r in R.itertuples():
        L.append(f"| {r.variante} | {r.criterio} | {r.n} | {taxa(r.acerto)} | {taxa(r.chance_media)} | {num(r.odd_media, 2)} | {pct(r.retorno_por_unidade, 1)} {ic_pct(r.ic90)} |")
    O = pd.read_csv(mk / "reacao_forma_recente.csv")
    L.append("\n## 4. O mercado exagera a forma recente?\n")
    L.append("Forma = (média dos últimos 10 − média da temporada) ÷ média da temporada. Inclinações por regressão; IC 90% por datas. "
             "“Linha segue a forma” > 0 quer dizer que a casa move a linha com a forma. “Real − linha” < 0 seria exagero da casa (quem está quente fica abaixo da linha).\n")
    L.append("| Mercado | n | Linha segue a forma | Real − linha | Real − oficial (V0) | Real − sombra (V3m) |"); L.append("|---|---|---|---|---|---|")
    for r in O.itertuples():
        L.append(f"| {r.mercado} | {r.n} | {num(r.linha_segue_forma, 2)} {ic(r.linha_segue_forma_ic90)} | {num(r.real_menos_linha, 2)} {ic(r.real_menos_linha_ic90)} | "
                 f"{num(r.real_menos_V0, 2)} {ic(r.real_menos_V0_ic90)} | {num(r.real_menos_V3m, 2)} {ic(r.real_menos_V3m_ic90)} |")
    PF = pd.read_csv(pj / "posjogo_fator.csv"); hip = json.loads((pj / "posjogo_hipoteses.json").read_text())
    L.append("\n## 5. Pós-jogo: o efeito do adversário se confirmou?\n")
    L.append("Inclinação entre o fator previsto (antes do jogo) e o volume realizado contra o adversário, relativo ao volume neutro do jogador. 1 = confirmou na escala prevista; 0 = nada.\n")
    L.append("| Mercado | Componente | n | Desvio do fator | Inclinação (perfil) | Inclinação (defesa inteira) |"); L.append("|---|---|---|---|---|---|")
    for r in PF.itertuples():
        L.append(f"| {r.mercado} | {r.componente} | {r.n} | {taxa(r.desvio_fator)} | {num(r.inclinacao_perfil, 2)} {ic(r.ic90_perfil)} | {num(r.inclinacao_defesa_inteira, 2)} {ic(r.ic90_defesa)} |")
    L.append("\nHipóteses geradas (não aplicadas):\n" + "\n".join(f"- {h}" for h in hip) + "\n")
    B = pd.read_csv(mk / "betano_casado.csv.gz", dtype={"game_id": str, "event": str}, parse_dates=["game_date"])
    B["start"] = pd.to_datetime(B.start, utc=True)
    P = pd.read_csv(bt / "previsoes_janela.csv.gz", dtype={"game_id": str}, parse_dates=["game_date"])
    if "player_name" not in P and z.names:
        P = P.merge(pd.read_csv(z.names, header=None, names=["player_id", "player_name"]).drop_duplicates("player_id"), on="player_id", how="left")
    dias = pd.to_datetime(z.dias.split(","))
    E = exemplos(B, P, ver, dias)
    E.to_csv(Path(z.out) / "exemplos.csv", index=False)
    L.append("\n## 6. Exemplos reais (replay com odds gravadas da Betano)\n")
    L.append("Cada linha segue a ordem do item 1: identidade (habitual), normalização (neutra), o que o adversário cede, efeito em % e unidades, "
             "contexto, esperado, faixa provável, e só então o mercado. “Real” é o resultado do jogo (✓/✗ na linha indicada). "
             "Contagem de classes por dia: " + "; ".join(f"{d.date()}: " + ", ".join(f"{k} {v}" for k, v in E[E.game_date == d].classe.value_counts().items()) for d in dias) + ".\n")
    L.append(bloco_exemplos(E))
    Path(z.out).mkdir(parents=True, exist_ok=True)
    (Path(z.out) / "RELATORIO.md").write_text("\n".join(L) + "\n")
    print("\n".join(L[:60]))


if __name__ == "__main__":
    main()
