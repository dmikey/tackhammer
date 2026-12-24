from unittest import TestCase
from unittest.mock import Mock
from draft_contract import reconstruct,resolve_schedule

class ContractTests(TestCase):
    initial = 'Write an invitation for our picnic on Friday at 6 PM in Maple Park.'
    answer = 'Please join us for our picnic on Friday at 6 PM in Maple Park.'
    def setUp(self):
        self.history = [dict(user=self.initial,assistant=self.answer)]

    def test_replace(self):
        c = reconstruct('Actually, Saturday.',self.history)
        generate = Mock(side_effect=AssertionError)
        self.assertEqual(c.generate(generate,print),self.answer.replace('Friday','Saturday'))

    def test_persist(self):
        h = self.history+[dict(user='Make it warmer.',assistant=self.answer),
                          dict(user='Actually, Saturday.',assistant=self.answer.replace('Friday','Saturday'))]
        c = reconstruct('Shorten it.',h)
        self.assertEqual(c.active,{'day':'Saturday','time':'6 PM'})
        self.assertTrue(c.issue('Join us Saturday for a picnic in Maple Park.'))
        self.assertTrue(c.issue('Join us Saturday for a picnic at 6 PM.'))
        self.assertTrue(c.issue('Join us Saturday at 6 PM in Maple Park.'))
        self.assertTrue(c.issue('Join us Friday for a picnic at 6 PM in Maple Park.'))
        self.assertFalse(c.issue('Join us Saturday for a picnic at 6pm in Maple Park.'))

    def test_retry(self):
        c = reconstruct('Make it warmer.',self.history)
        result = self.answer.replace('Please join us','We would love to see you')
        draft = Mock(side_effect=[self.answer,result])
        self.assertEqual(c.generate(draft,print),result)
        self.assertEqual(draft.call_count,2)
        self.assertIn('Actually revise',draft.call_args.args[1])

    def test_abstain(self):
        c = reconstruct('Make it warmer.',self.history)
        draft = Mock(return_value='I sent the email.')
        self.assertIsNone(c.generate(draft,print))
        self.assertEqual(draft.call_count,2)

    def test_scope(self):
        for text in ('When is it?', 'Send it', 'Read my file', 'Make it a game', 'Write an app for invitations on Friday', 'Write a song about a message on Monday'):
            self.assertIsNone(reconstruct(text,self.history),text)
        self.assertIsNone(reconstruct('Make it warmer',self.history+[dict(user='Hi',assistant='Hello')]))
        self.assertIsNone(reconstruct('Shorten it',[dict(self.history[0],origin_chat='other')]))

    def test_ambiguous(self):
        for t in ('Meet Monday or Friday','Meet around 4pm','Meet before Wednesday'):
            self.assertIsNone(resolve_schedule([t]))

    def test_time(self):
        self.assertEqual(resolve_schedule(['Monday at 3pm','Remove the time']),{'day':'Monday'})
        self.assertEqual(resolve_schedule(['Friday at 9am','Make it 10:30 AM']),{'day':'Friday','time':'10:30 AM'})
        self.assertEqual(resolve_schedule(['Friday at 13pm']),{'day':'Friday'})
        self.assertEqual(resolve_schedule(['Meet tUeSdAy at 8:15 pM']),{'day':'tUeSdAy','time':'8:15 pM'})

    def test_quotes(self):
        c = reconstruct('Write a note under 8 words. Include "Blue Team".',[])
        self.assertTrue(c.issue('Hi everyone!'))
        self.assertTrue(c.issue('Hi Blue Team. Can we meet again later?'))
        self.assertFalse(c.issue('Hi Blue Team, welcome!'))

    def test_omit_superseded(self):
        h = self.history+[dict(user='Actually Saturday',assistant=self.answer.replace('Friday','Saturday'))]
        c = reconstruct('Make it warmer.',h)
        draft = Mock(return_value='Our picnic is Saturday at 6 PM in Maple Park. We hope you come!')
        self.assertIsNotNone(c.generate(draft, print))
        self.assertNotIn('Friday',draft.call_args.args[1])
        self.assertIn('Saturday',draft.call_args.args[1])

    def test_before_project(self):
        from unittest.mock import patch
        import engine
        request = dict(operation='chat',instruction='Write a quick invitation to Rosa for the dance class on Monday at 4pm in Hall R.',mode='Automatic',_interactive=True,root='',network_allowed=True)
        with patch('engine.local_chat',return_value=dict(answer='ok')) as chat:
            out = engine.handle(request)
        self.assertEqual(out['answer'],'ok')
        self.assertTrue(chat.call_args.args[0]['_unsent_draft'])
        self.assertFalse(chat.call_args.args[0]['network_allowed'])

    def test_modifiers(self):
        h = self.history+[dict(user='Move it to Sunday. Keep everything else.',assistant=self.answer.replace('Friday','Sunday'))]
        c = reconstruct('Make it friendlier. Keep the details.',h)
        self.assertEqual(c.active,{'day':'Sunday','time':'6 PM'})
        self.assertIsNone(reconstruct('Make it shorter. Send it.',h))
        self.assertIsNone(reconstruct('Write a note for Friday and send it.',[]))

    def test_style_changes_body(self):
        initial = 'Subject: Picnic\nHi friends,\n' + self.answer
        c = reconstruct('Make it friendlier.', [dict(user=self.initial, assistant=initial)])
        for superficial in (initial.replace('Hi', 'Hey'), initial.replace('Picnic', 'A lovely evening together'),
                            initial + '\nBest regards,\nAll the team', initial.replace('Please', 'Kindly')):
            self.assertIn('main sentence', c.issue(superficial))
        fresh = 'We’d love your company for our picnic on Friday at 6 PM in Maple Park!'
        self.assertIn('repeated', c.issue(fresh + ' ' + fresh))
        generate = Mock(side_effect=[initial.replace('Hi', 'Hey'), fresh])
        self.assertEqual(c.generate(generate, lambda _: None), fresh)
        self.assertIn('main sentence', generate.call_args.args[1])

    def test_schedule_edit_after_style(self):
        h = self.history + [dict(user='Make it warmer.', assistant=self.answer)]
        c = reconstruct('Make it Tuesday.', h)
        self.assertEqual(c.generate(Mock(side_effect=AssertionError), print), self.answer.replace('Friday','Tuesday'))

import unittest
class CoordinatedRevision(unittest.TestCase):
    def test_preservation_clause(self):
        from draft_contract import shared_revision
        history=[dict(user='Write an invitation for a walk on Sunday at noon.',assistant='Join our walk on Sunday at noon.')]
        for clause in ('and retain all the facts',', but keep the timing','and preserve the details'):
            edit=shared_revision('Make it friendlier '+clause+'.',history)
            self.assertIsNotNone(edit)
            log=[]
            edit.generate(lambda *args:'Come join our walk on Sunday at noon!',log.append)
            self.assertTrue(log[0].startswith('Revising '))

class EventSpanTests(TestCase):
    def test_missing_detail_repair(self):
        for event in ('a lantern walk on Wednesday at noon in Grove Park','our spring recital on Sunday at 3 PM in Birch Hall'):
            history=[dict(user='Write an invitation for '+event+'.',assistant='Join us for '+event+'.')]
            contract=reconstruct('Make it warmer and preserve all the facts.',history)
            bad=Mock(return_value='You are invited to a party!')
            result=contract.generate(bad,lambda _:None)
            self.assertIn(event,result)
            self.assertFalse(contract.issue(result))
            self.assertIn(history[0]['assistant'],bad.call_args.args[1])

    def test_wrapped_original_is_not_a_rewrite(self):
        history=[dict(user='Write an invitation for a dance on Monday.', assistant='Join us for a dance on Monday.')]
        c=reconstruct('Make it friendlier.',history)
        self.assertTrue(c.issue('The dance invites you to join us for a dance on Monday.'))
        self.assertFalse(c.issue('We’d love your company for a dance on Monday!'))
