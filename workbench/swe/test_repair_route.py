import unittest
from repair_route import strategy,retry_steps,recover,expression_request
from harness import compare_baseline


class Routing(unittest.TestCase):
    def test_weak_evidence(self):
        for message in ('','Failed','Failure: invalid','No change','Tests pending'):
            self.assertEqual(strategy(examples=message),'independent')
        self.assertEqual(strategy(checkout={'x':'skipped'}),'independent')

    def test_strong_evidence(self):
        self.assertEqual(strategy(checkout={'x':'failed'}),'evidence')
        self.assertEqual(strategy(reproduced=True),'evidence')
        self.assertEqual(strategy(examples='Failure: [] expected 0, got None'),'evidence')

    def test_no_echo(self):
        mode,q,restore=expression_request('first','seq[-1]')
        self.assertEqual(mode,'independent')
        self.assertNotIn('[-1]',q)
        self.assertEqual(restore('input[0]'),'seq[0]')
        self.assertEqual(restore('input[-1]'),'SKIP')
        with self.assertRaises(ValueError):restore('other[0]')

    def test_recovery(self):
        def reject():raise ValueError('invisible')
        actions=dict(anchor=reject,diagnose=lambda:'verified')
        trace={}
        self.assertEqual(recover(retry_steps('independent','No change'),actions,trace,lambda:True),'verified')
        self.assertEqual(trace['rejections'],['invisible'])
        self.assertIsNone(recover(('diagnose',),actions,{},lambda:False))
        self.assertEqual(retry_steps('evidence','test failed')[0],'diagnose')

    def test_diagnostic_never_treats_setup_errors_as_test_failures(self):
        for outcome,ok in [('error',False),('body_error',True),('passed',False),('failed',True),(None,False)]:
            self.assertEqual(compare_baseline({'a':outcome,'b':'passed'},['a'],['b'],1),ok)
        self.assertFalse(compare_baseline({'a':'failed','b':'failed'},['a'],['b'],1))
        self.assertFalse(compare_baseline({'a':'failed'},['a'],[],2))
