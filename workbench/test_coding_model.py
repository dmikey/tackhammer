import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import engine


class CodingModelTest(unittest.TestCase):
    def test_optional_model_integrity_and_invalidation(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(engine, 'HOME', Path(temp)):
            root = Path(temp) / 'weights'
            root.mkdir()
            manifest = Path(temp) / 'coding-model.json'
            self.assertIsNone(engine.coding_path(False))
            files = {}
            for name in ['config.json', 'tokenizer.json', 'model.safetensors']:
                (root / name).write_bytes(b'valid')
                files[name] = hashlib.sha256(b'valid').hexdigest()
            manifest.write_text(json.dumps({'4B': dict(path=str(root), sha256=files)}))
            self.assertIsNone(engine.coding_path(True))
            self.assertEqual(engine.coding_path(False), root)
            (root / 'model.safetensors').write_bytes(b'wrong')
            self.assertIsNone(engine.coding_path(False))
            (root / 'model.safetensors').write_bytes(b'valid')
            (root / 'extra.safetensors').touch()
            self.assertIsNone(engine.coding_path(False))
            (root / 'extra.safetensors').unlink()
            (root / 'config.json').unlink()
            (root / 'config.json').symlink_to(root / 'tokenizer.json')
            self.assertIsNone(engine.coding_path(False))
            root.rename(Path(temp) / 'unmounted')
            self.assertIsNone(engine.coding_path(False))
            manifest.write_text('broken')
            self.assertIsNone(engine.coding_path(False))
