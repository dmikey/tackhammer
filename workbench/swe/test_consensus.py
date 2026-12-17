import unittest
import numpy as np
from residual_head import reconcile,LABELS
from clean_context import compact
from observation_pairs import examples


class Consensus(unittest.TestCase):
    def test_short_observation(self):
        brief='Issue: wrong total\nAttempt: changed precision\nEvidence: input lost'
        self.assertEqual(compact(brief+' Local rank score 0.9'),brief)
        self.assertEqual(compact(brief),brief)

    def test_disagreement(self):
        first=np.eye(5)
        current=np.roll(first,1,axis=1)*3
        self.assertEqual(reconcile(first,current,4).tolist(),[0,2,3,4,0])
        self.assertEqual(reconcile(first,current,1).tolist(),[1,2,3,4,0])
        self.assertEqual(int(reconcile(first[0],current[0],4)),LABELS.index('guard'))

    def test_separate_domains(self):
        seen=set()
        for name in ('train','dev','probe'):
            issues={q.splitlines()[0] for l,q in examples(name)}
            self.assertFalse(issues&seen)
            seen.update(issues)
