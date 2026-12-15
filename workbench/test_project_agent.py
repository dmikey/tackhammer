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
        return engine.handle(dict(operation='chat',root=str(self.root),instruction=text,
                                  permissions=mode,mode='Automatic',**extra))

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
            search.assert_called_once_with('rust docs')

    def test_specialist_selection(self):
        from specialists import roles_for
        for text,count in [('hello',0),('review this code',1),('trace this implementation and its tests',2),
                           ('explain the implementation, tests and risks',3),('audit without agents',0)]:
            self.assertEqual(len(roles_for(text)),count)
