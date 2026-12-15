"""Verify cache misses fail before any resolver or MLX load."""
import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import offline,engine

class LocalOnly(unittest.TestCase):
    def test_resolution(self):
        self.assertEqual(os.environ['HF_HUB_OFFLINE'],'1')
        self.assertEqual(os.environ['TRANSFORMERS_OFFLINE'],'1')
        with tempfile.TemporaryDirectory() as d,patch.object(engine,'HOME',Path(d)):
            for small in (True,False):
                with self.assertRaisesRegex(FileNotFoundError,'setup_models.py'):
                    engine.resident(small)
    def test_missing_suite(self):
        with patch.object(offline,'DATA',offline.ROOT/'absent-suite'):
            with self.assertRaisesRegex(SystemExit,'Offline files missing'):
                offline.preflight()
if __name__=='__main__':unittest.main()
