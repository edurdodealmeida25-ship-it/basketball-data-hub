"""Portable sealed T60 snapshot. Caller supplies a separate 32-byte key."""
import base64
import hashlib
import json
import os
import tempfile
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import shared
import t60
from vault import Vault


def digest(data):
    return hashlib.sha256(data).hexdigest()


def seal(key, scope, rows, journal, vault, date, allowed, ids, producer):
    shared.validate(rows, journal)
    if not ids or len(set(ids)) != len(ids) or not set(ids) <= allowed.keys():
        raise ValueError('Seleção inválida')
    objects = {}
    for window, item in journal.items():
        if item['state'] != 'response':
            raise ValueError('Reserva pendente')
        packed = vault.get(window, item['sha256'])
        objects[window] = base64.b64encode(packed).decode()
    body = json.dumps(dict(rows=rows, journal=journal, objects=objects,
                           date=date, allowed=allowed, ids=ids, producer=producer),
                      allow_nan=False, sort_keys=True).encode()
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, body, ('T60/v1/'+scope).encode())


class Snapshot:
    protocol = 'file'

    def __init__(self, rows, journal):
        shared.validate(rows, journal)
        self.rows, self.journal = rows, journal

    def change(self, fn):
        # Replay exits via batch.Replay. No ledger write is allowed.
        fn(self.rows, self.journal)
        raise PermissionError('Histórico somente para leitura')


def restore(blob, key, scope, expected, consumer, folder, clock):
    if digest(blob) != expected:
        raise ValueError('SHA-256 divergente')
    data = json.loads(AESGCM(key).decrypt(blob[:12], blob[12:], ('T60/v1/'+scope).encode()))
    if data['producer'] == consumer:
        raise ValueError('Mesmo executor')
    db = Snapshot(data['rows'], data['journal'])
    if set(data['objects']) != set(db.journal):
        raise ValueError('Pacote incompleto')
    with tempfile.TemporaryDirectory() as tmp:
        vault = Vault(Path(tmp), os.urandom(32))
        for window, item in db.journal.items():
            payload = base64.b64decode(data['objects'][window], validate=True)
            item['sha256'] = vault.put(window, payload)
        return t60.retry(db, data['date'], data['ids'], data['allowed'], folder, clock, vault=vault)
