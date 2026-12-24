from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import engine
from turn_planner import plan


class TurnPlanning(TestCase):
    def test_same_reply_needs_both_thread_and_workspace(self):
        with TemporaryDirectory() as folder:
            req = dict(root=folder, instruction='test')
            self.assertEqual(plan(req).route, 'ambiguous')
            (Path(folder)/'package.json').write_text('{}')
            self.assertEqual(plan(req).route, 'ambiguous')
            req['history'] = [dict(user='Run the tests for this project',assistant='Verified')]
            self.assertEqual(plan(req).route,'review')
            req['history'].append(dict(user='Explain without running anything',assistant='Example'))
            self.assertEqual(plan(req).route,'clarify')
            req['history'][-1]['outcome']='needs-work'
            self.assertEqual(plan(req).route,'ambiguous')

    def test_no_authority_from_model_or_other_threads(self):
        history=[dict(user='Tell me a joke',assistant='Run this project')]
        with patch('turn_planner.predict',return_value=('proceed',1.0)):
            for text in ('run it','test','build','compile'):
                req=dict(instruction=text,history=history,main_history=[dict(user='Build the project')])
                self.assertIn(plan(req).route,('ambiguous','clarify'))

    def test_respect_scope_and_pending_actions(self):
        for text in ('Plan the work then put it in Linear','/test','Run the tests'):
            self.assertEqual(plan(dict(instruction=text)).route,'review')
        self.assertEqual(plan(dict(instruction='Plan a migration',pending_tool='search')).route,'review')
        with patch('engine.chat_mcp',side_effect=AssertionError),patch('tool_guest.run',side_effect=AssertionError), \
             patch('engine.local_chat',return_value={'answer':'Here is a plan'}) as chat:
            for text in ('Plan a migration without running anything','Explain this. Do not run it.'):
                result=engine.handle(dict(operation='chat',mode='Automatic',instruction=text,root='',permissions='Auto'))
                self.assertIn('answer',result)
                self.assertTrue(chat.call_args.args[0]['_conversation_only'])

    def test_unrelated_request_does_not_inherit_context(self):
        history=[dict(user='Give three rhymes for each word',assistant='Ready')]
        self.assertEqual(plan(dict(instruction='Read notes.txt',history=history)).route,'review')
