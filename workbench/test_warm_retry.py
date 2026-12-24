from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
import sys
from swe_agent import MediumPolicy,LocalPolicy,retry_operation

class WarmRetry(TestCase):
    def engine(self, small):
        return SimpleNamespace(active_runtime=(object(),object()),active_checkpoint=small,
            active_directory='small' if small else 'large',coding_path=lambda s: 'small' if s else 'large')
    def test_keep_loaded_coder(self):
        p=MediumPolicy()
        p.small=False
        p.retry_line=(10,'return discount')
        with patch.dict(sys.modules,engine=self.engine(False)),patch.object(LocalPolicy,'__call__',return_value='action'):
            p([{}]*4)
        self.assertFalse(p.small)
    def test_no_pin_when_released(self):
        p=MediumPolicy()
        p.small=False
        p.retry_line=(10,'return discount')
        e=self.engine(False)
        e.active_runtime=None
        with patch.dict(sys.modules,engine=e),patch.object(LocalPolicy,'__call__',return_value='action'):
            p([{}]*4)
        self.assertTrue(p.small)
    def test_no_legacy_swap(self):
        for small in [False,True]:
            with patch.dict(sys.modules,engine=self.engine(small),run=None):
                self.assertEqual(retry_operation('sort the output',[(2,'return sorted(items)')],[]),'')
    def test_preserve_feedback(self):
        from swe_agent import correction_prompt
        prompt=correction_prompt('retain sequence','return x',[
            {},{},dict(role='assistant',content='3|return set(x)'),dict(role='tool',content='test failed: missing duplicates')])
        for token in ('retain sequence','return x','return set(x)','missing duplicates'):
            self.assertIn(token,prompt)
    def test_long_retry_keeps_recent_failure_and_goal(self):
        from swe_agent import Model
        history=[dict(role='system',content='system'),dict(role='user',content='preserve negative values')]
        for action,observation in [('EDIT 2 2\nreturn 0','test failed: wrong sign'),('READ 4','4|return n'),('FIND price','8|price = n')]:
            history.extend([dict(role='assistant',content=action),dict(role='tool',content=observation)])
        received=[]
        Model(lambda m:received.extend(m) or 'STOP').query(history)
        self.assertEqual(len(received),6)
        self.assertEqual(received[:2],history[:2])
        self.assertIn('wrong sign',received[-1]['content'])
        self.assertIn('return 0',received[-1]['content'])
        self.assertEqual(history[-1]['content'],'8|price = n')
    def test_latest_success_does_not_replay_old_error(self):
        from swe_agent import Model
        history=[dict(role='system',content='system'),dict(role='user',content='goal')]
        for action,observation in [('EDIT 2 2\nreturn 0','test failed: wrong sign'),('EDIT 2 2\nreturn n','Checks passed'),('READ 4','4|return n')]:
            history.extend([dict(role='assistant',content=action),dict(role='tool',content=observation)])
        received=[]
        Model(lambda m:received.extend(m) or 'STOP').query(history)
        self.assertNotIn('wrong sign',received[-1]['content'])
