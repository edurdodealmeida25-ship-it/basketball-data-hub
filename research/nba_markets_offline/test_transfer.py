import os
from pathlib import Path
import tempfile
import unittest
from cryptography.exceptions import InvalidTag
import runner_demo
import transfer


class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key = os.urandom(32)
        cls.blob, cls.packet = runner_demo.make_sample('run', cls.key, 'A')

    def restore(self, blob=None, key=None, scope='run', consumer='B'):
        with tempfile.TemporaryDirectory() as tmp:
            return transfer.restore(blob or self.blob, key or self.key, scope,
                                    transfer.digest(self.blob), consumer, Path(tmp),
                                    lambda:'2026-12-16T13:05:00Z').read_bytes()

    def test_roundtrip(self):
        self.assertEqual(self.packet, self.restore())

    def test_wrong_scope(self):
        self.assertRaises(InvalidTag, self.restore, scope='other')

    def test_wrong_key(self):
        self.assertRaises(InvalidTag, self.restore, key=os.urandom(32))

    def test_truncated(self):
        self.assertRaises(ValueError, self.restore, self.blob[:-1])

    def test_same_worker(self):
        self.assertRaisesRegex(ValueError, 'Mesmo executor', self.restore, consumer='A')
