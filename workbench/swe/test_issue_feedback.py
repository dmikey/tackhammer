import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from issue_feedback import checked_patch, example

ISSUE = 'Wrong answer\n```python\nfrom calc import add\nassert add(2,3)==5\n```'


class Feedback(unittest.TestCase):
    def test_reject_then_accept(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = root/'calc.py'
            path.write_bytes(b'original\r\n')
            events = []
            def run(root, code):
                self.assertIn('assert add',code)
                return 'passed' if path.read_text()=='right' else 'assertion failed'
            check = checked_patch(root, 'calc.py', ISSUE, lambda x:x, events, run)
            with self.assertRaisesRegex(ValueError,'example still fails'):
                check('wrong')
            self.assertEqual(path.read_bytes(),b'original\r\n')
            self.assertEqual(check('right'),'right')
            self.assertEqual(path.read_bytes(),b'original\r\n')
            self.assertEqual(events,['assertion failed','assertion failed','passed'])

    def test_console_requires_explicit_assertion(self):
        issue='>>> from calc import add\n>>> add(1,2)\n-1'
        self.assertIsNone(example(issue))
        self.assertEqual(example(issue+'\n>>> assert add(1,2)==3'),
                         'from calc import add\nadd(1,2)\nassert add(1,2)==3')

    def test_skip_nonreproduction(self):
        self.assertIsNone(example('assert x'))
        self.assertIsNone(example(ISSUE.replace('assert ', '')))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root/'calc.py').touch()
            events = []
            check = checked_patch(root,'calc.py',ISSUE,str,events,lambda *_:'ModuleNotFoundError')
            self.assertEqual(check('x'),'x')
            self.assertEqual(events,['ModuleNotFoundError'])

    def test_guarded_replan(self):
        from swe_agent import Workspace
        env = Workspace('mod.py','a = 1\nb = 2\n',str,lambda _:None)
        env.recover = True
        env.read(1)
        for _ in range(2):
            self.assertIsNone(env.execute(dict(text='1|a = 1'))[0])
        self.assertEqual(env.calls.count('REPLAN'),1)
        self.assertEqual(env.execute(dict(text='1|a = 1'))[0],'Stalled')
        self.assertEqual(env.execute(dict(text='EDIT 2 2\n    b = 3'))[0],'Submitted')

    def test_specialist_requires_source_and_intent(self):
        from swe_agent import retry_operation
        with patch('engine.resident') as load:
            self.assertFalse(retry_operation('Sort values',[(1,'return count')],[]))
            load.assert_not_called()

    def test_medium_replans_without_factory_when_no_alternate(self):
        import agent_replay
        def rank(root,issue,evidence):
            evidence.update(confidence=.6)
            return 'calc.py',1,3
        def edit(path, source, task, first, check, policy, **kw):
            self.assertTrue(policy.experimental_recovery)
            self.assertTrue(policy.allow_replan)
            return None,dict(status='Stalled', attempts=2, failure='No change', inference=[], actions=['READ'], seconds=1)
        with tempfile.TemporaryDirectory() as tmp, patch.object(agent_replay,'ranked',rank), \
                patch.object(agent_replay,'reproduce',return_value=None), patch('swe_agent.repair',edit), patch('recovery.recover',return_value=None) as retry:
            root=Path(tmp).resolve()
            (root/'calc.py').write_text('def update(x):\n    return x-1\n')
            _,meta=agent_replay.propose(root,'Fix the incorrect increment','mini-SWE-agent',None,medium=True)
            retry.assert_called_once()
            self.assertEqual(meta['status'],'Stalled')

    def test_stall_reserves_alternate_region(self):
        import agent_replay
        def rank(root,issue,evidence):
            evidence.update(confidence=.6,alternate=['other.py',1,2,.7])
            return 'start.py',1,2
        seen=[]
        def edit(path, source, task, first, check, policy, **kw):
            seen.append(path)
            self.assertFalse(policy.allow_replan)
            done=len(seen)==2
            result=check(source.replace('x-1','x+1')) if done else None
            return result,dict(status='Submitted' if done else 'Stalled',attempts=2,
                               failure='' if done else 'No change',inference=[],actions=['READ'],seconds=1)
        with tempfile.TemporaryDirectory() as tmp, patch.object(agent_replay,'ranked',rank), \
                patch.object(agent_replay,'reproduce',return_value=None), patch('swe_agent.repair',edit):
            root=Path(tmp).resolve()
            (root/'start.py').write_text('def enter(x):\n    return x\n')
            (root/'other.py').write_text('def update(x):\n    return x-1\n')
            diff,meta=agent_replay.propose(root,'Fix the incorrect increment','mini-SWE-agent',None,medium=True)
            self.assertEqual(seen,['start.py','other.py'])
            self.assertEqual(meta['attempts'],4)
            self.assertIn('b/other.py',diff)
