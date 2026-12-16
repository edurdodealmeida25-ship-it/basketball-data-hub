"""Synthetic cross-run validation. No network client or provider credentials."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import transfer


def key_for(profile, scope):
    if profile == 'fixture':
        return hashlib.sha256(('public-fixture-v2/'+scope).encode()).digest()
    if profile != 'private':
        raise ValueError('Unknown profile')
    raw = os.environ.pop('BDH_T60_LAB_AES_V1', '')
    try:
        key = base64.b64decode(raw, validate=True)
    except ValueError:
        raise ValueError('Invalid secret encoding') from None
    if len(key) != 32 or len(set(key)) < 8:
        raise ValueError('Missing or invalid 256-bit secret')
    return key


def main(action, profile, repo, current, sha, directory, source=None):
    root = Path(directory)
    boot = transfer.digest(Path('/proc/sys/kernel/random/boot_id').read_bytes())
    print('runner', boot[:16], 'run', current, 'profile', profile, flush=True)
    if action == 'produce':
        from runner_demo import make_sample
        scope = f'{repo}/{current}/{sha}/{profile}'
        key = key_for(profile, scope)
        sealed, result = make_sample(scope, key, boot)
        root.mkdir(mode=0o700)
        (root/'t60.bin').write_bytes(sealed)
        meta = dict(source=current, sha=sha, profile=profile, blob=transfer.digest(sealed),
                    result=transfer.digest(result))
        (root/'manifest.json').write_text(json.dumps(meta))
        print('generated', json.dumps(meta))
        return
    if action != 'recover' or not source or current == source:
        raise ValueError('Independent source run required')
    meta = json.loads((root/'manifest.json').read_text())
    if meta['source'] != source or meta['profile'] != profile or meta['sha'] != sha:
        raise ValueError('Origin mismatch')
    scope = f'{repo}/{source}/{sha}/{profile}'
    key = key_for(profile, scope)
    with tempfile.TemporaryDirectory() as tmp:
        result = transfer.restore((root/'t60.bin').read_bytes(),key,scope,meta['blob'],
                                  boot,Path(tmp),lambda:'2026-12-16T13:05:00Z')
        actual = transfer.digest(result.read_bytes())
        if actual != meta['result']:
            raise ValueError('Output mismatch')
        print('verified source', source, 'sha256',actual,'provider calls 0 ledger writes 0')


if __name__ == '__main__':
    main(*sys.argv[1:])
