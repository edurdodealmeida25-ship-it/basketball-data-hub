"""Only the exact public T60 fixture may be handed off to staging."""
import base64
import hashlib
import json
import os
from pathlib import Path
import unittest

import runner_demo

EXPECTED = 'b137459b6f8fb7e83abe97024d3c1f570669b90a798c1e5d49b88c3c2ac92225'


def build():
    _, packet = runner_demo.make_sample('staging-v1', os.urandom(32), 'staging')
    if hashlib.sha256(packet).hexdigest() != EXPECTED:
        raise ValueError('Fixture changed. Refusing export.')
    return dict(schema='bdh-t60-lab/1', synthetic=True, sha256=EXPECTED,
                gzip_b64=base64.b64encode(packet).decode('ascii'))


class Handoff(unittest.TestCase):
    def test_export(self):
        self.assertEqual(build(), json.loads(Path(__file__).with_name('handoff.json').read_text()))


if __name__ == '__main__':
    print(json.dumps(build(),sort_keys=True))
