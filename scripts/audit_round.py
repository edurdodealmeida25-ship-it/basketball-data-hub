"""BDH V7.1 — auditoria de uma rodada prospectiva e livro de confirmação.

Compara projeções SOMBRA registradas antes dos jogos com o que aconteceu:
1) participação: quem foi projetado e não entrou em quadra (com o status declarado, se havia);
2) erro do V3 e das candidatas congeladas, na mesma amostra (quem jogou).
Só linhas geradas antes do início do jogo contam para a confirmação. A decisão sobre as candidatas
é tomada UMA vez, quando o livro atingir o tamanho mínimo pré-registrado — sem espiar antes.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from challengers import bdh_io   # noqa: E402

M = ["pts", "reb", "ast", "fg3m"]
MIN_N = 3000


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--projections", required=True, nargs="+", help="um ou mais registros da mesma data")
    ap.add_argument("--players", required=True); ap.add_argument("--ledger", required=True, help="pasta do livro: um arquivo por rodada, gravado uma única vez")
    ap.add_argument("--summary")
    z = ap.parse_args()
    q = pd.concat([pd.read_csv(f, dtype={"game_id": str}).assign(record_file=f) for f in z.projections], ignore_index=True)
    if "generated_at_utc" not in q.columns:
        q["generated_at_utc"] = ""
    # vários registros no dia: vale, para cada jogador, o último gerado ANTES do início do jogo dele
    q["_pre"] = q.record_type.eq("prospective_shadow_candidate_not_promoted")
    q = q.sort_values(["_pre", "generated_at_utc"]).drop_duplicates(["player_id", "team_id"], keep="last").drop(columns="_pre")
    date = pd.Timestamp(q.target_date.iloc[0])
    p = bdh_io.standardize(bdh_io.read_any(z.players), "players")
    act = p[p.game_date == date]
    teams_done = set(act.team_id)
    if not teams_done:
        print(json.dumps(dict(status="resultados_indisponiveis", target_date=str(date.date()), base_max_date=str(p.game_date.max().date()))))
        return
    expected = set(q.team_id)
    if not expected.issubset(teams_done):          # rodada ainda incompleta na fonte: não auditar pela metade
        print(json.dumps(dict(status="resultados_parciais", target_date=str(date.date()), times_com_resultado=len(expected & teams_done), times_projetados=len(expected))))
        return
    q = q[q.team_id.isin(teams_done)].copy()
    a = act[act.minutes_numeric > 0][["player_id", "team_id", "minutes_numeric"] + M].rename(columns={c: "real_" + c for c in M} | {"minutes_numeric": "real_min"})
    j = q.merge(a, on=["player_id", "team_id"], how="left")
    j["played"] = j.real_min.notna()
    j["counts_for_confirmation"] = j.record_type.eq("prospective_shadow_candidate_not_promoted") & j.played & j.valid_projection
    led = Path(z.ledger)
    mine = led / f"{date.date()}.csv"
    if mine.exists() or (z.summary and Path(z.summary).exists()):
        raise SystemExit(f"Rodada {date.date()} já auditada: registros anteriores não são sobrescritos")
    j["target_date"] = str(date.date())
    led.mkdir(parents=True, exist_ok=True)
    j.to_csv(mine, index=False)
    allr = pd.concat([pd.read_csv(f, dtype={"game_id": str}) for f in sorted(led.glob("20*.csv"))], ignore_index=True)
    dnp = j[~j.played]
    summ = dict(status="ok", target_date=str(date.date()), projetados=int(len(j)), nao_jogaram=int(len(dnp)), taxa_dnp=float(1 - j.played.mean()),
                minutos_fantasma_v3=float(dnp.v3_min.sum()), dnp_por_status=dnp.status.value_counts().to_dict(),
                dnp_marcados_fora=int((dnp.status == "out").sum()), dnp_sem_aviso=int((dnp.status != "out").sum()))
    c = allr[allr.counts_for_confirmation.astype(bool)]
    summ["livro"] = dict(rodadas=int(c.target_date.nunique()), n=int(len(c)), minimo_para_decidir=MIN_N, pode_decidir=bool(len(c) >= MIN_N))
    if len(c) >= MIN_N:                                               # só mostra erros acumulados quando a decisão é permitida
        r = {}
        for s in M:
            y = c["real_" + s]
            r[s] = {name: dict(mae=float((c[col + s] - y).abs().mean()), rmse=float(np.sqrt(((c[col + s] - y) ** 2).mean())))
                    for name, col in (("V3", "v3_"), ("DEC_media", "dec_mean_"), ("DEC_mediana", "dec_med_"))}
        summ["confirmacao"] = r
    if z.summary:
        Path(z.summary).parent.mkdir(parents=True, exist_ok=True)
        Path(z.summary).write_text(json.dumps(summ, indent=1, ensure_ascii=False))
    print(json.dumps(summ, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
