"""Offline validation of the development audit, including corrupt receipts."""
import json
import unittest

if __package__:
    from . import audit_receipts as audit
    from .policies import rank, retry
else:
    import audit_receipts as audit
    from policies import rank, retry


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.shapes = json.loads((audit.HERE/'hardware.json').read_text())
        self.rows = [json.loads(x) for x in (audit.HERE/'replay.jsonl').read_text().splitlines()]
        self.expected = [x[0] for x in audit.CASES]

    def test_unpaired_data(self):
        for rows in (self.rows[:-1], self.rows + [self.rows[0]]):
            with self.assertRaises(ValueError):
                audit.paired(rows,self.expected)

    def test_no_claim_without_check(self):
        row = next(r for r in self.rows if r['reason']=='passed')
        row['checks'] = []
        with self.assertRaises(ValueError):
            audit.paired(self.rows,self.expected)

    def test_no_negative_reuse(self):
        self.rows[0]['calls'][0]['prefix_reused'] = -1
        with self.assertRaises(ValueError):
            audit.paired(self.rows,self.expected)

    def test_duplicate_pass(self):
        row = next(r for r in self.rows if r['reason']=='passed')
        row['checks'] *= 2
        with self.assertRaises(ValueError):
            audit.paired(self.rows,self.expected)

    def test_wrong_cache_precision_size(self):
        self.shapes['16x127']['rows']['8/mlx']['bytes'] = 127*16*128
        with self.assertRaises(ValueError):
            audit.hardware(self.shapes)

    def test_nonfinite_timing(self):
        self.shapes['32x511']['rows']['16/mlx']['median_us'] = float('nan')
        with self.assertRaises(ValueError):
            audit.hardware(self.shapes)

    def test_wrong_compact_selection(self):
        self.shapes['16x511']['compact'] = '16/mlx'
        with self.assertRaises(ValueError):
            audit.hardware(self.shapes)

    def test_static_validation(self):
        source = 'def f(x):\n    return x\n'
        candidates = [('base','return x'),('bad','return ('),('other','def g():'),('valid','return x+1'),
                      ('duplicate','return x+1'),('compound','return x; pass')]
        selected = rank(source,2,'Increment x',candidates)
        self.assertEqual([name for name,_,_ in selected], ['valid'])

    def test_retry_limits(self):
        for reason in ('pressure','infrastructure','passed'):
            self.assertFalse(retry(1,1,reason,1))
        self.assertTrue(retry(2,27,'failed test',1))
        self.assertFalse(retry(2,27,'invalid',1))
        self.assertFalse(retry(2,28,'failed test',1))
        self.assertFalse(retry(3,1,'failed test',1))
        self.assertFalse(retry(1,1,'failed test',0))

    def test_resource_grid(self):
        counts = audit.resources()
        self.assertEqual(sum(counts.values()),144)
        self.assertTrue(all(counts.values()))

    def test_rotations_count_all_cases(self):
        result = audit.localization()
        self.assertEqual(result['trials'], len(self.expected)**2)
        for values in result['views'].values():
            self.assertLessEqual(max(values.values()),result['trials'])

    def test_deterministic_report(self):
        first = audit.audit()
        self.assertEqual(first,audit.audit())
        for key in ('base','adaptive'):
            self.assertEqual(first['replay'][key]['tasks'],len(self.expected))


if __name__=='__main__':
    unittest.main()
