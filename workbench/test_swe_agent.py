import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import engine
from swe_agent import repair


class RepairTests(unittest.TestCase):
    def test_read_feedback_and_retry(self):
        source = 'x = 1\n'*60
        turns = iter(['READ 60','60|x = (','60|x = 2'])
        history = []
        def policy(messages):
            history.append(messages)
            return next(turns)
        result, meta = repair('a.py',source,'Fix x',1,lambda s:s,policy=policy)
        self.assertTrue(result.endswith('x = 2\n'))
        self.assertIn('60|x',history[1][-1]['content'])
        self.assertIn('Retry',history[2][-1]['content'])
        self.assertEqual(meta['status'],'Submitted')
        self.assertIsNone(engine.prompt_prefix.prefix.cache)

    def test_out_of_view_and_repeat(self):
        result, meta = repair('x.py','a=1\n'*80,'Fix',1,self.fail,policy=lambda _: '79|x = 2')
        self.assertIsNone(result)
        self.assertEqual(meta['status'],'Stalled')
        self.assertNotIn('CHECK',meta['actions'])

    def test_chat_tests_retry_and_review(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            path = root/'calc.py'
            path.write_text('def add(a,b):\n    return a-b\n')
            (root/'test_calc.py').write_text('from calc import add\nassert add(1,2)==3\n')
            request = dict(operation='chat',mode='Automatic',root=str(root),permissions='Auto',
                           instruction='Fix the add function in calc.py')
            def reply(policy, messages):
                policy.metrics.append(dict(peak=0,tps=0,ttft_ms=0))
                if len(messages)==2:
                    return '2|return a*b'
                self.assertIn('expected 3',messages[-1]['content'])
                return '2|return a+b'
            with patch('swe_agent.LocalPolicy.__call__',reply), patch('tool_guest.manifest',return_value=path), \
                    patch('tool_guest.run',side_effect=[(1,'expected 3'),(0,'passed')]) as vm:
                result = engine.handle(request.copy())
                self.assertIn('+    return a+b',result['patch'])
                self.assertEqual(result['attempts'],2)
                self.assertEqual(vm.call_count,2)
                self.assertTrue(all(call.kwargs['network'] is False for call in vm.call_args_list))
                self.assertIn('a-b',path.read_text())
                for mode in ('Ask first','Preview only'):
                    result = engine.handle(dict(request,permissions=mode))
                    self.assertIn('not run',result['answer'])
                self.assertEqual(vm.call_count,2)

    def test_cannot_replace_unseen_lines(self):
        source = 'def f():\n    """hidden"""\n    return 1\n'
        result, meta = repair('a.py',source,'fix',1,self.fail,policy=lambda _: 'EDIT 1 3\npass')
        self.assertIsNone(result)
        self.assertIn('READ',meta['failure'])

    def test_preview_and_short_file_recovery(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            path = root/'calc.py'
            path.write_text('def add(a,b):\n    return a-b\n')
            result = ('def add(a,b):\n    return a+b\n',dict(peak=0,tps=0,ttft_ms=0),'fallback')
            with patch('swe_agent.LocalPolicy.__call__',return_value='invalid'), \
                    patch('engine.local_model',return_value=result), patch('tool_guest.run') as vm:
                reply = engine.handle(dict(operation='preview',mode='Automatic',root=str(root),
                                           relative='calc.py',instruction='Fix addition'))
                self.assertIn('+    return a+b',reply['patch'])
                self.assertEqual(reply['attempts'],3)
                vm.assert_not_called()
                self.assertIn('a-b',path.read_text())

    def test_marked_hunk(self):
        source = 'def f(x):\n    y = x\n    y += 1\n    return y\n'
        issue = 'Replace the increment\n```python\ndef f(x):\n    y = x\n    y += 2 # changed\n    return y\n```'
        value, meta = repair('a.py',source,issue,1,lambda s:s,policy=self.fail)
        self.assertEqual(value,source.replace('1','2'))
        self.assertEqual(meta['actions'],['READ','EDIT','CHECK'])


class WorkspaceReadTests(unittest.TestCase):
    def test_plain_read_avoids_syntax_tree(self):
        from swe_agent import Workspace
        env=Workspace('a.py','"""docs"""\nx = 1\n',lambda s:s,lambda _:None)
        self.assertIn('docs',env.read(1))
        self.assertIsNone(env.ignored)
        self.assertEqual(env.read(1,compact=True),'2|x = 1')
