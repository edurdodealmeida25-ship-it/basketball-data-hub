"""Rodadas com auditoria pendente (Motor BDH, 09/12): a auditoria não depende de haver jogos no dia.

Lista, em ordem, as rodadas anteriores a --target (janela de --dias) que têm registro pré-jogo e ainda não foram conferidas:
  selecoes  seleções gravadas (reports/<d>/*_SELECOES_*.csv) sem página de auditoria BDH_*_AUDITORIA_<d>_*.html em nenhuma data
  sombra    registros de sombra (reports/<d>/*_SOMBRA_*.csv) sem linhas da rodada em ops/sombra_avaliacao.csv
  intel     livro de teses (intel/<d>/TESES_*) sem intel/<d>/AUDITORIA_*.json
Só lê; quem confere é a rotina de cada camada, que já é idempotente (uma vez por rodada).
Uso: python ops_src/ops/pendentes.py --records records --target 2026-12-10 --kind selecoes
"""
import argparse
import datetime as dt
import glob
from pathlib import Path

import pandas as pd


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


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--records", required=True); ap.add_argument("--target", required=True)
    ap.add_argument("--kind", required=True, choices=["selecoes", "sombra", "intel"]); ap.add_argument("--dias", type=int, default=10)
    z = ap.parse_args(argv)
    print(" ".join(pending(z.records, z.target, z.kind, z.dias)))


if __name__ == "__main__":
    main()
