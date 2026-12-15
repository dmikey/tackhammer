import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import engine
from project_agent import diagnostic, intent


class ConsoleProjects(unittest.TestCase):
    prompt = 'Create a nodeJS app that says hello world'

    def chat(self, root, prompt, policy='Auto'):
        with patch('engine.local_chat', side_effect=AssertionError('Unexpected chat')):
            return engine.handle(dict(operation='chat', root=str(root), mode='Automatic',
                                      network_allowed=False, instruction=prompt, permissions=policy))

    def test_roundtrip(self):
        for runtime, manifest in [('nodeJS','package.json'), ('python','pyproject.toml'),
                                  ('rust','Cargo.toml'), ('golang','go.mod'), ('elixir','mix.exs')]:
            with self.subTest(runtime=runtime), tempfile.TemporaryDirectory() as root, \
                    patch('tool_guest.manifest',return_value=Path(__file__)), \
                    patch('tool_guest.run',return_value=(0,'hello world')) as run:
                prompt = self.prompt.replace('nodeJS',runtime)
                result = self.chat(root,prompt)
                self.assertTrue(result['verified'],result)
                self.assertTrue((Path(root)/manifest).is_file())
                self.assertEqual(run.call_args.args[1],'console')
                self.assertFalse(run.call_args.kwargs['network'])
                self.assertTrue(self.chat(root,'Run it')['verified'])
                self.assertEqual(run.call_args.args[1],'run')
                self.assertIn('intact',self.chat(root,prompt)['answer'])
                self.assertEqual(run.call_count,2)

    def test_no_write(self):
        with tempfile.TemporaryDirectory() as root, patch('tool_guest.manifest',return_value=Path(__file__)), \
                patch('tool_guest.run',return_value=(0,'wrong answer')) as run:
            for mode in ['Preview only','Ask first']:
                self.chat(root,self.prompt,mode)
            run.assert_not_called()
            self.assertFalse(self.chat(root,self.prompt)['verified'])
            self.assertFalse(list(Path(root).iterdir()))
        for question in ['How do I make a Node.js app?', 'Do not create a Go project',
                         'Explain a Python app', 'Build this project and erase it']:
            self.assertIsNone(intent(question))

    def test_diagnostics(self):
        for language,log,name in [('go','./main.go:7:2: syntax error','main.go'),
                                  ('python','File "/project/main.py", line 7','main.py'),
                                  ('javascript','/project/index.js:7','index.js'),
                                  ('elixir','lib/console.ex:7:1','lib/console.ex')]:
            self.assertEqual(diagnostic(language,log,{name:b''}),(name,7))
            self.assertIsNone(diagnostic(language,log,{}))
        self.assertIsNone(diagnostic('go','./main_test.go:7:2:',{'main_test.go':b''}))
