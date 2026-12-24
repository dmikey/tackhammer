from unittest import TestCase
from swe_agent import Workspace, dependency_hint

class Recovery(TestCase):
    def test_visible_and_unseen_dependencies(self):
        code = 'def f(x):\n    fee=x*2\n    def g():\n        fee=3\n    return fee\n'
        self.assertIn('2|    fee=x*2', dependency_hint(code,5,{2,5}))
        self.assertNotIn('fee=3',dependency_hint(code,5,{2,4,5}))
        self.assertIn('READ 2',dependency_hint(code,5,{5}))
        self.assertFalse(dependency_hint(code,2,{1,2}))

    def test_noop_feedback_then_verified_change(self):
        source='def calc(x):\n    cost=x*2\n    return cost\n'
        checked=[]
        env=Workspace('p.py',source,checked.append,lambda _:None)
        env.recover=True
        env.read(1)
        for _ in range(2):
            status,feedback=env.execute({'text':'3|return cost'})
        self.assertIsNone(status)
        self.assertIn('2|    cost=x*2',feedback)
        self.assertFalse(checked)
        status,_=env.execute({'text':'EDIT 2\n```python\ncost=x*3\n```'})
        self.assertEqual(status,'Submitted')
        self.assertEqual(checked,[source.replace('*2','*3')])

    def test_incomplete_fence_cannot_submit(self):
        env=Workspace('p.py','x = 1\n',self.fail,lambda _:None)
        env.recover=True
        env.read(1)
        env.execute({'text':'EDIT 1\n```python\nx=2'})

    def test_first_retry_gets_producer_before_escalation(self):
        from swe_agent import LocalPolicy,repair
        source = 'def calculate(quantity):\n    net = quantity * 4\n    return net\n'
        class Replay(LocalPolicy):
            experimental_recovery = True
            def __call__(self, messages):
                if len(messages)==2:
                    return '3|return net'
                self.retry_seen = messages[-1]['content']
                return '2|net = quantity * 5'
        policy=Replay()
        def verify(candidate):
            self.assertEqual(candidate, source.replace('* 4','* 5'))
            return candidate
        result,meta=repair('compute.py',source,'Change the multiplier to five.',1,verify,policy=policy)
        self.assertIn('upstream assignments',policy.retry_seen)
        self.assertIsNone(policy.retry_line)
        self.assertEqual(meta['status'],'Submitted')

class DependencyChains(TestCase):
    def test_hidden_rhs_ends_trace(self):
        src = 'def f(x):\n    raw = x + 1\n    subtotal = scale(raw)\n    answer = subtotal\n    return answer'
        self.assertIn('2|', dependency_hint(src, 5, set(range(1, 6))))
        hint = dependency_hint(src, 5, {4, 5})
        self.assertIn('READ 3', hint)
        self.assertNotIn('READ 2', hint)
        self.assertNotIn('raw', hint)

    def test_augmented_assignment_and_shadowing(self):
        src = 'def f(x):\n    i = 10\n    total = x\n    total += sum(i for i in x)\n    return total'
        hint = dependency_hint(src, 5, {2,3,4,5})
        self.assertIn('3|', hint)
        self.assertIn('4|', hint)
        self.assertNotIn('2|', hint)

    def test_wrong_coordinate_does_not_silently_remove_return(self):
        src = 'def f(x):\n    cost = x * 2\n    return cost\n'
        accepted = []
        env = Workspace('p.py', src, accepted.append, lambda _:None)
        env.recover = True
        env.read(1)
        status, feedback = env.execute({'text':'3|cost = x * 4'})
        self.assertIsNone(status)
        self.assertIn('2|    cost', feedback)
        self.assertFalse(accepted)
        env.execute({'text':'2|cost = x * 4'})
        self.assertEqual(accepted,[src.replace('* 2','* 4')])

class DerivedValueRetry(TestCase):
    def test_noop_on_consumer_keeps_producer_in_scope(self):
        from swe_agent import LocalPolicy,repair
        for line in ['return round(net)', 'return net + 2', 'if net > 0: return True',
                     'adjusted = net - 1']:
            with self.subTest(line=line):
                source='def scale(x):\n    net = x * 4\n    '+line+'\n'
                seen=[]
                class Replay(LocalPolicy):
                    experimental_recovery=True
                    allow_replan=False
                    def __call__(self,messages):
                        if len(messages)==2:return '3|'+line
                        seen.append((self.retry_line,messages[-1]['content']))
                        return '2|net = x * 5'
                target=source.replace('* 4','* 5')
                result,_=repair('transform.py',source,'Change the multiplier to five.',1,
                                lambda c:c,policy=Replay())
                self.assertEqual(result,target)
                self.assertEqual(len(seen),1)
                self.assertIsNone(seen[0][0])
                self.assertIn('upstream assignments',seen[0][1])
                self.assertIn('2|    net = x * 4',seen[0][1])
