import unittest
from workflow_gate import verified_win
from run_workflows import cases,PROFILES,matches

class NativeCheck(unittest.TestCase):
    def test_coverage(self):
        self.assertEqual(set(cases()),set(PROFILES))
        self.assertEqual(len(cases()),36)
        for pair in cases().values():
            self.assertEqual(len(pair),2)
            for text,source,want in pair:
                self.assertTrue(text and want)
                self.assertFalse(matches(None,want))

    def test_requires_both_wins(self):
        def turn():
            return dict(version='v',sha256='w',base=dict(used=True,passed=False),
                        previous=dict(used=True,passed=False),candidate=dict(used=True,passed=True))
        rows=[[turn(),turn()] for _ in range(12)]
        self.assertTrue(verified_win(rows,'v','w'))
        self.assertFalse(verified_win(rows[:-1],'v','w'))
        self.assertFalse(verified_win(rows,'v','other'))
        for key in ['base','previous','candidate']:
            rows[0][0][key]['used']=False
            self.assertFalse(verified_win(rows,'v','w'))
            rows[0][0]=turn()
        rows[0][0]['base']['passed']=True
        rows[0][0]['candidate']['passed']=False
        self.assertFalse(verified_win(rows,'v','w'))
        rows[0][0]=turn()
        for pair in rows:
            for item in pair:item['previous']['passed']=True
        self.assertFalse(verified_win(rows,'v','w'))
