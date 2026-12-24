"""Threaded dispatch checks at the worker boundary. No render or remote calls."""
import unittest
from unittest.mock import patch,Mock
import engine
from image_tool import threaded_prompt


class ThreadedTools(unittest.TestCase):
    scene='a neon city with big lights'
    history=[dict(user='Draw '+scene,image_prompt=scene,assistant='The image is ready.')]
    style='Can you make it look more like a todd mcfarlane city in the picture?'

    def test_variations_keep_scene_and_pass_review(self):
        for text,detail in [(self.style,'mcfarlane'),('Make the picture look like a charcoal etching','charcoal'),
                            ('Can you turn it into a drawing with thick ink lines?','ink lines'),
                            ('Give it an art deco style','art deco')]:
            req=dict(operation='chat',mode='Automatic',root='',instruction=text,history=self.history,
                     network_allowed=False,_interactive=True)
            with patch('engine.local_chat',side_effect=AssertionError),patch('agent_review.review',return_value=False) as review,patch('execution_loop.image') as render:
                engine.handle(req)
                review.assert_called_once()
                self.assertEqual(review.call_args.args[:2],('image',text))
                self.assertIn(self.scene,review.call_args.args[2])
                self.assertIn(detail,review.call_args.args[2])
                render.assert_not_called()
                review.return_value=True
                render.return_value=dict(answer='Simulated',route='Image')
                engine.handle(req)
                render.assert_called_once()
                self.assertEqual(review.call_args.args[2],render.call_args.args[0])

    def test_no_authority_from_other_subjects(self):
        judge=Mock(return_value='EDIT')
        for q in ['Explain this picture','Do not render it','Write a poem about it','Make it look like a website','Make an app','Send it to someone']:
            self.assertIsNone(threaded_prompt(q,self.history,judge),q)
        for attr in [dict(origin_chat='elsewhere'),dict(outcome='needs-work'),dict(timer_setup=True)]:
            self.assertIsNone(threaded_prompt(self.style,[dict(self.history[0],**attr)],judge))
        judge.assert_not_called()

    def test_judge_cannot_supply_new_content(self):
        from unittest.mock import patch
        with patch('image_tool._image_action',return_value=None):
            q='Adjust the haze across the horizon'
            self.assertIsNone(threaded_prompt(q,self.history,Mock(return_value='EDIT a different subject')))
            self.assertIn(self.scene,threaded_prompt(q,self.history,Mock(return_value='EDIT')))
