import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import engine


class CodingModelTest(unittest.TestCase):
    def test_portable_manifest(self):
        import model_bundle
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            source = base / 'source'
            spec = {}
            for size in ('0.8B','2B','4B'):
                folder = source / size
                folder.mkdir(parents=True)
                hashes = {}
                for name in ('config.json','tokenizer.json','model.safetensors'):
                    data = (size+name).encode()
                    (folder/name).write_bytes(data)
                    hashes[name] = hashlib.sha256(data).hexdigest()
                spec[size] = dict(path='model-q35/'+size,sha256=hashes)
            manifest = base/'spec.json'
            manifest.write_text(json.dumps(spec))
            with patch.object(model_bundle,'MANIFEST', manifest), patch.dict('os.environ',TACKHAMMER_Q35_DIR=str(source)):
                model_bundle.bundle(base/'runtime')
            (base/'runtime').rename(base/'relocated')
            with patch.object(engine, 'HOME', base/'relocated'):
                for size in spec:
                    self.assertEqual(engine.coding_path(size!='4B',middle=size=='2B'),engine.HOME/'model-q35'/size)
                spec['4B']['path'] = '../source/4B'
                (engine.HOME/'coding-model.json').write_text(json.dumps(spec))
                self.assertIsNone(engine.coding_path(False))
                (engine.HOME/'model-q35/0.8B/model.safetensors').write_text('invalid')
                self.assertIsNone(engine.coding_path(True))

    def test_shell_rebuild_keeps_optional_model_registered_and_checked(self):
        import model_bundle
        import os
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ):
            runtime = Path(temp)
            manifest = runtime / 'coding-model.json'
            os.environ.pop('TACKHAMMER_BUNDLE_2B', None)
            with patch.object(model_bundle, 'assets', return_value=[]) as assets:
                model_bundle.bundle(runtime)
                assets.assert_called_with(middle=True)
                os.environ['TACKHAMMER_BUNDLE_2B'] = '1'
                model_bundle.bundle(runtime)
                self.assertIn('2B', json.loads(manifest.read_text()))
                del os.environ['TACKHAMMER_BUNDLE_2B']
                model_bundle.bundle(runtime)
                assets.assert_called_with(middle=True)
                self.assertIn('2B', json.loads(manifest.read_text()))
                os.environ['TACKHAMMER_BUNDLE_2B'] = '0'
                model_bundle.bundle(runtime)
                self.assertNotIn('2B', json.loads(manifest.read_text()))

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

    def test_expected_behavior_enables_specialist_without_using_code(self):
        from swe_agent import repair_goal, specialist_scope
        goal = repair_goal('Generator issue\nEach result should be an independent snapshot.')
        self.assertEqual(specialist_scope('yield record', goal), 'copy')
        example = repair_goal('Generator issue\n```python\n# should copy\n```')
        self.assertIsNone(specialist_scope('yield record', example))

    def test_localized_small_then_escalation(self):
        from swe_agent import LocalPolicy, MediumPolicy
        policy = MediumPolicy()
        policy.localized = True
        with patch.object(LocalPolicy, '__call__', return_value='test'):
            policy([{}, {}])
            self.assertTrue(policy.small)
            policy.retry_line = (2, 'return item')
            policy([{}] * 4)
            self.assertFalse(policy.small)

    def test_tokenizer_reuse_preserves_template_and_rejects_vocab_changes(self):
        from unittest.mock import Mock
        import sys
        with tempfile.TemporaryDirectory() as temp, patch.object(engine, 'HOME', Path(temp)):
            root = Path(temp)
            paths = [root/'small',root/'large']
            files = {f:f for f in ('vocab.json','tokenizer.json','tokenizer_config.json','chat_template.jinja')}
            spec = {size:dict(sha256=files.copy()) for size in ('0.8B','4B')}
            manifest = root/'coding-model.json'
            manifest.write_text(json.dumps(spec))
            for directory in paths:
                directory.mkdir()
                (directory/'chat_template.jinja').write_text(directory.name)
            loader = Mock()
            loader.load_model.return_value = object(), {'model_type':'qwen3_5'}
            loader.load_tokenizer.side_effect = [Mock(), Mock()]
            with patch.dict(sys.modules, {'mlx_lm.utils':loader}):
                _, first = engine.load_hybrid(paths[0], True, None)
                _, second = engine.load_hybrid(paths[1], False, first)
                self.assertIs(first.base, second.base)
                second.apply_chat_template([])
                second.base.apply_chat_template.assert_called_with([], chat_template='large')
                self.assertEqual(first.chat_template, 'small')
                spec['4B']['sha256']['tokenizer.json']='different'
                manifest.write_text(json.dumps(spec))
                _, changed = engine.load_hybrid(paths[1], False, first)
                self.assertIsNot(changed.base, first.base)
