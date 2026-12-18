"""BDH — boletim de lesões de hora em hora para o painel do site FDH (Eduardo, 17/12/2026).

Entre as edições completas (PRELIMINAR, T-60, T-30, T-15), o painel de props do site recebe só o que muda ao longo do dia.
Este passo leve grava o status oficial de cada jogador (fora, dúvida, questionável, provável) a partir do boletim oficial
de lesões da NBA, já convertido por scripts/injury_to_status.py (IDs casados por nome exato, nada inferido).

Não roda motor, projeção, seleção, sombra, relatório HTML nem Drive. Grava um único arquivo pequeno, só por acréscimo:
  bdh/prospective-records:reports/<d>/BDH_<d>_HORA_STATUS_<stamp>Z.json
Se o boletim for o mesmo do último arquivo HORA do dia, não grava nada.

Comandos:
  montar  --status status.csv --resumo status.log --target AAAA-MM-DD --out hora.json
  gravar  --arquivo hora.json   (API do GitHub; precisa de GH_TOKEN)
"""
import argparse
import base64
import csv
import datetime as dt
import json
import re
import subprocess
import time

REPO = 'repos/{owner}/basketball-data-hub'
BRANCH = 'bdh/prospective-records'
STATUS = {'out', 'doubtful', 'questionable', 'probable', 'available'}


def montar(status_csv, resumo_txt, target, agora=None, run=None):
    agora = agora or dt.datetime.now(dt.timezone.utc)
    jog = []
    with open(status_csv, encoding='utf-8') as f:
        for r in csv.DictReader(f):
            s = (r.get('status') or '').strip().lower()
            if s not in STATUS or not str(r.get('player_id') or '').isdigit():
                continue
            jog.append(dict(pid=int(r['player_id']), tid=int(r['team_id']), status=s, player=r.get('player') or '',
                            matchup=r.get('matchup') or '', observado_utc=r.get('observed_at') or ''))
    jog.sort(key=lambda x: (x['matchup'], x['pid']))
    resumo = {}
    try:
        txt = open(resumo_txt, encoding='utf-8').read()
        resumo = json.loads(txt[txt.index('{'):txt.rindex('}') + 1])
    except (OSError, ValueError):
        pass
    boletim = max((x['observado_utc'] for x in jog if x['observado_utc']), default=None)
    return dict(formato='bdh-hora/1', target=target, coletado_utc=agora.isoformat(), boletim_utc=boletim,
                fonte='boletim oficial de lesões da NBA', run=run, jogadores=jog,
                times_sem_boletim=resumo.get('teams_not_submitted') or [],
                jogos_com_boletim=resumo.get('games_with_pregame_report'))


def mesmo_boletim(a, b):
    chave = lambda h: (h.get('boletim_utc'), [(x['pid'], x['status']) for x in h.get('jogadores') or []],
                       sorted(h.get('times_sem_boletim') or []))
    return chave(a) == chave(b)


def nome_arquivo(h):
    t = dt.datetime.fromisoformat(h['coletado_utc']).astimezone(dt.timezone.utc)
    return f"BDH_{h['target']}_HORA_STATUS_{t.strftime('%Y%m%dT%H%M%S')}Z.json"


def _gh(*args, entrada=None):
    return subprocess.run(['gh', 'api', *args], input=entrada, capture_output=True, check=False)


def gravar(arquivo, owner):
    h = json.load(open(arquivo, encoding='utf-8'))
    assert h['formato'] == 'bdh-hora/1' and re.fullmatch(r'\d{4}-\d{2}-\d{2}', h['target'])
    if not h['jogadores'] and not h['times_sem_boletim']:
        print('HORA: boletim vazio, nada gravado')
        return None
    repo = REPO.format(owner=owner)
    pasta = f"reports/{h['target']}"
    r = _gh(f'{repo}/contents/{pasta}?ref={BRANCH}')
    if r.returncode == 0:
        nomes = sorted(x['name'] for x in json.loads(r.stdout) if re.fullmatch(rf"BDH_{h['target']}_HORA_STATUS_\d{{8}}T\d{{6}}Z\.json", x['name']))
        if nomes:
            u = _gh(f'{repo}/contents/{pasta}/{nomes[-1]}?ref={BRANCH}', '-H', 'Accept: application/vnd.github.raw')
            if u.returncode == 0 and mesmo_boletim(h, json.loads(u.stdout)):
                print('HORA: mesmo boletim do último arquivo', nomes[-1], '- nada gravado')
                return None
    nome = nome_arquivo(h)
    corpo = dict(branch=BRANCH, message=f"Boletim de hora em hora {h['target']} [skip ci]",
                 content=base64.b64encode(json.dumps(h, ensure_ascii=False, indent=1).encode()).decode())
    for tentativa in range(5):
        r = _gh('-X', 'PUT', f'{repo}/contents/{pasta}/{nome}', '--input', '-', '--silent', entrada=json.dumps(corpo).encode())
        if r.returncode == 0:
            print('HORA: gravado', f'{pasta}/{nome}', len(h['jogadores']), 'jogadores')
            return nome
        if b'409' not in r.stderr:
            raise SystemExit(r.stderr.decode()[-500:])
        time.sleep(2 ** tentativa)
    raise SystemExit('HORA: conflito persistente ao gravar')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    m = sub.add_parser('montar')
    m.add_argument('--status', required=True)
    m.add_argument('--resumo', required=True)
    m.add_argument('--target', required=True)
    m.add_argument('--out', required=True)
    m.add_argument('--run')
    g = sub.add_parser('gravar')
    g.add_argument('--arquivo', required=True)
    g.add_argument('--owner', default='edurdodealmeida25-ship-it')
    z = ap.parse_args()
    if z.cmd == 'montar':
        h = montar(z.status, z.resumo, z.target, run=z.run)
        json.dump(h, open(z.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('HORA:', h['target'], 'boletim', h['boletim_utc'], len(h['jogadores']), 'jogadores')
    else:
        gravar(z.arquivo, z.owner)


if __name__ == '__main__':
    main()
