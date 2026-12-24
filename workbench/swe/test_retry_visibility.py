import unittest
from swe_agent import Workspace


class RetryTests(unittest.TestCase):
    def workspace(self, source):
        env = Workspace('calc.py', source, lambda candidate: candidate, lambda _: None)
        env.recover = True
        env.visible.add(1)
        return env

    def test_reconfirm_after_read(self):
        env = self.workspace('def scale(x):\n    return x-1\n')
        edit = dict(text='2|return x+1')
        self.assertIn('2|',env.execute(edit)[1])
        self.assertIsNone(env.result)
        self.assertEqual(env.execute(edit)[0], 'Submitted')

    def test_partial_range(self):
        env = self.workspace('x = 1\n\ny = 2\n')
        edit = dict(text='EDIT 1 3\nx = 2\n\ny = 3')
        self.assertIn('3|',env.execute(edit)[1])
        self.assertIsNone(env.result)
        self.assertEqual(env.execute(edit)[0], 'Submitted')

    def test_continuation_indent(self):
        env = self.workspace('def scale(x):\n    return x\n')
        env.read(1)
        self.assertEqual(env.execute(dict(text='EDIT 2 2\nif x is None:\n    return 0\nreturn x'))[0], 'Submitted')
        self.assertIn('        return 0',env.result)

    def test_no_op_rejected(self):
        env = self.workspace('x = 1\n')
        edit = dict(text='1|x = 1')
        self.assertIsNone(env.execute(edit)[0])
        self.assertIn('Repeated action',env.execute(edit)[1])
        self.assertEqual(env.execute(edit)[0],'Stalled')
        self.assertIsNone(env.result)

class AnchoredRetryTests(unittest.TestCase):
    def apply(self,source,reply,check=str):
        from anchored_retry import anchored_retry
        return anchored_retry(source,'change sign','a.py',1,len(source.splitlines()),check,
                              lambda *args:reply,'No change')

    def test_preserves_structure(self):
        self.assertEqual(self.apply('def f(t):\r\n    return t+1\r\n','OLD: return t+1\nNEW: return t-1'),
                         'def f(t):\r\n    return t-1\r\n')

    def test_rejects_ambiguous_missing_and_unchanged(self):
        for src in ['x=1\nx=1','x=3']:
            self.assertIsNone(self.apply(src,'OLD: x=1\nNEW: x=2'))
        self.assertIsNone(self.apply('x=1','OLD: x=1\nNEW: x=1'))

    def test_rejects_unbound_and_broken(self):
        for new in ['x=unknown','x=(']:
            with self.assertRaises((SyntaxError,ValueError)):
                self.apply('x=1','OLD: x=1\nNEW: '+new)

    def test_check_veto(self):
        with self.assertRaisesRegex(ValueError,'failed'):
            self.apply('x=1','OLD: x=1\nNEW: x=2',lambda _:self.reject())

    def reject(self):
        raise ValueError('failed')

class PreciseEdits(unittest.TestCase):
    def test_explicit_source_pair(self):
        from contrast_retry import checked_edit
        src='def count(items):\n    return len(items)-1\n'
        for reply in ['-    return len(items)-1\n+    return len(items)', 'OLD: return len(items)-1\nNEW: return len(items)', 'edit 2:2\nreturn len(items)', 'EDIT 2 2\n```python\nreturn len(items)\n```']:
            with self.subTest(reply=reply):
                self.assertEqual(checked_edit(reply,src,src.splitlines(True),'mod.py',1,2),src.replace('-1',''))
    def test_reject_ambiguity(self):
        from contrast_retry import checked_edit
        src='a = 2\nb = 3\na = 2\n'
        for reply in ['-a = 2\n+a = 3','-b = 3\n+b = 4\nExplanation','-b = 3\n+b = 3','EDIT 4:4\na = 9','-a = 7\n+a = 4']:
            with self.assertRaises(ValueError):
                checked_edit(reply,src,src.splitlines(True),'mod.py',1,3)

class CoordinateRecovery(unittest.TestCase):
    def test_only_visible_coordinates(self):
        from anchored_retry import anchored_retry
        src='def f(t):\n    return t+1\n'
        def run(reply):
            return anchored_retry(src,'change sign','mod.py',2,2,str,lambda *args:reply,'')
        self.assertEqual(run('EDIT 2 2\nreturn t-1'),src.replace('+1','-1'))
        with self.assertRaises(ValueError):run('EDIT 1 1\ndef g(t):')


class NumberedDiagnostics(unittest.TestCase):
    def test_reject_outside_and_preserve_scope(self):
        from anchored_retry import anchored_retry
        src="def adjust(x):\n    return x+1\n"
        def check(answer):
            return anchored_retry(src,"decrease","sample.py",2,2,str,
                                  lambda *args:answer,"",numbered=True)
        self.assertEqual(check("2|return x-1"),src.replace('+','-'))
        with self.assertRaises(ValueError):check('1|def update(x):')
        self.assertIsNone(check('2|return x-1\nmore'))
        self.assertIsNone(check('OUTSIDE'))

class BeyondFirstWindow(unittest.TestCase):
    def test_explicit_outside_advances_once(self):
        from anchored_retry import anchored_retry
        source=''.join(f'v{i} = {i}\n' for i in range(80))
        for replies,numbered in [(['OUTSIDE','61|v60 = 12'],True),
                                 (['OUTSIDE','OLD: v60 = 60\nNEW: v60 = 12'],False)]:
            trace={}
            def ask(instruction,view,budget):
                if len(replies)==1:self.assertIn('v60 = 60',view)
                return replies.pop(0)
            self.assertEqual(anchored_retry(source,'reduce','calc.py',1,80,str,ask,'',trace,numbered=numbered),
                             source.replace('v60 = 60','v60 = 12'))
            self.assertNotIn('anchor_rejection',trace)

    def test_no_retries_on_malformed_or_unbounded_walk(self):
        from anchored_retry import anchored_retry
        for reply,limit in [('OUTSIDE',2),('bad',1)]:
            calls=[]
            src='x = 0\n'*500
            def ask(*args):
                calls.append(1)
                return reply
            self.assertIsNone(anchored_retry(src,'check','calc.py',1,500,str,ask,''))
            self.assertEqual(len(calls),limit)
