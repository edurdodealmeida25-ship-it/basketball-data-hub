"""Simulação local, sem transporte HTTP."""
import csv
import gzip
import json
import os
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIELDS = 'fetched_at_utc run_id mode kind credits games_requested events_found http_fail'.split()


def stamp(s):
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError('Fuso ausente')
    return t.astimezone(timezone.utc)


def read(path):
    with open(path, newline='') as f:
        data = csv.DictReader(f)
        rows = list(data)
        if data.fieldnames != FIELDS or not rows:
            raise ValueError('Registro inválido')
        for r in rows:
            stamp(r[FIELDS[0]])
            if None in r or not all(r.values()) or not all(r[k].isascii() and r[k].isdigit()
                                                            for k in FIELDS[4:]):
                raise ValueError(r['run_id'])
        return rows


def reconcile(path):
    rows = read(path)
    for r in read(ROOT/'ajustes.csv'):
        matches = [x for x in rows if x['run_id'] == r['run_id']]
        if matches and matches != [r]:
            raise ValueError('Conflito ' + r['run_id'])
        if not matches:
            rows.append(r)
    return sorted(rows, key=lambda x: stamp(x[FIELDS[0]]))


def write(rows, path):
    with open(path, 'x', newline='') as f:
        w = csv.DictWriter(f, FIELDS, lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


class Budget:
    """Todos os processos locais devem usar a mesma base SQLite e o mesmo CSV."""
    def __init__(self, db, ledger):
        self.db, self.ledger = db, ledger
        with sqlite3.connect(db) as con:
            con.execute('CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, ts REAL, state TEXT)')

    def request(self, key, now, fetch):
        t = stamp(now)
        sec = t.timestamp()
        midnight = t.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        with sqlite3.connect(self.db) as con:
            con.execute('BEGIN IMMEDIATE')
            costs = [(stamp(r[FIELDS[0]]).timestamp(), int(r['credits'])) for r in read(self.ledger)]
            costs.extend((v, 1) for v, in con.execute('SELECT ts FROM calls'))
            if any(v > sec for v, _ in costs):
                raise ValueError('Relógio ou histórico inconsistente')
            if (sum(n for v, n in costs if v >= midnight) >= 600 or
                    sum(n for v, n in costs if v > sec - 30*86400) >= 40000):
                raise RuntimeError('Limite')
            con.execute("INSERT INTO calls VALUES (?,?,'pendente')", (key, sec))
        result = fetch()
        with sqlite3.connect(self.db) as con:
            con.execute("UPDATE calls SET state='respondida' WHERE id=?", (key,))
        return result


def plan(events, now):
    return sorted((e for e in events if 0 < e['start'] - now <= 7200),
                  key=lambda e: (e.get('complete') is True, e['start']))


def collect(budget, run, clock, fixture, limit):
    if not 1 <= limit <= 550:
        raise ValueError('Limite inválido')
    def call(key, cursor=None):
        nonlocal limit
        if not limit:
            raise RuntimeError('Limite local')
        limit -= 1
        return budget.request(run+'/'+key, clock(), lambda: fixture(key, cursor))
    events = call('events')['items']
    if len(events) > 20 or len({e['id'] for e in events}) != len(events):
        raise ValueError('Agenda inválida')
    result = []
    for e in plan(events, stamp(clock()).timestamp()):
        rows, seen, cursor = [], set(), None
        first = clock()
        last_at = first
        for i in range(85):
            page = call(e['id']+'/'+str(i), cursor)
            if 'captured_at' in page:
                if i == 0:
                    first = page['captured_at']
                elif stamp(page['captured_at']) < stamp(last_at):
                    raise ValueError('Horário regressivo')
                last_at = page['captured_at']
            rows.extend(page['items'])
            if len(rows)>300000:
                raise ValueError('Limite de linhas')
            if page['complete'] is True:
                break
            cursor = page['next_cursor']
            if not cursor or cursor in seen:
                raise ValueError('Cursor')
            seen.add(cursor)
        else:
            raise ValueError('Paginação incompleta')
        result.append(dict(id=e['id'], name=e['name'], start=e['start'], first=first,
                           at=page.get("captured_at") or clock(), complete=True, rows=rows))
    return result


def package(old, updates, folder):
    merged = {}
    for batch in (old, updates):
        seen = set()
        for e in batch:
            k = e['id']
            if (not k or k in seen or not e['name'] or not isinstance(e['start'], int)
                    or e['complete'] is not True or not e['rows']
                    or stamp(e['first']) > stamp(e['at'])
                    or any(not isinstance(r, list) or len(r) != 12 for r in e['rows'])):
                raise ValueError('Pacote inválido')
            seen.add(k)
            if k in merged and stamp(e['at']) < stamp(merged[k]['at']):
                raise ValueError('Atualização antiga')
            merged[k] = e
    if not merged:
        raise ValueError('Pacote vazio')
    data = list(merged.values())
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/'nba-markets.json.gz'
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as f:
        f.write(gzip.compress(json.dumps(data, allow_nan=False).encode(), mtime=0))
    try:
        with gzip.open(f.name) as src:
            if json.load(src) != data:
                raise ValueError('Releitura')
        os.replace(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)
    return path


if __name__ == '__main__':
    rows = reconcile(ROOT/'base.csv')
    print(len(rows), sum(int(r['credits']) for r in rows))
