import unittest
from dialogue_review import previous_prose, wants_alternative

class AlternativeTests(unittest.TestCase):
    def test_requested_diversity(self):
        for prompt in ('Try again','Another one','Give me a different suggestion','Suggest an alternative'):
            old=[dict(user=prompt,assistant='Wind'),dict(user='hi',assistant='Rain')]
            self.assertEqual(previous_prose(prompt,old,str.casefold),{'wind','rain'})

    def test_reproduction_is_allowed(self):
        for prompt in ('Repeat that verbatim','Copy that again','How many more in another box?'):
            self.assertFalse(wants_alternative(prompt))
            self.assertEqual(previous_prose(prompt,[dict(user='Count',assistant='35')],str.casefold),set())

    def test_tool_records_are_not_creative_prose(self):
        rows=[dict(assistant='Confirmed',observation='MCP'),dict(assistant='{"title":"A"}')]
        self.assertEqual(previous_prose('Another one',rows,str.casefold),set())

class ReferenceTests(unittest.TestCase):
    def test_conjunction_is_not_a_decision(self):
        from conversation_plan import classify
        from unittest.mock import patch
        with patch('conversation_plan.match',return_value=None):
            for prompt in ('Give that summary a heading.', 'Rewrite it more warmly.', 'Translate this passage into Dutch.'):
                row=dict(user='Describe a trail.',assistant='It winds past flowers of red or gold.')
                req=dict(instruction=prompt,history=[row])
                self.assertEqual(classify(req,lambda *_:'ASK'),'continue')
                self.assertIsNone(classify(dict(req,pending_tool={'tool':'send'})))
                row.update(response_state='waiting',assistant='Should I use prose or a list?')
                self.assertEqual(classify(dict(req,instruction='Do it'),lambda *_:'WRITE'),'clarify')
