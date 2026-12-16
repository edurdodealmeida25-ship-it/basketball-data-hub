import base64
import subprocess
import unittest
from unittest.mock import patch
import provision


class Setup(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("builtins.print"))

    @patch('provision.gh', return_value=[provision.NAME])
    def test_existing(self, gh):
        provision.provision()
        self.assertEqual(gh.call_count, 1)

    @patch('provision.gh', side_effect=subprocess.CalledProcessError(1,'gh'))
    def test_no_access(self, gh):
        self.assertRaises(subprocess.CalledProcessError,provision.provision)
        self.assertEqual(gh.call_count,1)

    @patch('provision.gh', side_effect=[[],['id'],[],[provision.NAME]])
    def test_create(self, gh):
        provision.provision()
        call = gh.call_args_list[2]
        self.assertEqual(call.args,('secret','set',provision.NAME,'--repo',provision.REPO))
        self.assertEqual(len(base64.b64decode(call.kwargs['data'],validate=True)),32)
