"""Ponte de homologação. Apenas repositórios Git locais e respostas injetadas."""
import csv
import hashlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import sim

REF = 'refs/heads/test-ledger'
CSV = 'ops/oddsbr_usage.csv'


class Store:
    def __init__(self, path):
        self.path = Path(path).resolve()
        if not (self.path/'BDH_SANDBOX').is_file():
            raise ValueError('Exige repositório de teste')

    def git(self, *args, data=None):
        env = {'PATH': os.environ['PATH'], 'GIT_CONFIG_NOSYSTEM': '1',
               'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_ALLOW_PROTOCOL': 'file'}
        return subprocess.run(['git','-c','core.hooksPath=/dev/null','-c','user.name=BDH Test',
                               '-c','user.email=test@example.invalid',*args],
                              cwd=self.path, input=data, capture_output=True, check=True,
                              env=env, text=True, timeout=15).stdout.strip()

    def save(self, head, rows, journal):
        buf = io.StringIO()
        out = csv.DictWriter(buf, sim.FIELDS, lineterminator='\n')
        out.writeheader()
        out.writerows(rows)
        def blob(s):
            return self.git('hash-object','-w','--stdin',data=s)
        a, b = blob(buf.getvalue()), blob(json.dumps(journal, sort_keys=True))
        ops = self.git('mktree', data=f'100644 blob {a}\toddsbr_usage.csv\n100644 blob {b}\trequests.json\n')
        tree = self.git('mktree', data=f'040000 tree {ops}\tops\n')
        commit = self.git('commit-tree',tree,*(['-p',head] if head else []),'-m','offline')
        self.git('update-ref',REF,commit,head or '0'*40)

    def read(self):
        head = self.git('rev-parse',REF)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'ledger'
            p.write_text(self.git('show',head+':'+CSV))
            rows = sim.read(p)
        return head, rows, json.loads(self.git('show',head+':ops/requests.json'))

    def change(self, fn):
        for _ in range(12):
            head, rows, journal = self.read()
            fn(rows, journal)
            try:
                self.save(head, rows, journal)
                return
            except subprocess.CalledProcessError:
                if self.git('rev-parse',REF) == head:
                    raise
        raise RuntimeError('Conflito persistente')


def sandbox(path, rows):
    path.mkdir()
    (path/'BDH_SANDBOX').touch()
    store = Store(path)
    store.git('init','--bare')
    store.save(None, rows, {})
    return store


class Gate:
    def __init__(self, store, run, kind, mode):
        if kind not in ('abertura','coletar','mercados_site') or not str(run).isdigit():
            raise ValueError('Origem desconhecida')
        self.store, self.run, self.kind, self.mode = store, str(run), kind, mode

    def request(self, key, now, fetch):
        t = sim.stamp(now)
        ident = hashlib.sha256(json.dumps([self.kind,self.mode,key]).encode()).hexdigest()
        def reserve(rows, journal):
            if ident in journal:
                raise RuntimeError('Operação já reservada')
            day = month = site = 0
            for r in rows:
                dt = sim.stamp(r['fetched_at_utc'])
                if dt > t:
                    raise ValueError('Hora inconsistente')
                n = int(r['credits'])
                if dt.date() == t.date():
                    day += n
                    if r['kind'].startswith('mercados_'):
                        site += n
                if (t-dt).total_seconds() < 2592000:
                    month += n
            if day >= 600 or month >= 40000 or (self.kind == 'mercados_site' and site >= 400):
                raise RuntimeError('Sem saldo')
            journal[ident] = dict(index=len(rows), state='pending', run=self.run)
            rows.append(dict(zip(sim.FIELDS,[t.isoformat(timespec='microseconds'),self.run,
                                             self.mode,self.kind,1,0,0,0])))
        self.store.change(reserve)
        result = fetch()
        def finish(rows, journal):
            entry = journal[ident]
            row = rows[entry['index']]
            if row['run_id'] != self.run or entry['state'] != 'pending':
                raise RuntimeError('Registro inconsistente')
            status = result[0] if isinstance(result, tuple) else 200
            row['http_fail'] = int(status != 200)
            entry.update(state='response', http=status)
        self.store.change(finish)
        return result


def due(scheduler, fx, records, date, now, mapping, inflight=frozenset()):
    _, sla = scheduler.plan(fx, records, date, now, inflight)
    return sorted({mapping[x['game_id']] for x in sla if x['status']=='DISPATCHED'
                   and x['mode']=='T60' and x['game_id'] in mapping})


def stage(old, updates, folder, allowed):
    if not updates:
        raise ValueError('Sem atualização')
    for game in old + updates:
        if game['id'] not in allowed or game['start'] != allowed[game['id']]:
            raise ValueError('Rodada divergente')
        for r in game['rows']:
            if (len(r)!=12 or not all(isinstance(v,str) for v in r[:9])
                    or type(r[9]) not in (int,float) or not math.isfinite(r[9])
                    or type(r[10]) is not bool):
                raise ValueError('Linha inválida')
            sim.stamp(r[11])
    return sim.package(old, updates, folder)
