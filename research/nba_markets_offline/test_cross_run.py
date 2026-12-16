import base64
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import cross_run


class Private(unittest.TestCase):
    def test_missing(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertRaises(ValueError,cross_run.key_for,'private','x')

    def test_independent(self):
        key=base64.b64encode(os.urandom(32)).decode()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{},clear=True):
            root=Path(tmp)/'transfer'
            os.environ['BDH_T60_LAB_AES_V1']=key
            cross_run.main('produce','private','test','1','sha',root)
            self.assertNotIn(key,(root/'manifest.json').read_text())
            self.assertRaises(ValueError,cross_run.main,'recover','private','test','1','sha',root,'1')
            self.assertRaises(ValueError,cross_run.main,'recover','fixture','test','2','sha',root,'1')
            os.environ['BDH_T60_LAB_AES_V1']=key
            original=Path.read_bytes
            with patch.object(Path,'read_bytes',lambda p:b'other' if p.name=='boot_id' else original(p)):
                cross_run.main('recover','private','test','2','sha',root,'1')
