import base64
import json
import unittest
from private_sender import PUBLIC, build, seal


class Sealed(unittest.TestCase):
    def test_unique(self):
        sample = build()
        args = (base64.b64decode(sample['gzip_b64']), 'a'*40,1,bytes.fromhex(PUBLIC.read_text()))
        x,y=seal(*args),seal(*args)
        self.assertNotEqual(x['ciphertext'],y['ciphertext'])
        self.assertNotEqual(x['header']['sender'],y['header']['sender'])
        self.assertNotIn(sample['gzip_b64'],json.dumps(x))

    def test_reject_real(self):
        self.assertRaises(ValueError,seal,b'unknown','a'*40,1,bytes.fromhex(PUBLIC.read_text()))
