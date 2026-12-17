from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from checkout_feedback import CheckoutChecks
from repair_budget import strength,spend_retry

class ProbeTests(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name).resolve()
        self.path=self.root/'ledger.py'
        self.src='def balance(value):\n    return value - 1\n'
        self.path.write_text(self.src)
        (self.root/'test_ledger.py').write_text('from ledger import balance\ndef test_balance():\n    assert balance(3)==4\n')

    def test_real_failure_context_and_restore(self):
        def run(root,args):
            self.assertEqual(args,['test_ledger.py','-k','test_balance'])
            if '+ 1' in self.path.read_text():return {'case':'passed'},''
            return {'case':'failed'},'Expected 4 but received 2'
        h=CheckoutChecks(self.root,'Correct the balance',run)
        check=h.wrap('ledger.py',self.src,str)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError,'Expected 4'):check(self.src.replace('- 1','- 2'))
            self.assertEqual(self.path.read_text(),self.src)
        self.assertEqual(h.remaining,2)
        good=self.src.replace('- 1','+ 1')
        self.assertEqual(check(good),good)
        self.assertEqual(self.path.read_text(),self.src)

    def test_missing_result_cannot_pass(self):
        results=iter([({'case':'passed'},''),None])
        h=CheckoutChecks(self.root,'Correct the balance',lambda *_:next(results))
        with self.assertRaisesRegex(ValueError,'Probe unavailable'):
            h.wrap('ledger.py',self.src,str)(self.src.replace('1','2'))
        self.assertEqual(self.path.read_text(),self.src)

    def test_gates(self):
        self.assertEqual(strength(dict(trace=1)),0)
        self.assertEqual(strength(dict(trace=1,frame=1)),2)
        m=dict(status='Stalled',attempts=3,seconds=18)
        self.assertFalse(spend_retry(m,0))
        self.assertTrue(spend_retry(dict(m,failure='Checkout test failed.'),0))
        self.assertFalse(spend_retry(dict(m,status='Stopped'),2))
