import unittest
from unittest.mock import Mock, patch
from conversation_plan import classify
from dialogue_review import echo, revise, temperature


class DialogueTests(unittest.TestCase):
    def setUp(self):
        self.open = dict(user='Write a short note', assistant='Would you prefer a formal or informal tone?',
                         response_state='waiting')
        self.request = dict(instruction='Go for it', history=[self.open], _interactive=True)

    def test_state(self):
        judge=Mock(return_value='WRITE')
        self.assertEqual(classify(self.request,judge),'clarify')
        self.assertEqual(classify(dict(self.request,history=[]),judge),'clarify')
        for state in ('cancelled','verified','blocked','failed'):
            self.assertEqual(classify(dict(self.request,history=[dict(self.open,response_state=state)]),judge),'no_replay')
        judge.assert_not_called()
        self.assertEqual(classify(dict(self.request,history=[dict(self.open,assistant='Ready for the note?')]),judge),'continue')

    def test_tool_priority(self):
        for k in ('pending_tool','_goal','timer_candidate','handoffs','image_notes','mcp_context'):
            self.assertIsNone(classify(dict(self.request,**{k:True})))
        with patch('conversation_plan.match',return_value=None):
            self.assertIsNone(classify(dict(self.request,instruction='stop the server',history=[dict(self.open,source_paths=['index.js'])])))
        self.assertEqual(classify(dict(instruction='Hey!')),'greet')
        self.assertIsNone(classify(dict(instruction='Hey, can you show me my files?')))

    def test_bounded_review(self):
        old='the last train leaves the north platform at 12:20'
        self.assertTrue(echo(old+' today',{old}))
        self.assertFalse(echo(old.replace('12','13'),{old}))
        self.assertFalse(echo(old.replace('leaves','never leaves'),{old}))
        judge=Mock(return_value='TOOL_QUERY write')
        strategy,_=revise('Go ahead',[self.open],old,'clarify',judge)
        self.assertEqual(strategy,'CHOICE')
        judge.assert_called_once()

    def test_sampling_scope(self):
        self.assertGreater(temperature(self.request,['humor'],False),0)
        self.assertFalse(temperature(self.request,['code'],False))
        self.assertFalse(temperature(self.request,['writing'],True))
        self.assertFalse(temperature(dict(self.request,pending_tool=True),['dialogue'],False))
