import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import adapter_bundle as ab


class Inventory(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.stage=self.root/'stage'
        for key in ['edit',*ab.CORE]:
            folder=self.root/ab.location(key)
            folder.mkdir(parents=True)
            (folder/'adapter_config.json').write_text(json.dumps(dict(lora_parameters=dict(rank=8))))
            (folder/'adapters.safetensors').write_bytes(key.encode())

    def test_incremental_refresh(self):
        ab.bundle(self.stage,self.root)
        for key in ['edit',*ab.CORE]:
            (self.stage/ab.location(key)/'adapters.safetensors').write_bytes(b'stale')
        ab.bundle(self.stage,self.root)
        for key in ['edit',*ab.CORE]:
            self.assertEqual((self.stage/ab.location(key)/'adapters.safetensors').read_bytes(),key.encode())

    def test_incomplete_set(self):
        (self.root/ab.location('repair')/'adapters.safetensors').write_bytes(b'')
        with self.assertRaises(ValueError):
            ab.bundle(self.stage,self.root)
        self.assertFalse(self.stage.exists())

    def test_wrong_base_and_missing_inventory(self):
        with self.assertRaises(ValueError):
            ab.candidate(self.root,'dialogue4','model-fast')
        ab.bundle(self.stage,self.root)
        with self.assertRaises(ValueError):
            ab.candidate(self.stage,'dialogue','model-q35/0.8B')
