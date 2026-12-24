"""Contrast supplied facts with the same details introduced only by the writer."""
import unittest
from tiny_policy_verify import reconstruct
from tiny_policy_recall import logistics

class Grounding(unittest.TestCase):
    def test_unsupported_perks_and_conditions(self):
        for event in ('reading', 'craft session', 'city walk', 'outdoor movie'):
            request=f'Write an invitation for the {event} on Friday at noon.'
            for claim in ('Tea is included.', 'Free parking.', 'Bring a deposit.',
                          'Wheelchairs are available.', 'Sample the chocolates.',
                          'Register before Thursday.', 'Admission is $10.', 'Enjoy live piano.'):
                with self.subTest(event=event,claim=claim):
                    b=reconstruct(request,[])
                    self.assertTrue(b.check(f'Join us for the {event} on Friday at noon! '+claim))

    def test_positive_support(self):
        for claim in ('Coffee is included.', 'Parking is free.', 'Tools are provided.'):
            b=reconstruct('Write an invitation for a gallery tour on Monday. '+claim,[])
            self.assertFalse(b.check('Join us for a gallery tour on Monday. '+claim))

    def test_prior_generated_perks_are_not_evidence(self):
        history=[dict(user='Write an invitation for a book fair on Monday.',
                      assistant='Free coffee and parking at the book fair on Monday.')]
        self.assertIn('specify',logistics('Is it free?',history))

    def test_no_context_export(self):
        for field in ('observation','pending_tool','origin_chat','attachments'):
            row={'user':'Write a notice for a violin class on Monday.',field:'private'}
            self.assertIsNone(logistics('Are supplies provided?',[row]))

    def test_connective_and_negative_controls(self):
        b=reconstruct('Write a one-sentence notice for a race on Friday. Walkers are welcome.',[])
        self.assertFalse(b.check('Join the race on Friday, where walkers are welcome.'))
        self.assertTrue(b.check('Join the race on Friday, where prizes are provided.'))

    def test_retrieved_closing(self):
        from unittest.mock import Mock
        for n in range(10,18):
            b=reconstruct(f'Write a {n}-word invitation to a poetry reading on Thursday at noon.',[])
            v=b.generate(Mock(return_value='Enjoy free ice cream!'),Mock())
            self.assertIsNotNone(v)
            self.assertFalse(b.check(v))
            self.assertNotIn('cream',v)
            self.assertTrue(b.check(v+' Free ice cream.'))

    def test_welcome(self):
        from unittest.mock import Mock
        b=reconstruct('Draft a one-sentence welcome to the guitar recital in Dublin on Saturday.',[])
        v=b.generate(Mock(return_value='Meet our celebrity guests.'),Mock())
        self.assertIsNotNone(v)
        self.assertFalse(b.check(v))

    def test_unassigned_quote(self):
        b=reconstruct('Write an announcement for a fair on Saturday. Include “Big Sky”.',[])
        self.assertTrue(b.check('Join us for a fair on Saturday at Big Sky.'))
        self.assertTrue(b.check('Join us for a fair on Saturday hosted by Big Sky.'))
        self.assertFalse(b.check('Big Sky! Join us for a fair on Saturday.'))

    def test_salvage_user_facts(self):
        from unittest.mock import Mock
        for prompt,words in [
            ('Write a one-sentence announcement about an art walk on Tuesday. Children are welcome.', ['children','art walk']),
            ('Draft a two-sentence announcement for a recital on Friday. Mention “Night Music”.',['night music','recital'])]:
            b=reconstruct(prompt,[])
            v=b.generate(Mock(return_value='Enjoy cocktails at the bar.'),Mock())
            self.assertIsNotNone(v)
            self.assertFalse(b.check(v))
            self.assertTrue(all(w in v.lower() for w in words))

class CompositionalChecks(unittest.TestCase):
    def test_year_has_no_implied_programme(self):
        from unittest.mock import Mock
        b=reconstruct('Write a one-sentence notice for a lecture about 1832 in Prague.',[])
        self.assertTrue(b.check('A lecture about 1832 in Prague will feature a famous historian.'))
        v=b.generate(Mock(side_effect=AssertionError),Mock())
        self.assertFalse(b.check(v))
        self.assertIn('1832 in Prague',v)

    def test_complete_invitation(self):
        from unittest.mock import Mock
        b=reconstruct('Write a ten-word invitation to a choir rehearsal in Delft on Saturday.',[])
        self.assertIsNone(b.assemble(b.event_line(),'Join the choir.'))
        v=b.generate(Mock(side_effect=AssertionError),Mock())
        self.assertFalse(b.check(v))
        self.assertIn('a choir rehearsal in Delft on Saturday',v)
