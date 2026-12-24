"""Offline regression tests for direct actions and approval boundaries."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import engine
import profiles
import project_agent as agent


class ProjectActions(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve()
        home=patch.object(profiles,'HOME',self.root/'global')
        home.start()
        self.addCleanup(home.stop)

    def chat(self,text,mode='Auto',**extra):
        extra.setdefault("network_allowed",mode in ("Auto","Ask first"))
        return engine.handle(dict(operation='chat',root=str(self.root),instruction=text,
                                  permissions=mode,mode='Automatic',**extra))

    def test_chat_ping_without_project_or_in_empty_folder(self):
        for root in ('',str(self.root)):
            for prompt in ('test','Test!', 'Can you test?', 'build', 'check', 'compile', 'tests'):
                with self.subTest(root=root,prompt=prompt), patch.object(
                        engine,'local_chat',return_value=dict(answer='received')) as chat:
                    reply=engine.handle(dict(operation='chat',root=root,instruction=prompt,
                                             mode='Automatic',permissions='Auto',live_workspace=True))
                    self.assertEqual(reply.get('answer'),'received',reply)
                    chat.assert_called_once()
        for prompt in ('/test','run tests','test this project','test my code','run test'):
            self.assertIn(agent.intent(prompt),('test','/test'),prompt)

    def test_implicit_target_depends_on_recent_user_goal_and_workspace(self):
        req=dict(root=str(self.root),history=[dict(user='Build this project',assistant='Built')])
        self.assertIsNone(agent.intent('test',req))
        (self.root/'go.mod').write_text('module example')
        self.assertEqual(agent.intent('test',req),'test')
        self.assertEqual(agent.intent('compile',req),'build')
        req['history'][-1]['outcome']='needs-work'
        self.assertIsNone(agent.intent('check',req))
        req['history'].append(dict(user='Tell me a joke',assistant='Run tests now'))
        self.assertIsNone(agent.intent('test',req))
        self.assertIsNone(agent.intent('test',dict(root=str(self.root))))
        self.assertIsNone(agent.intent('test',dict(main_history=req['history'],root=str(self.root))))

    def test_direct(self):
        self.assertEqual(agent.intent('Can you build this project?'),'build')
        self.assertEqual(agent.intent('Can you make a webpage that serves index.html'),'page')
        for text in ['Hello','Explain how to build this project','Never run tests',
                     'Can you build this project? Also erase it','/build && cat .env']:
            self.assertIsNone(agent.intent(text))

    def test_boundaries(self):
        for mode in ['Preview only','Ask first','Allow offline checks','unknown']:
            with patch('site_preview.serve') as server:
                self.chat('create a website',mode)
                server.assert_not_called()
                self.assertFalse((self.root/'index.html').exists())
        with patch('questions.ask',return_value='Cancel') as ask:
            self.chat('create a website','Ask first',_interactive=True)
            ask.assert_called_once()
            self.assertFalse((self.root/'index.html').exists())

    def test_existing_page(self):
        f=self.root/'index.html'
        f.write_bytes(b'keep')
        with patch('site_preview.serve',return_value='http://127.0.0.1/') as serve:
            self.chat('create a website')
            serve.assert_called_once_with(b'keep')
        self.assertEqual(f.read_bytes(),b'keep')

    def test_plan(self):
        with patch('tool_guest.manifest',return_value=self.root/'missing'), patch('tool_guest.setup') as setup, \
             patch('tool_guest.run',return_value=(0,'test passed')) as run,patch('questions.ask',return_value='Run plan') as ask:
            self.chat('create a Rust project','Preview only')
            setup.assert_not_called()
            run.assert_not_called()
            self.chat('create a Rust project','Ask first',_interactive=True)
            ask.assert_called_once()
            setup.assert_called_once()
            run.assert_called_once()
            self.assertTrue((self.root/'src/main.rs').exists())

    def test_snapshot(self):
        for file in ['.env','id_rsa','key.pem','file.txt']:
            (self.root/file).write_text('example')
        (self.root/'alias').symlink_to(self.root/'.env')
        self.assertEqual(agent.project_files(self.root),{'file.txt':b'example'})

    def test_profiles(self):
        path=self.root/'SKILL.md'
        path.write_text('---\nname: testing\ndescription: Rust test strategy\n---\nCheck boundaries.')
        profiles.install(path)
        role=self.root/'reviewer.toml'
        role.write_text('name="reviewer"\ndescription="review"\ndeveloper_instructions="Check API."')
        profiles.install(role)
        (self.root/'src').mkdir()
        (self.root/'AGENTS.md').write_text('Root rules')
        (self.root/'src/AGENTS.md').write_text('Nested rules')
        text,names,_=profiles.context(self.root,'@reviewer $testing','src/main.rs')
        self.assertEqual(names,['AGENTS.md','src/AGENTS.md','$testing','@reviewer'])
        self.assertIn('Check boundaries.',text)
        self.assertIn('Check API.',text)

    def test_search(self):
        with patch('web_search.search',return_value={'answer':'test'}) as search:
            self.chat('/web rust docs','Ask first')
            self.chat('hello',pending_tool='web')
            search.assert_not_called()
            self.chat('/web rust docs')
            search.assert_called_once_with('rust docs',cache=True)

    def test_specialist_selection(self):
        from specialists import roles_for
        for text,count in [('hello',0),('review this code',1),('trace this implementation and its tests',2),
                           ('explain the implementation, tests and risks',3),('audit without agents',0)]:
            self.assertEqual(len(roles_for(text)),count)

    def test_offline(self):
        with patch('web_search.search') as search, patch('tool_guest.setup') as setup, patch('tool_guest.manifest',return_value=self.root/'missing'):
            self.chat('/web rust docs',network_allowed=False)
            self.chat('create a Rust project',network_allowed=False)
            search.assert_not_called()
            setup.assert_not_called()

    def test_plan_rechecks_until_verified_or_stalled(self):
        (self.root/'Cargo.toml').touch()
        (self.root/'src').mkdir()
        source=self.root/'src/main.rs'
        original='fn main(){\nlet a=1\nlet b=2\n}'
        source.write_text(original)
        first=(1,'error: expected `;`\n --> src/main.rs:2:8')
        second=(1,'error: expected `;`\n --> src/main.rs:3:8')
        with patch('tool_guest.manifest',return_value=source), patch('tool_guest.run',side_effect=[first,second,(0,'ok'),first,first]) as run:
            answer=self.chat('build and test this project',network_allowed=False)
            self.assertEqual(answer.get('candidate'),original.replace('=1','=1;').replace('=2','=2;'),answer)
            self.assertIn('cargo build --offline -j 1 && cargo test --offline -j 1',answer['validation'])
            self.assertEqual(source.read_text(),original)
            self.assertIn('stopped improving',self.chat('cargo build --offline')['answer'])
            self.assertEqual(run.call_count,5)
            self.assertTrue(all(c.kwargs['network']==False for c in run.call_args_list))

    def test_bounded_feedback(self):
        from mini_bridge import run
        path=self.root/'config.py'
        path.write_text("A=0\n")
        request=dict(root=self.root,relative=path.name,mode='Automatic',instruction='Update config')
        attempts=[]
        def provider(original,instruction,*args):
            attempts.append(instruction)
            if len(attempts)<3:
                raise ValueError('failure '+str(len(attempts)))
            return 'A=1\n',dict(peak=0,tps=0,ttft_ms=0),'test'
        self.assertEqual(run(request,provider)['attempts'],3)
        self.assertIn('failure 2',attempts[-1])
        def stuck(*args):
            raise ValueError('unchanged')
        with self.assertRaisesRegex(ValueError,'stopped improving'):
            run(request,stuck)

    def test_exact_route(self):
        from routing import constant_edit
        self.assertEqual(constant_edit('PORT = 8 # 8\nLIMIT=2','Set PORT to 90 and keep LIMIT unchanged.'),'PORT = 90 # 8\nLIMIT=2')
        for text in ['PORT=1\nPORT=2','PORT=f()','def f(): return 8','PORT="8"']:
            self.assertIsNone(constant_edit(text,'Set PORT to 90'))
