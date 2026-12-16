"""Authenticated local storage for compressed market packets."""
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class Vault:
    def __init__(self, root, key):
        if not isinstance(key, bytes) or len(key) != 32:
            raise ValueError('Chave AES-256 ausente ou inválida')
        self.cipher = AESGCM(key)
        self.root = Path(root)
        self.root.mkdir(mode=0o700, exist_ok=True)
        self.check()

    def check(self):
        info = self.root.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o077
                or info.st_uid != os.getuid()):
            raise PermissionError('Diretório privado obrigatório')

    def put(self, window, data):
        self.check()
        nonce = os.urandom(12)
        blob = nonce + self.cipher.encrypt(nonce, data, window.encode())
        digest = hashlib.sha256(blob).hexdigest()
        fd, name = tempfile.mkstemp(dir=self.root)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            os.link(name, self.root / digest)
        finally:
            os.unlink(name)
        directory = os.open(self.root, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        return digest

    def get(self, window, digest):
        self.check()
        if not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError('Pacote alterado')
        with os.fdopen(os.open(self.root / digest, os.O_RDONLY | os.O_NOFOLLOW), 'rb') as f:
            blob = f.read()
        if hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError('Pacote alterado')
        return self.cipher.decrypt(blob[:12], blob[12:], window.encode())
