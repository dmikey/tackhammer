import unittest
from unittest.mock import patch

from image_tool import describe, image_prompt, styled


class ImageRequests(unittest.TestCase):
    def test_defaults_and_overrides(self):
        for text in ('Draw a tiny owl', 'Can you make me an image of a tiny owl?',
                     'Create a picture of a tiny owl', '/image tiny owl'):
            self.assertIn('animated illustration', styled(image_prompt(text)))
        for style in ('photorealistic', 'pixel art', 'watercolor', 'gouache', 'in my own style'):
            text = style + ' mountain'
            self.assertEqual(styled(text), text)
        with self.assertRaises(ValueError):
            image_prompt('/image')

    def test_no_unintended_generation(self):
        for text in ('Generate a Docker image', 'create an image viewer',
                     'Describe this picture', 'How do I draw a pony?',
                     'draw a comparison', 'create a project icon loader',
                     'Generate a Python script that saves a photo',
                     'make a text to image model', 'Do not draw a cat'):
            self.assertIsNone(image_prompt(text),text)

    def test_conflicting_tags(self):
        answer,tags = describe(dict(tags=['cat','artist name','grass'],labels=['fox']), 'red fox')
        self.assertIn('fox',answer)
        self.assertIn('grass',tags)
        self.assertNotIn('cat',answer)
        self.assertNotIn('artist name',answer)
        self.assertFalse(describe(dict(tags=[],labels=[]),'city')[1])

    @patch('agent_review.review',return_value=True)
    def test_local_route_releases_model_first(self,review):
        import engine
        calls = []
        with patch.object(engine,'release_model',side_effect=lambda:calls.append('release')), \
             patch('image_tool.generate',side_effect=lambda p,progress:calls.append(p) or {'answer':'image','generated_png':'fixture','image_seed':1,'inspection_complete':True}):
            result = engine.handle(dict(operation='chat',instruction='Draw an owl',mode='Automatic',
                                        network_allowed=False,root=''))
        self.assertEqual(result['answer'],'image')
        self.assertEqual(calls,['release','an owl'])

    def test_rendered_summary(self):
        text,_ = describe({'tags':['ocean','painting'],'labels':['lighthouse']},'painting of a lighthouse')
        self.assertEqual(text,'A lighthouse with the ocean.')
        self.assertIn('sketch',styled(image_prompt('Sketch a bird')))
        self.assertEqual(styled('a fox in watercolor'),'a fox in watercolor')

    @patch('agent_review.review',return_value=True)
    def test_render_thread(self,review):
        import engine
        from image_tool import threaded_prompt
        from vectors import encoder
        if encoder() is None:
            self.skipTest('Requires local semantic weights')
        history = [dict(user='Draw a cat',image_prompt='a cat',assistant='A pet.')]
        request = dict(operation='chat',instruction='Can you make it a cartoon?',history=history,
                       mode='Automatic',network_allowed=False,root='')
        with patch.object(engine,'release_model'), patch('image_tool.generate',return_value={'answer':'Ready','generated_png':'fixture','image_seed':1,'inspection_complete':True}) as render:
            result = engine.handle(request)
            self.assertEqual(render.call_args.args[0], 'a cartoon, a cat')
            self.assertEqual(result['image_prompt'],'a cartoon, a cat')
        history.extend([dict(user=request['instruction'],assistant='An idea'),
                        dict(user='Like a Sunday comic',assistant='Description')])
        prompt = threaded_prompt('Make it',history)
        for word in ('cat','cartoon','Sunday comic'):
            self.assertIn(word,prompt)
        for text in ('What breed is it?', 'Describe it', 'Write a script', 'Make it faster', 'Make a game', 'Make a plan',
                     'Do not render it','Explain this', 'Where is it?'):
            self.assertIsNone(threaded_prompt(text,history),text)
        self.assertIsNone(threaded_prompt('Make it',[]))
        self.assertIsNone(threaded_prompt('Make it',history+[dict(user='What time is it?')]))
        self.assertEqual(threaded_prompt('Draw a mountain',history),'a mountain')


class ImageSessionTests(unittest.TestCase):
    def test_worker_reuse_and_error_recovery(self):
        from image_tool import _ImageSession
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import sys
        with TemporaryDirectory() as temp:
            worker = Path(temp)/'worker'
            worker.write_text(f'#!{sys.executable}\n'+"""
import json, sys
from pathlib import Path
assert sys.argv[3] == '--serve'
for line in sys.stdin:
    seed = json.loads(line)['seed']
    if seed < 0:
        print('Error: bad input', flush=True)
        break
    Path(sys.argv[2]).write_bytes(bytes([seed]))
    print(json.dumps({'settings':['Euler A']}), flush=True)
""")
            worker.chmod(0o700)
            session = _ImageSession()
            self.addCleanup(session.close)
            def draw(seed):
                return session.render(worker,Path(temp),dict(seed=seed),lambda _:None)
            self.assertEqual(draw(1),(bytes([1]),{'settings':['Euler A']}))
            child = session.child
            self.assertEqual(draw(2)[0],bytes([2]))
            self.assertIs(child,session.child)
            self.assertFalse(session.output.exists())
            with self.assertRaisesRegex(ValueError,'bad input'):
                draw(-1)
            self.assertIsNotNone(child.poll())
            self.assertEqual(draw(3)[0],bytes([3]))
            session.close()
            self.assertIsNone(session.child)

    def test_retry_native_abort_once_same_seed(self):
        import image_tool as tool
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'Unet.mlmodelc').mkdir()
            with patch.object(tool,'encode',return_value=[]), patch.object(tool._session,'render',side_effect=tool._RendererAbort) as render:
                with self.assertRaisesRegex(ValueError,'stopped twice'):
                    tool.generate('a tree',lambda _:None,worker=Path(__file__),root=root,seed=42)
                self.assertEqual(render.call_count,2)
                self.assertEqual([call.args[2]['seed'] for call in render.call_args_list],[42,42])
