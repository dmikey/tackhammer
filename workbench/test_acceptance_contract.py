import unittest
from unittest.mock import Mock

import behavior_checks as checks


class AcceptanceContract(unittest.TestCase):
    def test_planner_cannot_invent_an_endpoint_or_change_mutation_to_read(self):
        model = Mock()
        model.ask.return_value = '[{"path":"/new","contains":"ok"},{"path":"/other","contains":"ok"}]'
        self.assertEqual(checks.plan('GET /health returns ok. POST /new', model, True), [('/health', '')])

    def test_malformed_plan_retains_explicit_reads(self):
        model = Mock()
        model.ask.return_value = 'incomplete'
        self.assertEqual(checks.plan('GET /v1/foo, GET /v1/foo.', model, True), [('/v1/foo', '')])

    def test_numeric_fragment_is_not_a_match(self):
        guest = Mock()
        for value in ['14', '-4', '4.2']:
            guest.get.return_value = (200, 'application/json', value.encode())
            with self.assertRaises(ValueError):
                checks.verify_http(guest, [('/data','4')], True)

    def test_non_json_success_is_not_api_evidence(self):
        guest = Mock()
        guest.get.return_value = (200, 'text/html', b'<html>ok</html>')
        with self.assertRaises(ValueError):
            checks.verify_http(guest, [('/api/info','ok')], True)


class WebClientPlan(unittest.TestCase):
    def test_split_preserves_user_file_constraints(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        import project_agent
        for suffix,split in [('',True),(' in a single file',False)]:
            with self.subTest(suffix=suffix),TemporaryDirectory() as directory, \
                 patch('plan_review.module_plan',return_value={}), \
                 patch('engineering.draft_file',side_effect=lambda root,name,*args:
                       '<html><body>Display</body></html>' if name.endswith('.html') else 'console.log(1)'), \
                 patch('tool_guest.manifest',return_value=Path(__file__)), \
                 patch('tool_guest.run',return_value=(0,'')), \
                 patch('vm_preview.start',return_value=None):
                req=dict(mode='Automatic',instruction='Build a NodeJS web server with an HTML page and GET /catalog'+suffix,root=directory,permissions='Auto')
                project_agent.run(req,lambda *_:None,None,None,lambda:None)
                self.assertTrue((Path(directory)/'index.js').exists())
                self.assertEqual((Path(directory)/'index.html').exists(),split)
