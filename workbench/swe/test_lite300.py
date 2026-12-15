import hashlib
import tempfile
import unittest
from pathlib import Path

from lite300 import encode, freeze, load_prediction, ordered, outcome


class LiteTests(unittest.TestCase):
    def test_resume_and_tamper(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'x.json'
            pred = dict(id='x', run='a', patch='diff')
            record = dict(value=pred, digest=hashlib.sha256(encode(pred)).hexdigest())
            freeze(path, record)
            freeze(path, record)
            self.assertEqual(load_prediction(path, 'x', 'a'), pred)
            with self.assertRaises(ValueError):
                load_prediction(path, 'x', 'b')
            pred['patch'] = 'changed'
            with self.assertRaises(ValueError):
                freeze(path, record)
            path.write_bytes(encode(record))
            with self.assertRaises(ValueError):
                load_prediction(path, 'x', 'a')

    def test_requires_baseline_patch_resolution_and_clean_exit(self):
        base, pred, good = dict(baseline=True), dict(patch='diff'), dict(resolved=True,status=0)
        self.assertEqual(outcome({}, pred, good), 'blocked')
        self.assertEqual(outcome(base, dict(patch=''), good), 'no_patch')
        self.assertEqual(outcome(base, pred, dict(good,status=1)), 'failed')
        self.assertEqual(outcome(base, pred, dict(good,resolved=False)), 'failed')
        self.assertEqual(outcome(base, pred, good), 'verified')

    def test_complete_round_robin(self):
        db = {f'owner__repo{i}-{j}':dict(repo=f'owner/repo{i}',base_commit='a'*40)
              for i in range(12) for j in range(25)}
        ids = ordered(db)
        self.assertEqual(set(ids), set(db))
        self.assertEqual(len({db[k]['repo'] for k in ids[:12]}), 12)
        db.pop(ids[0])
        with self.assertRaises(ValueError):
            ordered(db)
