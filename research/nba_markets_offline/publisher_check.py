"""Exercise an explicitly supplied publisher module in a disposable directory."""
import json
from pathlib import Path
import tempfile
import bridge
import snapshots


def verify(publisher, pages):
    games = snapshots.convert(pages)
    if games != publisher.validate(publisher.pack(pages)):
        raise ValueError('Conversão divergente')
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        public = root/'preview'
        public.mkdir()
        source = root/'esportes'
        path = bridge.stage([],games,source,{g['id']:g['start'] for g in games})
        if publisher.load(path) != games:
            raise ValueError('Leitura divergente')
        result = publisher.install(public,source,{},root/'archive','lab')
        if not result or result.get('ref') != 'lab':
            raise ValueError('Instalação recusada')
        index = json.loads((public/'markets.json').read_bytes())
        if [g['id'] for g in index] != [g['id'] for g in games]:
            raise ValueError('Índice divergente')
        for meta,game in zip(index,games):
            rows = []
            for name in meta['files']:
                if Path(name).name != name:
                    raise ValueError('Arquivo fora da prévia')
                rows.extend(json.loads((public/name).read_bytes()))
            if rows != game['rows'] or len(rows) != meta['count']:
                raise ValueError('Linhas divergentes')
        return len(index), sum(g['count'] for g in index)
