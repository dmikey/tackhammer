import json
import unittest
from unittest.mock import Mock, patch

import agent_mcp
import execution_loop
import plan_review as review


class Review(unittest.TestCase):
    def setUp(self):
        self.req = dict(mode='Automatic', instruction='Plan a calendar and put tasks into Tracker',
                        _interactive=True, network_allowed=True, permissions='Auto',
                        mcp_servers=['Tracker'],mcp_keys=['key'],mcp_context='key')
        self.calls = []
        self.model = Mock()
        self.enterContext(review.turn(self.req, self.model, self.calls.append))
        self.items = [dict(title='Create calendar',description='Build a calendar screen. Acceptance criteria: A saved event appears on the chosen date.'),
                      dict(title='Test navigation',description='Add tests for navigation. Acceptance criteria: Next moves December to January of the next year.')]
        self.tool=dict(name='create_task',digest='fixed',description='Create task',
                       schema=dict(properties={k:{'type':'string'} for k in ('title','description')}))
        self.catalog=dict(count=1,names=['create_task'],tools=[self.tool])

    def test_rewrite_precedes_review_and_call(self):
        self.model.side_effect=['Missing year boundary', json.dumps(self.items),'PASS']
        draft=[dict(title='Build',description='Make it work'),dict(title='Test',description='All tests pass')]
        def send(index,**plan):
            if plan['kind']=='discover':return self.catalog
            self.assertEqual(self.model.call_count,3)
            self.assertEqual(plan['digest'],'fixed')
            self.assertIn(plan['arguments'],self.items)
            return dict(failed=False,output=json.dumps(dict(id=plan['arguments']['title'],**plan['arguments'])))
        with patch('agent_mcp.exchange',side_effect=send) as exchange, patch('agent_mcp.ask',return_value='Review items') as ask:
            result=agent_mcp.route(self.req,Mock(return_value=json.dumps(draft)))
            self.assertIn('December',ask.call_args.args[0])
            self.assertEqual(exchange.call_count,3)
            self.assertEqual(len(result['mcp_card']['items']),2)

    def test_injected_parameters_never_run(self):
        invalid=json.dumps([dict(i,team='other') for i in self.items])
        self.model.side_effect=['revise',invalid,invalid]
        with patch('agent_mcp.exchange',return_value=self.catalog) as exchange, patch('agent_mcp.ask') as ask:
            result=agent_mcp.route(self.req,Mock(return_value=json.dumps(self.items)))
            self.assertIn('No items',result['answer'])
            exchange.assert_called_once()
            ask.assert_not_called()

    def test_weak_pass_is_repaired(self):
        self.model.side_effect=['PASS','not JSON',json.dumps(self.items),'PASS']
        self.assertEqual(review.improve([dict(i,description='All tests pass') for i in self.items]),self.items)

    def test_malformed_and_blocked_reviews_stop_before_execution(self):
        run=Mock()
        for output in ('BLOCK Wrong destination','garbage',''):
            self.model.return_value=output
            with self.assertRaises(review.Incomplete):
                execution_loop.execute('Render an image',run,Mock(),Mock())
        run.assert_not_called()

    def test_fixed_plans_do_not_change_actions_or_leak_between_turns(self):
        self.model.return_value='PASS'
        run=Mock(return_value={'answer':'Done'})
        for mode in ['Automatic','Automatic','0.6B local']:
            with review.turn(dict(self.req,mode=mode),self.model,self.calls.append):
                review.check('Read document','Read document')
                execution_loop.execute('Read document',run,lambda _:None,Mock())
        self.assertEqual(self.model.call_count,2)
        self.assertEqual(run.call_count,3)

    def test_delivery_is_not_a_deliverable(self):
        from mcp_plan import work_goal
        prompt='Plan a project and put the test tickets into Tracker. Cover recovery.'
        goal=work_goal(prompt,'Tracker')
        self.assertNotIn('Tracker',goal)
        self.assertIn('recovery',goal)
        extra=dict(self.items[0],title='Create Tracker tickets for recovery')
        self.assertTrue(review.weak([extra],goal))
        timed=dict(self.items[0],description=self.items[0]['description']+' Within 2 seconds.')
        self.assertTrue(review.weak([timed],goal))
        self.assertFalse(review.weak([timed],goal+' Within 2 seconds.'))

    def test_non_tracker_action_blocked_before_exchange(self):
        self.req.update(instruction='Use Tracker MCP to publish the release note')
        tool=dict(name='publish_note',description='Publish note',digest='abc',schema=dict(properties={}))
        self.model.return_value='BLOCK Missing release note'
        with patch('agent_mcp.exchange',return_value=dict(count=1,names=['publish_note'],tools=[tool])) as exchange:
            with self.assertRaises(review.Incomplete):
                agent_mcp.route(self.req,Mock(return_value='{"name":"publish_note","arguments":{}}'))
            exchange.assert_called_once()

    def test_format_retry_once_before_execution(self):
        self.model.side_effect=['I can do this','PASS']
        run=Mock(return_value={'answer':'Done'})
        execution_loop.execute('Collect results',run,lambda _:None,Mock())
        self.assertEqual(self.model.call_count,2)
        run.assert_called_once()

    def test_recheck_cannot_expand_work(self):
        self.model.side_effect=['fix',json.dumps(self.items+[self.items[0]]),json.dumps(self.items+[self.items[1]])]
        with self.assertRaises(review.Incomplete):
            review.improve(self.items)

    def test_coverage_feedback_gets_a_second_pass(self):
        updated=[dict(self.items[0],title='Calendar with saved events'), self.items[1]]
        self.model.side_effect=['revise',json.dumps(self.items),'GAP saved events',json.dumps(updated),'PASS']
        self.assertEqual(review.improve(self.items),updated)
        self.assertIn('saved events',self.model.call_args_list[3].args[1])

    def test_stop_on_duplicate_id_or_changed_content(self):
        for second in [dict(id='A'),dict(id='B',description='Different content')]:
            self.model.return_value='PASS'
            first=dict(output='{"id":"A"}',failed=False)
            with patch('agent_mcp.exchange',side_effect=[self.catalog,first,dict(output=json.dumps(second),failed=False)]) as exchange, patch('agent_mcp.ask',return_value='Review items'):
                result=agent_mcp.route(self.req,Mock(return_value=json.dumps(self.items)))
                self.assertIn('Stopped at item 2',result['answer'])
                self.assertIn('Create calendar',result['answer'])
                self.assertEqual(exchange.call_count,3)

    def test_no_stale_success_on_late_failure(self):
        import action_plan
        self.model.return_value='PASS'
        project=Mock(side_effect=[dict(verified=True,answer='Compiled'),review.Incomplete('Missing target')])
        result=action_plan.execute(dict(root='.',instruction='Build the project, run tests, then show the diff'),Mock(),project)
        self.assertFalse(result['verified'])
        self.assertIn('Compiled',result['answer'])
        self.assertIn('Stopped before diff',result['answer'])
        self.assertEqual(project.call_count,2)

    def test_reject_unsupported_controls(self):
        key=dict(self.items[0],description="Press 'k' to filter tasks. Acceptance criteria: Only open tasks remain on screen.")
        self.assertTrue(review.weak([key],'Filter with keyboard'))
        self.assertFalse(review.weak([key],"Press 'k' to filter"))

    def test_scope_negation(self):
        from mcp_plan import planning_request
        self.assertTrue(planning_request('Plan tests and put those into Tracker. Verify errors without changing existing tasks.', 'Tracker'))
        self.assertFalse(planning_request('Plan tests but do not put those into Tracker.', 'Tracker'))
        self.assertFalse(planning_request('Plan the app without publishing to Tracker.', 'Tracker'))

    def test_missing_scenario_or_changed_status_code(self):
        flaws=review.weak(self.items,'(1) Calendar events (2) Verify rejection of duplicate requests with 409')
        self.assertTrue(any('requirement 2' in f for f in flaws))
        self.assertTrue(any('409' in f for f in flaws))

    def test_repeated_revision_stops_without_writes(self):
        failed=json.dumps([dict(i,description='Everything works') for i in self.items])
        self.model.side_effect=['Fix the checks',failed,failed]
        with patch('agent_mcp.exchange',return_value=self.catalog) as exchange, patch('agent_mcp.ask') as ask:
            result=agent_mcp.route(self.req,Mock(return_value=json.dumps(self.items)))
            self.assertIn('repeated',result['answer'])
            exchange.assert_called_once()
            ask.assert_not_called()

    def test_advisory_labels_cannot_approve_or_override(self):
        advisor=Mock(return_value=['Item 2: missing evidence'])
        self.model.return_value='PASS'
        with review.turn(self.req,self.model,self.calls.append,advisor), patch('agent_mcp.exchange',return_value=self.catalog) as exchange, patch('agent_mcp.ask',return_value='Keep as draft'):
            result=agent_mcp.route(self.req,Mock(return_value=json.dumps(self.items)))
            advisor.assert_called_once()
            self.assertIn('possible_gaps',self.model.call_args.args[1])
            self.assertIn('Nothing submitted',result['answer'])
            exchange.assert_called_once()

    def test_unverified_adapter_is_never_loaded(self):
        import plan_critic, adapter_bundle
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as directory, patch.object(adapter_bundle,'OPTIONAL',(*adapter_bundle.OPTIONAL,'plan-critic')), patch.dict(adapter_bundle.SPECIALISTS,{'plan-critic':['invalid','invalid']}):
            loader=Mock()
            self.assertEqual(plan_critic.advise('A',self.items,loader,Path(directory),Mock()),[])
            loader.assert_not_called()

    def test_classification_is_advisory_and_bounded(self):
        import plan_critic, adapter_bundle
        from pathlib import Path
        loader=Mock(return_value=(None,None))
        with patch.object(adapter_bundle,'OPTIONAL',(*adapter_bundle.OPTIONAL,'plan-critic')), patch.dict(adapter_bundle.SPECIALISTS,{'plan-critic':['x','x']}),patch('adapter_bundle.digest',return_value='x'),patch('plan_critic.classify',return_value=[('EVIDENCE',0.97),('SCOPE',0.96)]):
            hints=plan_critic.advise('Build a calendar',self.items,loader,Path('.'),Mock())
            self.assertEqual(hints,['Item 1: '+plan_critic.LABELS['EVIDENCE']])
            loader.assert_called_once_with(True,adapter='plan-critic')

class DraftFormats(unittest.TestCase):
    def test_retry_is_bounded(self):
        from mcp_plan import parse_items
        raw='Title: Read data\nStep: Read input.\nCheck: Two rows load.\nTitle: Count rows\nStep: Count all rows.\nCheck: The count is two.'
        rows=parse_items(raw)
        self.assertEqual(len(rows),2)
        self.assertIn('Acceptance criteria:',rows[1]['description'])
        for bad in (raw+'\nextra',raw+'\n'+raw,raw.replace('Read data','@name'),raw.rsplit('\n',1)[0]):
            self.assertIsNone(parse_items(bad))
        self.assertIsNone(parse_items('[{"title":"A","title":"B","description":"D"},{"title":"C","description":"Y"}]'))
        self.assertEqual(rows,parse_items('```json\n'+json.dumps(rows)+'\n```'))
