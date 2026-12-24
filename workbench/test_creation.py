from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import engine
import project_creation as pc
import project_agent as agent


class CreationTests(TestCase):
    prompt='Can you write me a nodejs application that serves hello world?'

    def test_plan(self):
        for language in set(pc.LANGUAGES.values()) | {'Lua','Zig','Scala','PHP'}:
            with self.subTest(language=language):
                plan=pc.plan(f'Create a small utility in {language} that sorts numbers')
                self.assertEqual(plan.language,language.lower())
                self.assertIsNone(plan.response)
        for text in ['Explain how to build a server in Go','test','Modify my Python app',
                     'Write a tutorial about a Node.js server','Create a Go or Rust server',
                     'Please do not make a Node server','Create a file named server.js']:
            self.assertIsNone(pc.plan(text))
        for text in ['Make a Python server that serves files','Build a Go server that returns JSON',
                     'Write a Node.js app that serves hello and stores a counter',
                     'Create a Rust API that returns the time']:
            self.assertIsNone(pc.plan(text).response)
        self.assertEqual(pc.plan(self.prompt).response,'hello world')
        plan=pc.plan('Build an HTTP server in Go that returns "Hi!" on port 4545')
        self.assertEqual((plan.response,plan.port),('Hi!',4545))

    def test_engine(self):
        with TemporaryDirectory() as root, patch('tool_guest.manifest',return_value=Path(__file__)), patch('vm_preview.start',return_value=None) as start:
            req=dict(operation='chat',mode='Automatic',instruction=self.prompt,root=root,network_allowed=False)
            for mode in ('Preview only','Ask first'):
                engine.handle(dict(req,permissions=mode))
                self.assertFalse(list(Path(root).iterdir()))
            start.assert_not_called()
            start.side_effect=ValueError('mismatch')
            self.assertFalse(engine.handle(dict(req,permissions='Auto'))['verified'])
            self.assertFalse(list(Path(root).iterdir()))
            start.side_effect=None
            reply=engine.handle(dict(req,permissions='Auto'))
            self.assertTrue(reply.get('verified'),reply)
            self.assertEqual(start.call_args.kwargs,dict(expected_body=b'hello world',expose=False))
            source=Path(root)/'index.js'
            source.write_text('existing')
            engine.handle(dict(req,permissions='Auto'))
            self.assertEqual(source.read_text(),'existing')
            self.assertEqual(start.call_count,2)

    def test_general(self):
        with TemporaryDirectory() as root, patch('engine.local_model',return_value=('print("Hi")\n',dict(peak=0,tps=0,ttft_ms=0),'local')) as model:
            req=dict(operation='chat',mode='Automatic',instruction='Create a Swift utility that greets me',root=root,permissions='Auto')
            reply=engine.handle(req)
            self.assertEqual(reply.get('created'),['main.swift'],reply)
            self.assertFalse(reply['verified'])
            self.assertIn('greets me',model.call_args.args[1])

    def test_open_language(self):
        import plan_review
        req=dict(mode='Automatic',instruction='Build a numerical utility in Fortran')
        self.assertEqual(pc.plan(req['instruction']).language,'fortran')
        for reply,expected in [('f90','f90'),('NONE',None),('../x',None),('command',None),('py; run',None)]:
            with plan_review.turn(req,lambda *_:reply,lambda *_:None):
                self.assertEqual(plan_review.source_extension('fortran'),expected)

    def test_layout_and_retry(self):
        from plan_review import turn,module_plan
        req=dict(mode='Automatic',instruction='Build a Python app that calculates tax')
        with turn(req,lambda *_:'{"../unsafe":"write"}',lambda *_:None):
            self.assertEqual(module_plan('python','main.py'),{})
        with TemporaryDirectory() as root, patch('plan_review.module_plan',return_value={'tax.py':'def tax(amount)'}), \
                patch('engineering.draft_file',side_effect=['def tax(amount): return amount * .1','bad','from tax import tax\nprint(tax(20))']) as draft, \
                patch('tool_guest.manifest',return_value=Path(__file__)), \
                patch('tool_guest.run',side_effect=[(1,'main.py failed'),(0,'')]):
            reply=agent.run(dict(req,root=root,permissions='Auto'),lambda *_:None,None,None,lambda:None)
            self.assertIn('def tax',draft.call_args_list[1].args[2])
            self.assertIn('main.py failed',draft.call_args.args[2])
            self.assertEqual((Path(root)/'main.py').read_text(),'from tax import tax\nprint(tax(20))')
            self.assertFalse(reply['verified'])

    def test_owned_preview_only(self):
        self.assertEqual(agent.intent('Restart the server on port 3200'),'server')
        self.assertEqual(agent.intent('Stop the server'),'/stop-preview')
        self.assertIsNone(agent.intent('Stop the server on the remote host'))
