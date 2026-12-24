import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
from page_specialist import activate, select
from composition_router import fit, classify


class PageSpecialistTests(TestCase):
    def setUp(self):
        self.bank=Mock(active=None)
        self.bank.compose.return_value=1000
        self.runtime=SimpleNamespace(active_adapter=None,active_bank=self.bank,prompt_prefix=Mock())

    def test_switch_back_on_decoder_error(self):
        with self.assertRaisesRegex(RuntimeError,'interrupted'):
            with activate(self.runtime, [('a',.7)], Mock()) as enabled:
                self.assertTrue(enabled)
                raise RuntimeError('interrupted')
        self.bank.select.assert_called_once_with(None)
        self.assertEqual(self.runtime.prompt_prefix.prefix.clear.call_count,2)

    def test_existing_specialist_untouched(self):
        self.bank.active='earlier'
        with activate(self.runtime, [('b',1)], Mock()) as enabled:
            self.assertFalse(enabled)
        self.bank.compose.assert_not_called()
        self.bank.select.assert_not_called()

    def test_mismatch_falls_back(self):
        self.bank.compose.side_effect=ValueError('incompatible')
        with activate(self.runtime,[('broken',1)],Mock()) as enabled:
            self.assertFalse(enabled)
        self.bank.select.assert_called_with(None)

    def test_content_and_identity(self):
        rows=[dict(text=word,label=key) for key,word in [('display','studio portfolio'),('application','calculate miles')] for _ in range(5)]
        weights=fit(rows)
        self.assertFalse(classify('other',weights))
        with TemporaryDirectory() as tmp:
            root=self.runtime.HOME=Path(tmp)
            (root/'coding-model.json').write_text(json.dumps({'4B':{'sha256':{'model.safetensors':'a'}}}))
            (root/'adapters.safetensors').write_bytes(b'test')
            (root/'adapter_config.json').write_text(json.dumps(dict(base='a',sha256=hashlib.sha256(b'test').hexdigest(),targets=['a'],classifier=weights,strength=.8)))
            self.assertTrue(select(self.runtime,'studio portfolio',root))
            self.assertFalse(select(self.runtime,'calculate miles',root))
            (root/'adapters.safetensors').write_bytes(b'changed')
            self.assertFalse(select(self.runtime,'studio portfolio',root))

    def test_generation_loop(self):
        from page_specialist import looping
        self.assertTrue(looping([98,3]+[8,9,1]*40))
        self.assertFalse(looping([8,9,1]*5))
        self.assertFalse(looping(list(range(128))*2))
