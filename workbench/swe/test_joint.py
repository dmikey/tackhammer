"""Model-independent integration checks for the benchmark environment."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_replay import named_sources, propose
from harness import apply


class JointTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.task = 'Repair both left.py and right.py so the defaults agree.'
        for path in ('left.py','right.py','test_left.py'):
            (self.root/path).write_text('enabled = False\n')

    def test_one_patch_and_no_checkout_writes(self):
        with patch('swe_agent.LocalPolicy.__call__',return_value='1|enabled = True') as policy:
            diff,meta = propose(self.root,self.task,None,None)
        self.assertEqual(meta['status'],'Submitted')
        self.assertIn('Prior edits',policy.call_args.args[-1][1]['content'])
        self.assertEqual(diff.count('+++ b/'),2)
        self.assertEqual((self.root/'left.py').read_text(),'enabled = False\n')
        apply(self.root,diff)
        for name in ('left.py','right.py'):
            self.assertEqual((self.root/name).read_text(),'enabled = True\n')

    def test_no_partial_submission(self):
        with patch('swe_agent.LocalPolicy.__call__',side_effect=['1|enabled = True','invalid','invalid']):
            diff,meta = propose(self.root,self.task,None,None)
        self.assertEqual(diff,'')
        self.assertEqual(meta['status'],'Incomplete')

    def test_reject_non_source_paths(self):
        (self.root/'alias.py').symlink_to(self.root/'right.py')
        self.assertEqual(named_sources(self.root,'left.py alias.py test_left.py ../right.py'),['left.py'])
