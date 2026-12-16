"""CPU-only checks for Qwen3.5 routing, provenance and proposal limits."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import engine
import hybrid_specialists as hs
from swe_agent import MediumPolicy


class NativeSpecialists(unittest.TestCase):
    def test_budget(self):
        for level in (0,2,4):
            self.assertEqual(hs.available_budget(0, 2048*hs.MIB, level),0)
        self.assertEqual(hs.available_budget(900,1000,1),0)
        self.assertEqual(hs.available_budget(0,700*hs.MIB,1),4*hs.MIB)
        self.assertEqual(hs.available_budget(0,2048*hs.MIB,1),64*hs.MIB)

    def test_scope(self):
        self.assertEqual(hs.domain('return list(values)'), 'collections')
        self.assertEqual(hs.domain('if len(ids) <= cap:'), 'bounds')
        self.assertIsNone(hs.domain('return data.values()'))
        self.assertIsNone(hs.eligible('return max(xs)', 'Do not edit this maximum.'))
        self.assertIsNone(hs.eligible('return list(xs)', 'Sort another function.'))

    def test_require_domain_evidence(self):
        for line in ('if len(records) < n:', 'return max(rows)', 'yield rows',
                     'return list(records)', 'if records[0] is None:'):
            self.assertIsNone(hs.eligible(line, 'Update the package metadata'))
        self.assertEqual(hs.eligible('if len(rows) < cap:', 'Fix the off-by-one error'), 'bounds')

    def test_nonbehavioral_requests(self):
        self.assertIsNone(hs.eligible('return list(xs)', 'Document the sort order'))
        self.assertIsNone(hs.eligible('if len(xs) < n:', 'Log the current limit'))
        self.assertIsNone(hs.eligible('return max(xs)', 'Sum values in a different function'))

    def test_deltas(self):
        self.assertTrue(hs.valid('return list(xs)','return sorted(xs)'))
        self.assertTrue(hs.valid('if len(rows) < limit:', 'if len(rows) <= limit:'))
        self.assertTrue(hs.valid('return list(xs)','return list(reversed(xs))'))
        self.assertTrue(hs.valid('yield items','yield items.copy()'))
        self.assertFalse(hs.valid('return list(xs)','return sorted(ys)'))
        self.assertFalse(hs.valid('return list(xs)','return sorted(xs, key=f)'))
        self.assertFalse(hs.valid('return list(xs)','return sorted(xs); change()'))
        self.assertFalse(hs.valid('if len(rows) < limit:', 'if len(rows) <= other:'))
        self.assertFalse(hs.valid('if len(rows) < limit:', 'if len(rows) <= limit: run()'))
        self.assertFalse(hs.valid('return max(xs)','SKIP'))

    def test_selected_file_rank(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            (root/'totals.py').write_text('def total(amounts):\n    return max(amounts)\n')
            self.assertTrue(hs.localized(root,'totals.py','Fix total in totals.py to sum amounts',2))
            self.assertFalse(hs.localized(root,'totals.py','Fix total in totals.py to sum amounts',9))

    def test_stream_budget(self):
        bank=SimpleNamespace(instructions={'collections':object()})
        self.assertIsNone(hs.stream_for(bank,None,'bounds',4*hs.MIB))
        self.assertFalse(bank.instructions)

    def test_specialist_uses_visible_location(self):
        from swe_agent import repair
        source='def in_range(values, cap):\n    if len(values) < cap:\n        return True\n    return False\n'
        policy=MediumPolicy()
        policy.localized=True
        with patch.object(hs,'infer',return_value='if len(values) <= cap:') as infer:
            result,meta=repair('x.py',source,'Include the upper bound',1,
                               lambda code:code,policy=policy)
        self.assertIn('len(values) <= cap:',result)
        self.assertEqual(infer.call_args.args[:2],('bounds','if len(values) < cap:'))
        self.assertEqual(meta['attempts'],1)

    def test_wrong_base_rejected_before_loading(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)
            folder=home/'workbench/lora-q35-bounds/adapter'
            folder.mkdir(parents=True)
            (folder/'adapter_config.json').write_text(json.dumps(dict(base_sha256='other')))
            (home/'coding-model.json').write_text(json.dumps({'0.8B':{'sha256':{'model.safetensors':'base'}}}))
            with self.assertRaises(ValueError):
                hs.adapter_path(home,'bounds')
