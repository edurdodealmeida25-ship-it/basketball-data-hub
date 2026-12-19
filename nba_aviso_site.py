"""Avisa o site quando sai edição nova do motor (INTEL) da NBA (Eduardo, 19/12/2026: gatilho pelo Cloudflare).

Hoje o site importa as edições pelo próprio cron (nba-bdh.yml), que o GitHub pula com frequência. A cada volta do
agendador, este script compara a edição INTEL mais nova do registro (reports/<dia>/BDH_<dia>_<MODO>_INTEL_<hora>Z.json.gz)
com o último nba-bdh.yml do site: se a edição é mais nova que o início desse run e não há run em curso, imprime AVISAR.
Uso: python3 nba_aviso_site.py --records <checkout de bdh/prospective-records>   (consulta o site com gh, GH_TOKEN)
"""
import argparse
import datetime as dt
import json
import re
import subprocess
from pathlib import Path

SITE = 'edurdodealmeida25-ship-it/fdh-web-publisher'
NOME = re.compile(r'BDH_\d{4}-\d{2}-\d{2}_[A-Z0-9]+_INTEL_(\d{8}T\d{6})Z\.json\.gz')
DIAS = 2   # só olha as pastas dos últimos dias (rodada de hoje e a da madrugada)


def ultima_edicao(records, agora):
    """Hora (UTC) da edição INTEL mais nova nas pastas dos últimos DIAS dias, ou None."""
    base = Path(records) / 'reports'
    hoje = (agora - dt.timedelta(hours=10)).date()
    melhor = None
    for i in range(-1, DIAS):
        pasta = base / (hoje - dt.timedelta(days=i)).isoformat()
        if not pasta.is_dir():
            continue
        for f in pasta.iterdir():
            m = NOME.fullmatch(f.name)
            if m:
                t = dt.datetime.strptime(m[1], '%Y%m%dT%H%M%S').replace(tzinfo=dt.timezone.utc)
                melhor = t if melhor is None or t > melhor else melhor
    return melhor


def decidir(edicao, runs):
    """runs: os últimos runs do nba-bdh.yml do site (como a API devolve, mais novo primeiro)."""
    if edicao is None:
        return False
    if any(r.get('status') in ('queued', 'in_progress', 'waiting', 'pending', 'requested') for r in runs):
        return False   # import em curso: ele ou o próximo pegam a edição
    if not runs:
        return True
    ultimo = dt.datetime.fromisoformat(runs[0]['created_at'].replace('Z', '+00:00'))
    return edicao > ultimo


def runs_site():
    out = subprocess.run(['gh', 'api', f'repos/{SITE}/actions/workflows/nba-bdh.yml/runs?per_page=5'],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)['workflow_runs']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--records', required=True)
    a = ap.parse_args()
    agora = dt.datetime.now(dt.timezone.utc)
    ed = ultima_edicao(a.records, agora)
    if ed is not None and decidir(ed, runs_site()):
        print('AVISAR', ed.isoformat())


if __name__ == '__main__':
    main()
