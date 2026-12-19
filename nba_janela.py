"""Captura de odds da NBA antes de cada horário de jogo (Eduardo, 19/12/2026: odd da Betano pelo menos 1 h antes).

O cron do GitHub é "melhor esforço" e pula horários (em 18/12 nenhuma captura agendada rodou entre 18h20 e 21h de
Brasília). O laço do agendador (bdh-scheduler.yml, de 5 em 5 min) chama este script a cada volta: ele diz se é hora de
disparar o lote completo (nba-full.yml) para algum horário de início do dia.

Janela: de 80 a 65 min antes de cada horário distinto de início. A captura da odds-api.net vale 90 min no painel do
site, então uma captura nessa janela chega ao painel mais de 1 h antes e vale até o início. Não dispara se já houver,
desde o começo da janela, lote NBA_FULL fechado sem falha e com eventos, ou reservado há menos de 20 min (em curso),
no registro de uso (ops/oddsbr_usage.csv).
Uso: python3 nba_janela.py --records <checkout de bdh/prospective-records>   (imprime DISPARAR <início> ou nada)
"""
import argparse
import csv
import datetime as dt
from pathlib import Path

ANTES_MAX = dt.timedelta(minutes=80)
ANTES_MIN = dt.timedelta(minutes=65)
RESERVA_VIVA = dt.timedelta(minutes=20)   # reserva mais velha que isso é lote que caiu (cancelado ou estourado)


def inicios(records, agora):
    """Horários de início (UTC) da rodada de hoje, pela fixtures.csv mais nova do BDH (mesma data de nba_full.py)."""
    dia = (agora - dt.timedelta(hours=10)).date().isoformat()
    pasta = Path(records) / 'prospective' / dia
    dirs = sorted(p for p in pasta.iterdir() if p.is_dir()) if pasta.is_dir() else []
    for d in reversed(dirs):
        f = d / 'fixtures.csv'
        if f.is_file():
            with open(f, newline='', encoding='utf-8') as fh:
                return sorted({dt.datetime.fromisoformat(r['start_utc']) for r in csv.DictReader(fh) if r.get('start_utc')})
    return []


def lotes(records):
    f = Path(records) / 'ops' / 'oddsbr_usage.csv'
    if not f.is_file():
        return []
    with open(f, newline='', encoding='utf-8') as fh:
        return [r for r in csv.reader(fh)][1:]


def coberto(rows, desde, agora=None):
    """Há lote NBA_FULL útil desde `desde`? Fechado sem falha e com eventos, ou reservado há menos de 20 min."""
    for r in rows:
        try:
            quando = dt.datetime.fromisoformat(r[0])
        except (ValueError, IndexError):
            continue
        if len(r) < 8 or r[2] != 'NBA_FULL' or quando < desde:
            continue
        if r[3] == 'reserved' and (agora is None or agora - quando < RESERVA_VIVA):
            return True
        if r[3] == 'full' and int(r[6] or 0) > 0 and r[7] == '0':
            return True
    return False


def decidir(inicios_utc, rows, agora):
    """Primeiro horário de início cuja janela está aberta e ainda sem lote; None se nada a fazer."""
    for s in inicios_utc:
        if s - ANTES_MAX <= agora <= s - ANTES_MIN and not coberto(rows, s - ANTES_MAX - dt.timedelta(minutes=5), agora):
            return s
    return None


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--records', required=True)
    a = ap.parse_args()
    agora = dt.datetime.now(dt.timezone.utc)
    s = decidir(inicios(a.records, agora), lotes(a.records), agora)
    if s:
        print('DISPARAR', s.isoformat())
