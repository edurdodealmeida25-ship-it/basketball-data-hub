"""Only synthetic fixtures. The deterministic test key is public by design."""
import csv
import io
import os
from pathlib import Path
import sys
import tempfile
import shared
import transfer


def make_sample(scope, key, boot):
    from test_t60 import Flow
    case = Flow('test_inflight_and_overlap')
    try:
        case.setUp()
        import snapshots
        def raw(path, cursor):
            case.calls.append(path)
            if path == 'events':
                return dict(items=[dict(event_id=e['id'], start_time=e['start'],
                                        away_team='A',home_team='B',sport='basketball',
                                        league='NBA') for e in case.games])
            eid, n = path.split('/')
            item = dict(event_id=eid, bookmaker='demo', bet_type='player prop',
                        metric='player assists',period='full time',player_name='demo',
                        line='over '+n+'.5',odds=1.9)
            return dict(event_id=eid, items=[item], complete=cursor=='next', next_cursor='next')
        case.fixture = snapshots.adapt(raw, lambda: case.now.isoformat())
        packet = case.execute().read_bytes()
        rows = list(csv.DictReader(io.StringIO(case.client.git(
            case.repo, 'show', shared.REF+':lab/usage.csv'))))
        starts = {g['id']:g['start'] for g in case.games}
        if len(case.calls) != 6:
            raise ValueError('Contagem inesperada')
        return transfer.seal(key, scope, rows, case.journal(), case.vault,
                             '2026-12-16', starts, ['1','2'], boot), packet
    finally:
        case.doCleanups()


if __name__ == '__main__':
    mode, scope, target, *expected = sys.argv[1:]
    boot = transfer.digest(Path('/proc/sys/kernel/random/boot_id').read_bytes())
    print(mode, 'boot fingerprint', boot[:16])
    # No production or repository secrets in this demonstration.
    key = bytes.fromhex(transfer.digest(('PUBLIC-SYNTHETIC-ONLY/'+scope).encode()))
    if mode == 'produce':
        blob, packet = make_sample(scope, key, boot)
        Path(target).write_bytes(blob)
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
            print('artifact_sha='+transfer.digest(blob), file=f)
            print('result_sha='+transfer.digest(packet), file=f)
        print('2 batches, 6 synthetic calls, encrypted snapshot', len(blob), 'bytes')
    elif mode == 'consume':
        with tempfile.TemporaryDirectory() as tmp:
            path = transfer.restore(Path(target).read_bytes(), key, scope, expected[0],
                                    boot, Path(tmp), lambda:'2026-12-16T13:05:00Z')
            if transfer.digest(path.read_bytes()) != expected[1]:
                raise ValueError('Entrega divergente')
            print('Independent runner: identical SHA-256, 0 provider calls, 0 ledger writes')
    else:
        raise ValueError(mode)
