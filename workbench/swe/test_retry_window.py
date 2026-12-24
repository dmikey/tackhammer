import unittest
from anchored_retry import anchored_retry

class RetryWindowTest(unittest.TestCase):
    def run_case(self,issue,numbered=False):
        source = ''.join(f'v{i} = {i}\n' for i in range(1,140)).replace('v102 = 102','latency_limit = 102').replace('v126 = 126','latency_limit = 126')
        trace, prompts = {}, []
        def ask(instruction, prompt, n):
            prompts.append(prompt)
            return 'OUTSIDE'
        anchored_retry(source,issue,'worker.py',3,110,self.fail,ask,'',trace,numbered=numbered)
        self.assertEqual(len(prompts),2)
        self.assertEqual(trace['anchor_previous'],[3,38])
        self.assertNotIn('latency_limit = 126',prompts[1])
        self.assertLessEqual(trace['anchor_visible'][1],110)
        return prompts[1],trace['anchor_visible']

    def test_match_in_tail(self):
        for numbered in (True,False):
            prompt,region=self.run_case('Check the latency_limit setting',numbered)
            self.assertIn('latency_limit = 102',prompt)
            self.assertTrue(region[0]<=102<=region[1])

    def test_no_evidence_stays_adjacent(self):
        self.assertEqual(self.run_case('No unique evidence')[1],[39,74])
