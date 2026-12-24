import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engineering import offline_test
from repair_feedback import diagnostic, proposal_id, ranked_line


class RepairFeedbackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.path = self.root/'measure.py'
        self.path.write_text('value = 0')
        (self.root/'test_measure.py').write_text('from measure import value')
        self.events = []

    def verifier(self, **options):
        with patch('tool_guest.manifest',return_value=self.path):
            return offline_test(self.root,self.path.name,dict(permissions='Auto'),
                                self.events.append,self.fail,**options)

    def test_keeps_failure_not_repeated_noise(self):
        text = '\x1b[31mE   AssertionError: expected 42\x1b[0m\n> assert result == 42\n'+'noise\n'*700
        evidence = diagnostic(text)
        self.assertIn('expected 42',evidence)
        self.assertIn('result == 42',evidence)
        self.assertNotIn('\x1b',evidence)
        self.assertLessEqual(len(evidence),480)
        self.assertEqual(diagnostic('abc'*500),('abc'*500)[-480:])

    def test_failure_is_local_success_requires_fresh_check(self):
        verify = self.verifier()
        with patch('tool_guest.run',side_effect=[(1,'E   AssertionError'),(0,''),(0,''),(0,'')]) as run:
            with self.assertRaisesRegex(ValueError,'Tests failed'):
                verify('value = 1')
            with self.assertRaisesRegex(ValueError,'Identical patch'):
                verify('value = 1')
            self.assertEqual(run.call_count,1)
            verify('value = 2')
            verify('value = 2')
            self.verifier()('value = 1')
            self.assertEqual(run.call_count,4)
            self.assertTrue(all(c.kwargs['network'] is False for c in run.call_args_list))
        self.assertEqual(self.path.read_text(),'value = 0')

    def test_permissions_and_transient_errors(self):
        with patch('tool_guest.manifest',return_value=self.path),patch('tool_guest.run') as run:
            for mode in ('Preview only','Ask first'):
                self.assertIsNone(offline_test(self.root,self.path.name,dict(permissions=mode),
                                               self.events.append,self.fail))
            run.assert_not_called()
            run.side_effect=[RuntimeError('guest unavailable'),(0,'')]
            verify=self.verifier()
            with self.assertRaises(RuntimeError):
                verify('value = 3')
            verify('value = 3')
            self.assertEqual(run.call_count,2)

    def test_live_workspace_changed_during_check(self):
        verify=self.verifier()
        def mutate(*args,**kwargs):
            self.path.write_text('value = 999')
            return 0,''
        with patch('tool_guest.run',side_effect=mutate):
            with self.assertRaisesRegex(RuntimeError,'Source changed'):
                verify('value = 2')
        self.assertEqual(self.path.read_text(),'value = 999')

    def test_group_identity(self):
        a={'a':b'b','c':b'd'}
        self.assertEqual(proposal_id(a),proposal_id(dict(reversed(list(a.items())))))
        self.assertNotEqual(proposal_id(a),proposal_id({'a':b'bc','d':b''}))

    def test_saved_impulse_tree(self):
        lines = ['# measured_units helper'] + ['x = 3']*45 + ['def measured_units(value):','    return value']
        self.path.write_text('\n'.join(lines))
        focus=ranked_line(self.root,self.path.name,'Fix measured_units in measure.py',lines)
        self.assertEqual(focus,47)
        self.assertIsNone(ranked_line(self.root,self.path.name,'Fix completely unrelated behavior',lines))
        self.assertIsNone(ranked_line(self.root,self.path.name,'Fix measured_units',lines[:10]))
