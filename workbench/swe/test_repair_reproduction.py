from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from issue_feedback import Reproduction
from repair_reproduction import extract,locate,receipt,reproduced


class ReproductionTests(unittest.TestCase):
    issue='''The balance is incorrect.
>>> from ledger import balance
>>> balance(3)
2

Expected output: 4
'''

    def test_report_requires_a_behavioral_oracle(self):
        self.assertIn('assert (balance(3)) == (4)',extract(self.issue))
        self.assertIsNone(extract(self.issue.split('Expected output:')[0]))
        self.assertFalse(reproduced({'status':'ImportError'},self.issue))
        self.assertEqual(receipt('TACK_REPRODUCTION={}'),{'status':'unavailable'})

    def test_same_check_before_edit_and_after_rejection(self):
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            path=root/'ledger.py'
            path.write_text('original')
            def execute(root,code):
                if path.read_text()=='fixed':
                    return {'status':'passed'}
                return {'status':'AssertionError','frames':[['/repo/ledger.py',2,'balance']]}
            r=Reproduction(root,self.issue,run=execute)
            self.assertTrue(r.active)
            self.assertEqual(locate(root,r.baseline),('ledger.py',2,2))
            check=r.wrap('ledger.py',str)
            with self.assertRaisesRegex(ValueError,'Issue example still fails'):
                check('incorrect')
            self.assertEqual(check('fixed'),'fixed')
            self.assertEqual(path.read_text(),'original')
            self.assertEqual(r.events,['AssertionError','AssertionError','passed'])

    def test_locator_searches_tree_and_respects_explicit_scope(self):
        from focus import functions,grounded_site
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            src=root/'ledger.py'
            src.write_text('class Ledger:\n    def balance(self):\n        return 3\n')
            issue='Fix Ledger.balance() in ledger.py'
            self.assertTrue(list(functions(root,issue)))
            self.assertEqual(grounded_site(root,issue,[src]),('ledger.py',2))
            self.assertIsNone(grounded_site(root,issue,[]))

    def test_exception_report_reuses_calls_and_requires_same_error(self):
        issue='''This should succeed.
>>> from ledger import balance
>>> balance(1)
2
>>> balance(0)
Traceback (most recent call last):
ValueError: empty
'''
        code=extract(issue)
        self.assertIn('balance(0)',code)
        self.assertNotIn('balance(1)',code)
        self.assertTrue(reproduced({'status':'ValueError'},issue))
        self.assertFalse(reproduced({'status':'TypeError'},issue))
