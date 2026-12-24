from unittest import TestCase
from unittest.mock import Mock
from tiny_policy_verify import reconstruct
from memory_resume import wait_ready

class ForegroundCopy(TestCase):
    prompt='Write a lively two-sentence invitation to a pottery sale at Elm Hall on Tuesday at 6 PM. Mention that students are welcome.'
    answer='Join us for a pottery sale at Elm Hall on Tuesday at 6 PM. Students are welcome!'
    def test_patch_both_fields(self):
        history=[dict(user=self.prompt,assistant=self.answer)]
        b=reconstruct('Move it to Thursday at 8 AM. Preserve everything else.',history)
        self.assertEqual(b.schedule_revision(),self.answer.replace('Tuesday at 6 PM','Thursday at 8 AM'))
        self.assertIsNone(reconstruct('Move it to Thursday and make it playful.',history).schedule_revision())
        history[0]['outcome']='waiting'
        self.assertIsNone(reconstruct('Move it to Thursday.',history).schedule_revision())

    def test_missing_statement(self):
        brief=reconstruct(self.prompt,[])
        self.assertTrue(brief.check(self.answer.replace('Students are welcome','See you there')))
        self.assertFalse(brief.check(self.answer))

    def test_prompt_handoff(self):
        now=[0]
        slot=Mock()
        slot.occupied.return_value=True
        def sleep(t):now[0]+=t
        self.assertTrue(wait_ready(dict(operation='side',_interactive=True),lambda:slot.acquire.called,
                        'local',Mock(),slot=slot,timeout=None,clock=lambda:now[0],sleep=sleep))
        self.assertLess(now[0],1)

    def test_recover_without_invented_logistics(self):
        b=reconstruct(self.prompt,[])
        result=b.generate(Mock(return_value='Join us for a surprise activity with free parking!'),Mock())
        self.assertIn('pottery sale at Elm Hall',result)
        self.assertIn('Students are welcome',result)
        self.assertNotIn('parking',result)
        self.assertFalse(b.check(result))

    def test_format_is_not_part_of_the_event(self):
        b=reconstruct(self.prompt,[])
        echoed=self.answer.replace('a pottery sale','a lively two-sentence invitation to a pottery sale')
        self.assertTrue(b.check(echoed))
        result=b.generate(Mock(return_value=echoed),Mock())
        self.assertNotIn('invitation',result)
        self.assertIn('pottery sale',result)

    def test_explanation_limits(self):
        from tiny_policy_verify import explanation_count,complete_sentences
        self.assertEqual(explanation_count('Describe gravity in three sentences.'),3)
        self.assertIsNone(explanation_count('Explain in up to two sentences.'))
        self.assertIsNone(explanation_count('Write a two-sentence poem.'))
        self.assertTrue(complete_sentences('Dr. Fox used 1.5 liters. It worked.',2))
        self.assertFalse(complete_sentences('Only one.',3))

    def test_no_new_urgency(self):
        from draft_contract import reconstruct as contract
        c=contract('Write a two-sentence announcement for our concert on Friday.',[])
        self.assertIn('urgency',c.issue('Join us for our concert on Friday. This is your last chance!'))

    def test_schedule_said_once(self):
        from draft_contract import reconstruct as contract
        c=contract('Write a two-sentence invitation for a concert on Friday.',[])
        self.assertTrue(c.issue('Join us for a concert on Friday. The concert is on Friday.'))

    def test_explanation_keeps_the_mechanism(self):
        from tiny_policy_verify import faithful_explanation
        source='A wind turbine turns moving air into electricity using blades and a generator.'
        self.assertTrue(faithful_explanation(source,'Moving air turns the blades to make electricity.'))
        self.assertFalse(faithful_explanation(source,'A wind turbine stores heat during the day.'))
