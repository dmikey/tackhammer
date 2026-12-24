from unittest import TestCase
from swe_agent import Workspace

class RetryScope(TestCase):
    def env(self):
        checked=[]
        src='def quote(items):\n    return sum(\n        items\n    )\n'
        env=Workspace('m.py',src,checked.append,lambda _:None)
        env.recover=True
        env.read(1)
        return env,checked
    def test_feedback(self):
        e,checks=self.env()
        _,hint=e.execute({'text':'EDIT 2 2\nreturn max(items)'})
        self.assertIn('EDIT 2 4',hint)
        self.assertEqual(checks,[])
        e.execute({'text':'EDIT 2 4\nreturn max(items)'})
        self.assertEqual(checks,['def quote(items):\n    return max(items)\n'])
    def test_visibility(self):
        e,checks=self.env()
        e.visible={1,2}
        _,hint=e.execute({'text':'EDIT 2 2\nreturn max(items)'})
        self.assertNotIn('EDIT 2 4',hint)
        self.assertEqual(checks,[])
    def test_no_semantic_noop(self):
        e,checks=self.env()
        e.execute({'text':'EDIT 2 4\nreturn sum(items)'})
        self.assertFalse(checks)
    def test_keep_all_inputs(self):
        e,checks=self.env()
        e.execute({'text':'EDIT 2 4\nreturn max(records)'})
        self.assertFalse(checks)
