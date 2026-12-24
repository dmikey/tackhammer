"""Independent probes, run after freezing tiny_policy.npz. Never train from this file."""
import time
import unittest
from unittest.mock import patch

import numpy as np
import tiny_policy as policy

# Each case is an independent utterance, not an entity permutation.
PROBES = [
('000','List three brass instruments.'),
('000','What time is sunrise in Barcelona?'),
('000','Is a shark a fish?'),
('000','Write two sentences about a quiet street.'),
('000','Give me a recipe for lentil soup.'),
('000','A tagline for a small bakery, please.'),
('000','Can a pear tree grow in a pot?'),
('000','What year was the printing press invented?'),
('001','Why are sunsets red?'),
('001','How do octopuses change color?'),
('001','Show how a pulley reduces effort.'),
('001','Explain caching in everyday words.'),
('001','What causes fog to form?'),
('001','How is revenue different from profit?'),
('001','Why would a database need a primary key?'),
('001','How can a sailor travel against the wind?'),
('100','Did they finish in time?'),
('100','Who was her predecessor?'),
('100','Could I do the same indoors?'),
('100','How long would it take?'),
('100','Any cheaper alternatives to those?'),
('100','Does either work on a phone?'),
('100','Just the name of the winner, please.'),
('100','And in Portugal?'),
('101','Why might the other approach be faster?'),
('101','Explain what went wrong there.'),
('101','How does that differ from freezing?'),
('101','What makes those two disagree?'),
('101','Why is the second option safer?'),
('101','How does it manage to stay afloat?'),
('101','Could you show how they are related?'),
('101','Why would that change in winter?'),
('110','Use fewer adjectives in the opening.'),
('110','Make the invitation sound less formal.'),
('110','Switch the setting to a train station.'),
('110','Leave the first paragraph alone but tighten the rest.'),
('110','Give it a happier ending.'),
('110','Take out the price and insert a deadline.'),
('110','Put those details in a table.'),
('110','Keep the title and rewrite the body.'),
]


class PolicyTests(unittest.TestCase):
    def test_offline_and_missing(self):
        with patch.object(policy,'weights',side_effect=FileNotFoundError):
            self.assertEqual(policy.advice('Test',[]),'')
        for q in ('','a'*601,' /lookup something'):
            self.assertEqual(policy.advice(q,[]),'')

    def test_no_context(self):
        with patch.object(policy,'predict',return_value=np.array([[1.,1.,0.]])), patch.object(policy,'weights'):
            for history in ([],[dict(user='a',outcome='needs-work')]):
                self.assertEqual(policy.advice('Revise',history),'')

    def test_abstain(self):
        with patch.object(policy,'predict',return_value=np.array([[.5,.5,.5]])), patch.object(policy,'weights'):
            self.assertEqual(policy.advice('Ambiguous',[dict(user='prior')]),'')

    def test_retry_does_not_cross_tool_boundaries(self):
        row = dict(user='Draft a greeting', assistant='Hello, everyone.')
        with patch.object(policy, 'advice', return_value=policy.REVISION):
            for key in ('observation','source_paths','attachments','origin_chat','timer_setup','pending_tool'):
                self.assertIsNone(policy.revision_retry('Change it',[dict(row, **{key:True})]))
            retry = policy.revision_retry('Change it',[row])
            self.assertEqual([r['role'] for r in retry],['system','user'])
            self.assertNotIn(row['assistant'],retry[0]['content'])
            self.assertIn(row['assistant'],retry[1]['content'])
            self.assertIn(row['user'],retry[1]['content'])

    def test_no_retry_without_revision(self):
        with patch.object(policy,'advice',return_value=''):
            self.assertIsNone(policy.revision_retry('Change it',[dict(user='Write',assistant='Test')]))

    def test_size(self):
        self.assertLess(sum(x.nbytes for x in policy.weights()),40000)


def report():
    history='We are organizing a small community event.'
    start=time.perf_counter()
    policy.advice(PROBES[0][1],[dict(user=history)])
    print('First decision ms',round(1000*(time.perf_counter()-start),2))
    times=[]
    for _,q in PROBES*10:
        start=time.perf_counter()
        policy.advice(q,[dict(user=history)])
        times.append(1000*(time.perf_counter()-start))
    print('Warm median/p95 ms',np.percentile(times,[50,95]))
    x=policy.features([q for _,q in PROBES],[history]*len(PROBES))
    y=np.array([list(t) for t,_ in PROBES],int)
    scores=policy.predict(x,policy.weights())
    print('Heads', policy.HEADS)
    print('Correct /',len(PROBES), ((scores>.5)==y).sum(0))
    print('All three correct',((scores>.5)==y).all(1).sum())
    print('Positive hits and calls at .93',((scores>.93)*y).sum(0),(scores>.93).sum(0))


if __name__=='__main__':
    report()
    unittest.main()
