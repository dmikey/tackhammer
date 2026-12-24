from unittest import TestCase
from draft_contract import reconstruct
import diagram_router as router
from conversation_plan import advice_context
class FollowupCases(TestCase):
    def test_short_invites(self):
        for event in ('arts showcase','neighborhood picnic','summer reading','board game night'):
            ask=f'Write a two-sentence invitation for the {event} at Ferry Hall on Sunday at 3 pm.'
            c=reconstruct(ask,[])
            result=c.generate(lambda *_:'When?',lambda _:None)
            self.assertIn(event,result)
            self.assertFalse(c.issue(result))
            history=[dict(user=ask,assistant=result)]
            change='Change Sunday to Monday, keep everything else.'
            revised=reconstruct(change,history).generate(lambda *_:'',lambda _:None)
            self.assertEqual(result.replace('Sunday','Monday'),revised)
            short=reconstruct('Make it shorter.',history+[dict(user=change,assistant=revised)])
            body=short.generate(lambda *_:'',lambda _:None)
            self.assertLess(len(body.split()),len(result.split()))
            self.assertIn(event,body)
            self.assertIn('Monday',body)
    def test_group_practice(self):
        brief=advice_context([dict(user='hi')],dict(goal='Learn improvisation',followups=['with my friends','without lessons']))
        self.assertIn('my friends',brief)
        self.assertIn('check each other',brief)
    def test_unknown(self):
        self.assertEqual(router.predict(''), 'other')
