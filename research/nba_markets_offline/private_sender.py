"""BDH staging sender. Accept only the synthetic packet that passed CI."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes

from test_handoff import EXPECTED, build

RECIPIENT = 'edurdodealmeida25-ship-it/fdh-web-publisher:lab/bdh-t60-offline'
PUBLIC = Path(__file__).with_name('lab_receiver.pub')


def seal(packet, revision, run, public):
    if not re.fullmatch('[a-f0-9]{40}',revision) or type(run) is not int or run < 1:
        raise ValueError('Origem inválida')
    if hashlib.sha256(packet).hexdigest()!=EXPECTED:
        raise ValueError('Somente amostra aprovada')
    peer = X25519PublicKey.from_public_bytes(public)
    sender = X25519PrivateKey.generate()
    header = dict(schema='bdh-private-test/1', target=RECIPIENT, source=revision, run=run,
                  sender=sender.public_key().public_bytes_raw().hex(),
                  kid=hashlib.sha256(public).hexdigest())
    aad = json.dumps(header,sort_keys=True,separators=(',',':')).encode()
    key = HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=aad).derive(sender.exchange(peer))
    nonce = os.urandom(12)
    sealed = nonce + AESGCM(key).encrypt(nonce,packet,aad)
    return dict(header=header,ciphertext=base64.b64encode(sealed).decode())


def send(revision, run):
    packet = base64.b64decode(build()['gzip_b64'],validate=True)
    return seal(packet,revision,run,bytes.fromhex(PUBLIC.read_text().strip()))


if __name__ == '__main__':
    print(json.dumps(send(sys.argv[1],int(sys.argv[2])),sort_keys=True))
