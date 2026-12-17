import unittest
from copy import deepcopy
from paired_django import classify,signature

class PairedChecks(unittest.TestCase):
    def setUp(self):
        self.clean=dict(cases={'a':'passed','b':'skipped'},status=0)
        self.fixed=dict(cases={'a':'passed','b':'skipped','c':'passed'},status=0,resolved=True)
        self.fail=dict(cases={'a':'passed','b':'skipped','c':'failed'},status=1,regression=0,fail=['failed','passed'])
    def verdict(self,other=None):
        return classify([self.clean,self.fail,self.fixed,self.fail if other is None else other],['app.py'])
    def test_paired(self):
        self.assertEqual(self.verdict(),'behavior repaired')
        self.assertNotEqual(self.verdict(self.fixed),'behavior repaired')
        self.fixed['cases']['a']='skipped'
        self.assertEqual(self.verdict(),'inconclusive')
    def test_skip_target(self):
        self.fixed['resolved']=False
        self.assertEqual(self.verdict(),'inconclusive')
    def test_no_missing_tests(self):
        del self.fixed['cases']['a']
        self.assertEqual(self.verdict(),'lost coverage')
    def test_setup(self):
        self.fail=dict(signature=signature('File "/repo/app.py", line 15\nTypeError: invalid\nIMPULSE_GUEST_OK'))
        self.assertEqual(self.verdict(),'startup repaired')
        self.assertEqual(self.verdict(dict(signature=None)),'inconclusive')
        self.fail['signature'][0]='other.py'
        self.assertEqual(self.verdict(),'inconclusive')
    def test_no_observed_failure(self):
        self.fail['fail']=['passed']
        self.assertEqual(self.verdict(),'inconclusive')
