"""Rodadas com auditoria pendente (Motor BDH, 09/12): a auditoria não depende de haver jogos no dia.

Lista, em ordem, as rodadas anteriores a --target (janela de --dias) que têm registro pré-jogo e ainda não foram conferidas:
  selecoes  seleções gravadas (reports/<d>/*_SELECOES_*.csv) sem página de auditoria BDH_*_AUDITORIA_<d>_*.html em nenhuma data
  sombra    registros de sombra (reports/<d>/*_SOMBRA_*.csv) sem linhas da rodada em ops/sombra_avaliacao.csv
  intel     livro de teses (intel/<d>/TESES_*) sem intel/<d>/AUDITORIA_*.json
Só lê; quem confere é a rotina de cada camada, que já é idempotente (uma vez por rodada).
A pendência sai dos ARTEFATOS de cada camada (não de um marcador): uma falha parcial continua pendente e é refeita na próxima manhã.

Marcador da manhã (ops/<d>/auditoria_manha.csv): uma linha por etapa, com status "iniciada" e, ao fim, "concluida"
(nada pendente) ou "incompleta" (com o que faltou). O agendador não trata a existência do arquivo como conclusão:
dispara de novo enquanto houver pendência, no máximo MAX_TENTATIVAS por dia.
Uso: python ops_src/ops/pendentes.py --records records --target 2026-12-10 --kind selecoes|sombra|intel|todas
     python ops_src/ops/pendentes.py --records records --target 2026-12-10 --marcar iniciada|fim --run-id <id>
"""
import argparse
import datetime as dt
import glob
from pathlib import Path

import pandas as pd

KINDS = ("selecoes", "sombra", "intel")
MAX_TENTATIVAS = 3


def days_before(target, n):
    t = dt.date.fromisoformat(target)
    return [str(t - dt.timedelta(days=k)) for k in range(n, 0, -1)]


def pending(records, target, kind, n=10):
    R = Path(records)
    out = []
    if kind == "sombra":
        led = R / "ops" / "sombra_avaliacao.csv"
        done = set(pd.read_csv(led, usecols=["target_date"], dtype=str).target_date) if led.exists() and led.stat().st_size else set()
    for d in days_before(target, n):
        if kind == "selecoes":
            if glob.glob(str(R / "reports" / d / "BDH_*_SELECOES_*.csv")) and not glob.glob(str(R / "reports" / "*" / f"BDH_*_AUDITORIA_{d}_*.html")):
                out.append(d)
        elif kind == "sombra":
            if glob.glob(str(R / "reports" / d / "BDH_*_SOMBRA_*.csv")) and d not in done:
                out.append(d)
        elif kind == "intel":
            if glob.glob(str(R / "intel" / d / "TESES_*")) and not glob.glob(str(R / "intel" / d / "AUDITORIA_*.json")):
                out.append(d)
        else:
            raise ValueError(kind)
    return out


def pending_all(records, target, n=10):
    """União das pendências das três camadas: {camada: [rodadas]} só com as camadas que têm algo pendente."""
    return {k: v for k in KINDS if (v := pending(records, target, k, n))}


def marker_path(records, target):
    return Path(records) / "ops" / target / "auditoria_manha.csv"


def attempts(records, target):
    p = marker_path(records, target)
    if not p.exists() or not p.stat().st_size:
        return 0
    m = pd.read_csv(p, dtype=str)
    return int((m.get("status", pd.Series(dtype=str)) == "iniciada").sum())


def mark(records, target, status, run_id, now=None):
    """status 'iniciada' (antes de conferir) ou 'fim' (depois): 'fim' vira 'concluida' se nada ficou pendente, senão 'incompleta'."""
    now = now or dt.datetime.now(dt.timezone.utc)
    left = pending_all(records, target)
    st = status if status == "iniciada" else ("concluida" if not left else "incompleta")
    p = marker_path(records, target); p.parent.mkdir(parents=True, exist_ok=True)
    row = pd.DataFrame([dict(run_id=run_id, checked_utc=now.strftime("%Y-%m-%dT%H:%M:%SZ"), status=st,
                             pendentes=";".join(f"{k}:{' '.join(v)}" for k, v in left.items()) or "nenhuma")])
    row.to_csv(p, mode="a", header=not p.exists() or not p.stat().st_size, index=False)
    return st, left


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True); ap.add_argument("--target", required=True)
    ap.add_argument("--kind", choices=list(KINDS) + ["todas"]); ap.add_argument("--dias", type=int, default=10)
    ap.add_argument("--marcar", choices=["iniciada", "fim"]); ap.add_argument("--run-id", default="local")
    z = ap.parse_args(argv)
    if z.marcar:
        st, left = mark(z.records, z.target, z.marcar, z.run_id)
        print(f"auditoria {st}; pendentes: {left or 'nenhuma'}")
    elif z.kind == "todas":
        print(" ".join(sorted({d for v in pending_all(z.records, z.target, z.dias).values() for d in v})))
    else:
        print(" ".join(pending(z.records, z.target, z.kind, z.dias)))


if __name__ == "__main__":
    main()
