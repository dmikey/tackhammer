import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import engine
from swe_agent import repair


class RepairTests(unittest.TestCase):
    def test_sequence_routing_and_fallback(self):
        from swe_agent import MediumPolicy
        from unittest.mock import MagicMock
        line = 'if data[0] == item:'
        expected = 'if data and data[0] == item:'
        with tempfile.TemporaryDirectory() as tmp, patch.object(engine, 'HOME', Path(tmp)), \
                patch.object(engine, 'resident') as load, patch.dict('sys.modules', {'run': MagicMock()}) as modules, \
                patch('telemetry.decode_monitor'):
            weights = Path(tmp)/'workbench/lora-sequence/adapter/adapters.safetensors'
            weights.parent.mkdir(parents=True)
            weights.touch()
            tok = MagicMock()
            load.return_value = (None, tok)
            modules['run'].generate.return_value = dict(ids=[1], prompt=1,ttft_ms=1,tps=1,seconds=1,peak=1,prefix_reused=0)
            for outputs, adapters in [
                (['empty',expected], ['intent','line-sequence']),
                (['empty','if wrong:',expected], ['intent','line-sequence','line']),
                (['copy'], ['intent']),
            ]:
                tok.decode.side_effect = outputs
                policy = MediumPolicy()
                result = policy.specialist_retry('empty',line,'Do not crash on empty data')
                self.assertEqual(result, expected if len(adapters)>1 else None)
                self.assertEqual([m['adapter'] for m in policy.metrics],adapters)

    def test_relative_numbered_block_requires_matching_indent(self):
        from swe_agent import Workspace, align_python_block
        original = 'def f(x):\n    if x:\n        return 1\n    return 0\n'
        for action in ('2|if x > 2:\n3|    return 3', '2: if x > 2:\n3:     return 3'):
            env = Workspace('calc.py',original,str,lambda _:None)
            env.recover=True
            env.read(1)
            self.assertEqual(env.execute(dict(text=action))[0], 'Submitted')
            self.assertEqual(env.result, 'def f(x):\n    if x > 2:\n        return 3\n    return 0\n')
        for body in ['if x:\nreturn 3','if x:\n        return 2','if x:\n\treturn 4']:
            self.assertEqual(align_python_block(original.splitlines(True),2,3,body),body)
        strings = 'value = """\n    left\n    right\n"""'.splitlines(True)
        self.assertEqual(align_python_block(strings,2,3,'c\nd'),'c\nd')

    def test_bare_visible_correction(self):
        from swe_agent import Workspace
        source = 'def valid(n):\n    return n > 0\n'
        env = Workspace('a.py', source, lambda s:s, lambda _:None)
        env.read(1)
        env.execute(dict(text='return n >= 0'))
        self.assertEqual(env.result, source.replace('>', '>='))
        self.assertEqual(env.execute(dict(text='2|return n >= 0'))[0], 'Stalled')

    def test_bare_correction_abstains(self):
        from swe_agent import Workspace
        for source in ('return x > 0\nreturn x < 0\n', 'return x > 0 # preserve\n',
                       'return x >= 0\nreturn x > 0\n', 'pass\n'*50+'return x > 0\n'):
            env = Workspace('a.py', source, self.fail, lambda _:None)
            env.read(1)
            for action in ('return x >= 0', 'return another(value)', 'Here is the fix'):
                env.execute(dict(text=action))
            self.assertNotIn('EDIT', env.calls)

    def test_retry_scope_is_owned_by_workspace(self):
        from swe_agent import Workspace
        env = Workspace('a.py', 'x = 1\ny = 2\n', self.fail, lambda _:None)
        env.read(1)
        env.execute(dict(text='1|x = 1'))
        self.assertEqual(env.retry_line, (1, 'x = 1'))
        env.execute(dict(text='READ 1'))
        self.assertIsNone(env.retry_line)
        env.execute(dict(text='2|y = ('))
        self.assertEqual(env.retry_line, (2,'y = 2'))
        env.execute(dict(text='EDIT 1 2\nx = (\ny = 3'))
        self.assertIsNone(env.retry_line)
        env.execute(dict(text='99|z = 4'))
        self.assertIsNone(env.retry_line)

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
            with patch('repair_advisor.advise', return_value=''), patch('swe_agent.LocalPolicy.__call__',reply), patch('tool_guest.manifest',return_value=path), \
                    patch('tool_guest.run',side_effect=[(1,'expected 3'),(0,'passed')]) as vm:
                result = engine.handle(request.copy())
                self.assertIn('patch',result)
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
            with patch('repair_advisor.advise', return_value=''), patch('swe_agent.LocalPolicy.__call__',return_value='invalid'), \
                    patch('engine.local_model',return_value=result), patch('tool_guest.run') as vm:
                reply = engine.handle(dict(operation='preview',mode='Automatic',root=str(root),
                                           relative='calc.py',instruction='Fix addition'))
                self.assertIn('patch',reply)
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

class StagingTests(unittest.TestCase):
    def test_find_then_combine_against_original_numbers(self):
        source = 'left = 0\n' + '# filler\n'*50 + 'right = 0\n'
        turns = iter(['STAGE 1 1\nx = 1\nleft = x', 'FIND right', '52|right = left'])
        checked = []
        def validate(candidate):
            checked.append(candidate)
            return candidate
        result,meta = repair('pair.py',source,'Fix both',1,validate,policy=lambda _:next(turns))
        self.assertEqual(checked,[source.replace('left = 0','x = 1\nleft = x').replace('right = 0','right = left')])
        self.assertEqual(result,checked[0])
        self.assertIn('STAGE',meta['actions'])

    def test_unseen_stage_and_overlaps_rejected(self):
        from swe_agent import Workspace
        w = Workspace('f.py','a=1\nb=2\nc=3\n', self.fail,lambda _:None)
        w.execute({'text':'STAGE 1 1\na=2'})
        self.assertFalse(w.staged)
        w.read(1)
        w.execute({'text':'STAGE 1 2\na=b=2'})
        self.assertIn('exact original',w.execute({'text':'EDIT 2 3\nc=4'})[1])

class GroupTests(unittest.TestCase):
    def test_review_entire_group_and_detect_drift(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for name in ('left.py','right.py'):
                (root/name).write_text('value = 0\n')
            (root/'test_values.py').write_text('from left import value\nassert value == 1\n')
            request=dict(operation='chat',mode='Automatic',permissions='Auto',root=str(root),
                         instruction='Fix both left.py and right.py to set value to 1')
            with patch('repair_advisor.advise', return_value=''), patch('swe_agent.LocalPolicy.__call__',return_value='1|value = 1'), \
                 patch('tool_guest.manifest',return_value=root/'left.py'), \
                 patch('tool_guest.run',return_value=(0,'passed')) as vm:
                reply=engine.handle(request)
                self.assertEqual(vm.call_count,1,reply)
                self.assertIs(vm.call_args.kwargs['network'],False)
            self.assertEqual(reply['patch'].count('diff --git'),2)
            apply=dict(root=str(root),instruction=reply['candidate'],relative=reply['source_path'],
                       source_hash=reply['source_hash'],reviewed_patch=reply['patch'])
            with self.assertRaises(ValueError):
                engine.apply_reviewed(dict(apply,reviewed_patch=''))
            (root/'right.py').write_text('value = 3\n')
            with self.assertRaises(ValueError):
                engine.apply_reviewed(apply)
            self.assertEqual((root/'left.py').read_text(),'value = 0\n')
            (root/'right.py').write_text('value = 0\n')
            engine.apply_reviewed(apply)
            for name in ('left.py','right.py'):
                self.assertEqual((root/name).read_text(),'value = 1\n')

class BoundaryRouting(unittest.TestCase):
    def test_compatible_languages_and_ambiguous_input(self):
        from code_specialist import scope
        for name in ('main.go','limits.ex','limits.exs'):
            query='Allow at least 20.'
            self.assertEqual(scope('age > 20',query,name)[2],'>=')
            for text in ('# age > 20','// age > 20','"age > 20"','not age > 20','age > 20 and tax > 20'):
                self.assertIsNone(scope(text,query,name))

class ImpulseLookupTests(unittest.TestCase):
    def test_latest_longest_suffix_with_bounded_history(self):
        import random
        from inference.lookup import Lookup
        rng=random.Random(17)
        for vocabulary in (3,37,4096):
            state=Lookup([])
            for token in [rng.randrange(vocabulary) for _ in range(300)]+[1]*70:
                state.extend([token])
                h=state.history
                matches=[i for i in range(1,len(h)) if h[i-1]==token][-32:]
                draft,features=state.propose()
                if not matches:
                    self.assertEqual((draft,features),([],None))
                    continue
                size,end=max((n,i) for i in matches for n in range(1,min(i,16)+1)
                             if h[i-n:i]==h[-n:])
                self.assertEqual(draft,h[end:end+7])
                self.assertEqual(features[:4],[size,len(draft),len(h)-end,len(matches)])


class ActionDecodingTests(unittest.TestCase):
    def test_action_headers_wait_for_payload(self):
        from inference.prompts import multiline_action
        for header in ('STAGE 2 3', ' EDIT 1 1', '```python'):
            self.assertTrue(multiline_action(header+'\n'))
        for action in ('READ 4', 'FIND ready', '4|return True'):
            self.assertFalse(multiline_action(action+'\n'))

class RepairFeedbackTests(unittest.TestCase):
    def test_retry_shows_original_and_diagnostic(self):
        from swe_agent import Workspace
        env = Workspace('calc.py', 'def calc(n):\n    return n\n', lambda s:s, lambda _:None)
        env.read(1)
        visible = env.visible.copy()
        status, text = env.execute({'text':'2|return n'})
        self.assertIsNone(status)
        self.assertIn('2|    return n',text)
        status, text = env.execute({'text':'2|return ('})
        self.assertIsNone(status)
        self.assertIn('Syntax failed at line',text)
        self.assertIn('Rejected code:',text)
        self.assertEqual(visible,env.visible)
        status, _ = env.execute({'text':'2: return n + 1'})
        self.assertEqual(status,'Submitted')
        self.assertEqual(env.result,'def calc(n):\n    return n + 1\n')

class SpecialistRetryTests(unittest.TestCase):
    def test_requires_matching_scope(self):
        from swe_agent import specialist_scope
        self.assertIsNone(specialist_scope('return list(xs)', 'Sort the output'))
        self.assertIsNone(specialist_scope('return list(xs)', 'Do not deduplicate values'))
        self.assertIsNone(specialist_scope('return list(xs)', 'Fix the total'))
        self.assertEqual(specialist_scope('yield row', 'Produce independent rows'), 'copy')

    def test_grouping_specialist_requires_preserved_expression(self):
        from swe_agent import specialist_scope, checked_statement
        line = 'return str(value)'
        self.assertEqual(specialist_scope(line, 'Add missing parentheses'), 'group')
        for task in ('Remove unnecessary parentheses', 'Do not add parentheses', 'Format currency'):
            self.assertIsNone(specialist_scope(line, task))
        self.assertTrue(checked_statement(line, 'return "(" + str(value) + ")"', 'group'))
        for candidate in ('return "(" + str(other) + ")"', 'return "(" + call() + ")"',
                          'return "[" + str(value) + "]"', 'return "(" + str(value) + ")"; call()'):
            self.assertFalse(checked_statement(line, candidate, 'group'))

    def test_rejects_unrelated_edits(self):
        from swe_agent import checked_statement as check
        self.assertTrue(check('yield row', 'yield row.copy()', 'copy'))
        self.assertFalse(check('yield row', 'yield other.copy()', 'copy'))
        self.assertTrue(check('return list(a)', 'return set(a)', 'set'))
        self.assertFalse(check('return list(a)', 'return set(b)', 'set'))
        self.assertFalse(check('return list(a)', 'return set(a); extra()', 'set'))
        self.assertTrue(check('if min(a) > b:', 'if sum(a) > b:', 'sum'))
        self.assertFalse(check('if min(a) > b:', 'if sum(a) >= b:', 'sum'))
        self.assertTrue(check('if a[0]:', 'if a and a[0]:', 'empty'))
        self.assertFalse(check('if a[0]:', 'if b and a[0]:', 'empty'))

class EditContinuityTests(unittest.TestCase):
    def test_pending_edits_survive_history_window(self):
        source = 'a = 0\nb = 0\nc = 0\n'
        replies = iter(['STAGE 1 1\na = 5','READ 2','READ 3','3|c = a'])
        transcript = []
        def policy(messages):
            transcript.append(messages)
            return next(replies)
        result,_ = repair('x.py',source,'Fix both',1,lambda s:s,policy=policy)
        self.assertIn('1-1: a = 5', transcript[-1][-1]['content'])
        self.assertEqual(result,'a = 5\nb = 0\nc = a\n')

    def test_mixed_endings_and_no_final_newline(self):
        from swe_agent import Workspace
        env = Workspace('a.py','x = 1\r\ny = 2\nz = 3',lambda s:s,lambda _:None)
        env.read(1)
        env.execute(dict(text='EDIT 1 3\r\nx = 4\r\ny = 2\r\nz = 5'))
        self.assertEqual(env.result,'x = 4\r\ny = 2\nz = 5')

    def test_automatic_dispatches_single_eligible_line(self):
        from swe_agent import LocalPolicy
        source='def stream():\n    yield record\n'
        with patch.object(LocalPolicy,'specialist_retry',return_value='yield record.copy()') as expert:
            result,_ = repair('a.py',source,'Fix mutable generator snapshots',1,lambda s:s,policy=LocalPolicy(small=True))
            self.assertEqual(expert.call_count,1)
            self.assertEqual(result,source.replace('yield record','yield record.copy()'))
