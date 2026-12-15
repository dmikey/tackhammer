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

    def test_medium_escalates_after_failed_edit(self):
        from swe_agent import LocalPolicy, MediumPolicy
        policy = MediumPolicy()
        with patch.object(LocalPolicy, '__call__', return_value='test'):
            policy([{}, {}])
            self.assertFalse(policy.small)
            policy.focused_line = (1, 'return result')
            policy([{}, {}])
            self.assertTrue(policy.small)
            self.assertTrue(policy.use_coding_base)
            policy([{}, {}, {}, {}])
            self.assertFalse(policy.small)
            self.assertTrue(policy.use_coding_base)

    def test_medium_chat_budget(self):
        from chat_router import features
        plain = features('Say hello', False, [])
        self.assertFalse(engine.medium_large(plain, []))
        self.assertTrue(engine.medium_large(plain, ['a' * 1300]))
        self.assertTrue(engine.medium_large(features('Trace this bug', False, []), []))
        self.assertTrue(engine.medium_large(features('Summarize', True, [dict(path='src/a')]), []))

    def test_medium_narrows_a_rejected_large_edit_once(self):
        from swe_agent import LocalPolicy, MediumPolicy
        policy = MediumPolicy()
        with patch.object(LocalPolicy, '__call__', return_value='test'):
            policy([{}, {}])
            self.assertFalse(policy.small)
            policy.retry_line = (3, 'return result')
            policy([{}] * 4)
            self.assertTrue(policy.small)
            policy([{}] * 6)
            self.assertFalse(policy.small)
