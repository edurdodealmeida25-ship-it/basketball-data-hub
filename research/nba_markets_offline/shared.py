"""Shared sandbox using isolated Git clients. No provider credentials."""
import csv
import json
import os
from pathlib import Path
import subprocess
import tempfile
import sim

REF = 'refs/heads/bdh/lab-reserva-206'
LAB = 'https://github.com/edurdodealmeida25-ship-it/basketball-data-hub.git'
MARKER = 'Dados sintéticos. Teste de concorrência sem consultas externas. Não importar no BDH.\n'


class Shared:
    def __init__(self, remote):
        if str(remote) == LAB:
            self.url = LAB
            self.protocol = 'https'
        else:
            path = Path(remote).resolve(strict=True)
            if not (path / 'BDH_SANDBOX').is_file():
                raise ValueError('Repositório fora do laboratório')
            self.url = str(path)
            self.protocol = 'file'

    def git(self, folder, *args):
        env = dict(os.environ, GIT_ALLOW_PROTOCOL=self.protocol, GIT_TERMINAL_PROMPT='0')
        for name in ('GIT_DIR','GIT_WORK_TREE','GIT_INDEX_FILE','GIT_COMMON_DIR'):
            env.pop(name,None)
        return subprocess.run(['git','-c','user.name=BDH Lab','-c','user.email=lab@example.invalid',
                               '-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false',*args],
                              cwd=folder, env=env, capture_output=True, check=True,
                              text=True, timeout=45).stdout.strip()

    def change(self, fn):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.git(root,'init','-q')
            for _ in range(8):
                self.git(root,'fetch','--no-tags','--depth=1',self.url,REF)
                head = self.git(root,'rev-parse','FETCH_HEAD')
                self.git(root,'checkout','--detach','-f',head)
                lab = root/'lab'
                usage, requests = lab/'usage.csv', lab/'requests.json'
                marker = lab/'README.md'
                if (any(p.is_symlink() for p in (lab,usage,requests,marker))
                        or marker.read_text() != MARKER):
                    raise ValueError('Laboratório inválido')
                rows = sim.read(usage)
                journal = json.loads(requests.read_text())
                validate(rows,journal)
                fn(rows,journal)
                validate(rows,journal)
                with usage.open('w') as f:
                    w = csv.DictWriter(f,sim.FIELDS,lineterminator='\n')
                    w.writeheader()
                    w.writerows(rows)
                requests.write_text(json.dumps(journal,sort_keys=True)+'\n')
                self.git(root,'add','--','lab/usage.csv','lab/requests.json')
                self.git(root,'commit','-qm','Reserva sintética de teste [skip ci]')
                candidate = self.git(root,'rev-parse','HEAD')
                try:
                    self.git(root,'push',self.url,'HEAD:'+REF)
                    return
                except subprocess.CalledProcessError:
                    actual = self.git(root,'ls-remote','--exit-code',self.url,REF).split()[0]
                    if actual == candidate:
                        return
                    if actual == head:
                        raise
            raise RuntimeError('Concorrência persistente')


def validate(rows,journal):
    if not isinstance(journal,dict):
        raise ValueError('Diário inválido')
    indices = set()
    for item in journal.values():
        i = item['index']
        if (type(i) is not int or not 0 < i < len(rows) or i in indices
                or str(rows[i]['run_id']) != str(item['run'])
                or item['state'] not in ('pending','response')):
            raise ValueError('Reserva inconsistente')
        reserved = item.get('reserved', 1)
        used = item.get('used', 1)
        expected = reserved if item['state'] == 'pending' else used
        if (type(reserved) is not int or type(used) is not int
                or not 1 <= used <= reserved <= 400
                or ('used' in item and item['state'] == 'pending')
                or ('reserved' in item and item['state'] == 'response' and 'used' not in item)
                or int(rows[i]['credits']) != expected):
            raise ValueError('Valor de reserva inconsistente')
        indices.add(i)
    if indices != set(range(1,len(rows))):
        raise ValueError('Diário incompleto')
