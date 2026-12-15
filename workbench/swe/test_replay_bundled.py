import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from replay_bundled import summary


class ReplayAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        ids = [str(i) for i in range(12)]
        (self.root/'dev-freeze.json').write_text(json.dumps(dict(cases=ids)))
        self.write_rows('predictions', [dict(instance_id=i, model_patch='diff') for i in ids])
        digest = hashlib.sha256((self.root/'dev-predictions.jsonl').read_bytes()).hexdigest()
        (self.root/'dev-predictions.sha256').write_text(digest)
        self.write_rows('trace', [dict(id=i,wall_s=1,rss_GB=2,mlx_GB=1) for i in ids])
        self.checks = [dict(id=i,strict=True,passed=True,patch=True,wall_s=5,
                            receipt=dict(resolved=True,status=0)) for i in ids]
        self.write_rows('checks', self.checks)

    def write_rows(self, key, rows):
        (self.root/f'dev-{key}.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))

    def test_rates_use_both_phases(self):
        result = summary(self.root, 'dev')
        self.assertEqual(result['repairs_per_second'], 2)
        self.assertEqual(result['repairs_per_second_per_prediction_GB'], 1)

    def test_file_failure_cannot_count_as_pass(self):
        self.checks[0]['receipt']['status'] = 1
        self.write_rows('checks',self.checks)
        with self.assertRaisesRegex(ValueError,'pass flag'):
            summary(self.root,'dev')

    def test_missing_receipt(self):
        self.write_rows('checks', self.checks[:-1])
        with self.assertRaisesRegex(ValueError,'Incomplete'):
            summary(self.root,'dev')

    def test_tampered_prediction(self):
        self.write_rows('predictions',[])
        with self.assertRaisesRegex(ValueError,'fingerprint'):
            summary(self.root,'dev')
