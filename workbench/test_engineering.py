import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess

import engine


class Engineering(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        subprocess.run(['git','init','-q',str(self.root)], check=True)

    def chat(self,text,mode='Auto'):
        with patch('engine.local_chat',side_effect=AssertionError('Fell through to chat')):
            return engine.handle(dict(operation='chat',root=str(self.root),mode='Automatic',
                                      instruction=text,permissions=mode,network_allowed=False))

    def test_greeting_does_not_resume_old_work(self):
        with patch('engine.local_chat',side_effect=AssertionError('Loaded the model')), \
                patch('tool_guest.run',side_effect=AssertionError('Ran a command')):
            reply = engine.handle(dict(operation='chat', root=str(self.root), mode='Automatic',
                                       instruction='Hello test', permissions='Auto', network_allowed=False,
                                       history=[dict(user='Create a Node.js app',assistant='Created it.')]))
            self.assertEqual(reply['route'],'Tackhammer')
            self.assertNotIn('Node',reply['answer'])
            self.assertFalse(reply.get('created'))
            self.assertIsNone(engine.discover_tool(dict(instruction='Hello test the parser')))

    def test_web_project(self):
        prompt = 'create me a tanstack app, that says hello world, and show me in the browser'
        with patch('tool_guest.manifest',return_value=self.root/'missing'):
            self.chat(prompt,'Preview only')
            self.assertFalse((self.root/'index.html').exists())
            result = self.chat(prompt)
            self.assertIn('app.js',result['created'])
            self.assertIn('hello world',(self.root/'app.js').read_text())
            self.assertIn('app.js',self.chat('Run git status')['answer'])
            self.assertIn('left intact',self.chat(prompt)['answer'])

    def test_private_session(self):
        session = "93C23E43-E665-45C2-9573-BD15F87148F4"
        folder = self.root/'Library/Application Support/Tackhammer/Sandboxes'/session
        with patch('pathlib.Path.home',return_value=self.root), patch('tool_guest.manifest',return_value=self.root/'missing'):
            def start(policy, sid=session):
                return engine.handle(dict(operation='chat',root='',mode='Automatic',session_id=sid,
                    instruction='Create a React app',permissions=policy,network_allowed=False))
            start('Preview only')
            self.assertFalse(folder.exists())
            self.assertTrue(start('Auto','../escape')['need_project'])
            self.assertIn('app.js',start('Auto')['created'])
            self.assertTrue((folder/'.git').is_dir())
            self.assertIn('left intact',start('Auto')['answer'])

    def test_specialist_format(self):
        from specialist_output import decoded
        self.assertEqual(decoded('<think>\n\n</think>\n\nstatus'),'status')
        self.assertNotEqual(decoded('<think>explain</think>status'),'status')

    def test_edit(self):
        path = self.root/'config.py'
        path.write_text('LIMIT = 4\n')
        with patch('engine.local_model',return_value=('LIMIT = 8\n',dict(peak=0,tps=0,ttft_ms=0),'test')):
            result = self.chat('Set LIMIT to 8 in config.py')
        self.assertIn('+LIMIT = 8', result['patch'])
        self.assertEqual(result['attempts'],1)
        self.assertEqual(path.read_text(),'LIMIT = 4\n')

    def test_create(self):
        with patch('engine.local_model',return_value=('print(123)\n',dict(peak=0,tps=0,ttft_ms=0),'test')):
            self.chat('Write example.py to print 123','Preview only')
            self.assertFalse((self.root/'example.py').exists())
            self.chat('Write example.py to print 123')
        self.assertEqual((self.root/'example.py').read_text(),'print(123)\n')
