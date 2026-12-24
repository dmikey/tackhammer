from unittest import TestCase
from unittest.mock import Mock,patch
from pathlib import Path
from tempfile import TemporaryDirectory
import behavior_checks as bc
import project_agent

class Checks(TestCase):
    def test_untrusted_plan(self):
        reviewer=Mock()
        reviewer.ask.return_value='[{"path":"//outside","contains":"sample"},{"path":"/tasks","contains":"sample"},{"path":"/tasks","contains":"invented"}]'
        checks=bc.cases('Return sample at /tasks',reviewer,True)
        self.assertEqual(checks,[('/tasks','sample')])
        guest=Mock()
        guest.get.return_value=(200,'text/plain',b'wrong')
        with self.assertRaisesRegex(ValueError,'expected'):
            bc.verify_http(guest,checks)
        guest.get.assert_called_once_with('/tasks')
    def test_args(self):
        reviewer=Mock()
        reviewer.ask.return_value='[{"args":[";echo a"],"contains":"a"},{"args":["-2","A"],"contains":0}]'
        self.assertEqual(bc.cases('cli',reviewer,False),[(['-2','A'],'0')])
    def test_repeated_failure(self):
        for passes in (True,False):
            with TemporaryDirectory() as root, patch('plan_review.module_plan',return_value={}), \
                patch('engineering.draft_file',side_effect=['console.log("bad")','console.log("old")','console.log("ok")']) as draft, \
                patch('tool_guest.manifest',return_value=Path(__file__)), \
                patch('tool_guest.run',return_value=(0,'')), \
                patch('vm_preview.start',side_effect=[ValueError('wrong body'),ValueError('wrong body'),None if passes else ValueError('wrong body')]) as probe:
                req=dict(mode='Automatic',instruction='Build a NodeJS HTTP server for bookings',root=root,permissions='Auto')
                project_agent.run(req,lambda *_:None,None,None,lambda:None)
                self.assertEqual(probe.call_count,3)
                self.assertIn('fresh implementation',draft.call_args.args[2])
                self.assertNotIn('console.log("old")',draft.call_args.args[2])
                self.assertEqual(bool(list(Path(root).iterdir())),passes)

    def test_unchanged_repair_skips_redundant_vm(self):
        for final, expected in [('bad',1), ('fixed',2)]:
            with TemporaryDirectory() as root, patch('plan_review.module_plan',return_value={}), \
                patch('engineering.draft_file',side_effect=[f'console.log("{v}")' for v in ('bad','bad',final)]) as draft, \
                patch('tool_guest.manifest',return_value=Path(__file__)), \
                patch('tool_guest.run',return_value=(0,'')) as check, \
                patch('vm_preview.start',side_effect=[ValueError('wrong body'),None]) as probe:
                req=dict(mode='Automatic',instruction='Build a NodeJS HTTP server for bookings',root=root,permissions='Auto')
                project_agent.run(req,lambda *_:None,None,None,lambda:None)
                self.assertEqual(probe.call_count,expected)
                self.assertEqual(check.call_count,expected)
                self.assertEqual(draft.call_count,3)
                self.assertIn('fresh implementation',draft.call_args.args[2])
                self.assertEqual(bool(list(Path(root).iterdir())),final=='fixed')

    def test_single_response_literals(self):
        goal='Build a server with GET /api/item and display the label Birch and 42 units from JSON.'
        self.assertEqual(bc.plan(goal,None,True),[('/api/item','Birch'),('/api/item','42')])

    def test_embedded_actions_are_not_assistant_commands(self):
        from intent_plan import run_steps
        req=dict(operation='chat',_interactive=True,mode='Automatic',instruction='Build an interface. The control should update the value and show a preview.')
        dispatch=Mock(return_value={'answer':'ok'})
        run_steps(req,dispatch,lambda *_:None)
        dispatch.assert_called_once_with(req)
