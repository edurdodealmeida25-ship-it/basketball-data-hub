"""Referência histórica c2b9582303bead004e26965a2bd76aa71a574c6d."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from revisar import run

def fingerprints(base, output):
    with (base/'ops/sombra_m_avaliacao.csv').open(encoding='utf-8-sig', newline='') as src, (output/'simulacoes.csv').open(encoding='utf-8-sig', newline='') as dest:
        rows=zip(csv.DictReader(src),csv.DictReader(dest),strict=True)
        return Counter(hashlib.sha256(json.dumps([r,s['motivo']], sort_keys=True).encode()).hexdigest()
                       for r,s in rows if s['situacao_auditoria']=='quarentena')

def novas(current, baseline):
    return sum((current-baseline).values())

if __name__=='__main__':
    base,out=Path('registros'),Path('resultado')
    run(base,out)
    ref=Counter(json.loads(Path(__file__).with_name('referencia.json').read_text()))
    new=novas(fingerprints(base,out),ref)
    d=json.loads((out/'resumo.json').read_text())
    m,a=d['depois'],d['A1']
    report=f"""## NBA · {d['inicio']} a {d['fim']}
- Simulações {d['linhas']} · isoladas {d['isoladas']} · novas {new}
- M3 conferido {m['acertos']}/{m['n']} ({m['taxa']:.2%})
- Leituras {d['leituras']} · isoladas {d['leituras_em_quarentena']}
- A1 {a['acertos']}/{a['n']} · saldo {a['saldo']:.3f} u · ROI {a['roi']:.2%}
"""
    print(report)
    (out/'relatorio.md').write_text(report)
    if new or d['leituras_em_quarentena'] or m['n']<4267 or a['n']<21 or d['leituras']<159:
        raise SystemExit('Divergência nova ou perda de cobertura histórica. Conferir registros.')
