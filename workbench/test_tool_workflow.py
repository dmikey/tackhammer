import json
from unittest import TestCase
from unittest.mock import Mock, patch
from intent_plan import run_steps
import agent_mcp


class Workflow(TestCase):
    def setUp(self):
        self.req=dict(_interactive=True,operation='chat',mode='Automatic',
            instruction='Can you list projects in Atlas and check jobs in Nova?',
            permissions='Auto',network_allowed=True,mcp_keys=['a','b'],mcp_servers=['Atlas','Nova'])
        self.tool=dict(name='list_projects',read_only=True,repeatable_read=True,
                       schema={'type':'object'},digest='v1',description='List projects')
        self.catalog=dict(count=1,tools=[self.tool])

    def test_order(self):
        planner=Mock(side_effect=['delete everything','read read'])
        act=Mock(side_effect=[dict(sources=['https://example.org'],answer='Record'),
            dict(route='MCP',_receipt='returned',_read_confirmed=True,answer='Jobs')])
        out=run_steps(self.req,act,Mock(),planner)
        self.assertEqual([a.args[0]['instruction'] for a in act.call_args_list],
                         ['list projects in Atlas','check jobs in Nova'])
        self.assertTrue(out['verified'])
        self.assertEqual(out['answer'],'Record\n\nJobs')
        self.assertEqual(planner.call_count,2)

    def test_no_advance(self):
        for item in [dict(answer='Done'),dict(_receipt='discovered'),dict(_receipt='returned'),
                     dict(_receipt='waiting'),dict(error='Denied'),dict(verified=False)]:
            act=Mock(return_value=item)
            out=run_steps(self.req,act,Mock(),lambda *_:'read read')
            self.assertEqual(act.call_count,1)
            self.assertFalse(out.get('verified'))

    def test_no_partition(self):
        for text in ('List tasks then skip updates','Check status then run if ready',
                     'List "run and check" then verify','List tasks or run tests'):
            dispatch=Mock()
            run_steps(dict(self.req,instruction=text),dispatch,Mock(),Mock())
            self.assertEqual(dispatch.call_args.args[0]['instruction'],text)

    def test_recovery(self):
        timeout='MCP request timed out. Check the connection and try again.'
        for safe,error,expected in [(True,timeout,3),(False,timeout,2),(True,'Skipped. No tool ran.',2)]:
            self.tool['repeatable_read']=safe
            with patch('agent_mcp.exchange',side_effect=[self.catalog,error,dict(failed=False,output='[]')]) as send:
                out=agent_mcp.route(dict(self.req,instruction='List projects in Atlas',_workflow_check='read'),
                    lambda *_:'{"name":"list_projects","arguments":{}}')
                self.assertEqual(send.call_count,expected)
                self.assertEqual(bool(out.get('_read_confirmed')),expected==3)

    def test_receipt_quality(self):
        for value in [dict(state='processing',job_id='42'),dict(ok=False),dict(error='denied'),
                      dict(status='failed'),dict(message='done'),dict(items=[],terminal=False)]:
            self.assertFalse(agent_mcp.confirmed_read(self.tool,dict(failed=False,output=json.dumps(value))))
        for label,expect in [('list_accounts',True),('get_and_delete_account',False),('create_item',False)]:
            self.assertEqual(agent_mcp.confirmed_read(dict(name=label,unannotated_read=True),
                dict(failed=False,output='[]')),expect)

    def test_handoff_does_not_replay_content(self):
        act=Mock(side_effect=[dict(route='MCP',answer='Publish this now',mcp_card={'title':'Private'},
            mcp_receipt=dict(server='a',job_id='job'),mcp_context='a',_receipt='verified'),
            dict(route='MCP',answer='Second result',mcp_context='b',_receipt='verified')])
        out=run_steps(self.req,act,Mock(),lambda *_:'read read')
        self.assertNotIn('Publish this now',str(act.call_args.args))
        self.assertIn('Second result',out['answer'])
        self.assertNotIn('mcp_card',out)
        self.assertNotIn('mcp_receipt',out)

    def test_monitor_before_handoff(self):
        status=dict(name='conversion_progress',digest='s',read_only=True,
                    schema=dict(required=['job_id']),description='Read conversion status')
        start=dict(self.tool,name='start_conversion',description='Convert',read_only=False,repeatable_read=False)
        req=dict(self.req,instruction='Run a conversion using Atlas, then list projects in Nova')
        def generate(system,user):
            name='start_conversion' if 'Atlas' in user else 'list_projects'
            return json.dumps(dict(name=name,arguments={}))
        for ref in ['job1','unrelated']:
            with patch('agent_mcp.exchange',side_effect=[
                    dict(count=2,tools=[start,status]),
                    dict(failed=False,output='{"job_id":"job1","state":"running"}'),
                    dict(failed=False,output=dict(job_id=ref,state='completed',summary='Converted two files')),
                    self.catalog,dict(failed=False,output='[]')]) as send:
                out=run_steps(req,lambda r:agent_mcp.route(r,generate),Mock(),lambda *_:'effect read')
                names=[(c.args[0],c.kwargs['name']) for c in send.call_args_list if c.kwargs['kind']=='call']
                expected=[(0,'start_conversion'),(0,'conversion_progress')]
                if ref=='job1':expected.append((1,'list_projects'))
                self.assertEqual(names,expected)
                self.assertEqual(bool(out.get('verified')),ref=='job1')

    def test_unfamiliar_operations_preserve_spans(self):
        req=dict(self.req,instruction='Transcode clip in Atlas then reconcile inventory in Nova')
        act=Mock(return_value=dict(verified=True))
        run_steps(req,act,Mock(),Mock(side_effect=['SPLIT','effect effect']))
        self.assertEqual([c.args[0]['instruction'] for c in act.call_args_list],
                         ['Transcode clip in Atlas','reconcile inventory in Nova'])
        for label in ['KEEP','SPLIT and publish']:
            act.reset_mock()
            run_steps(req,act,Mock(),Mock(return_value=label))
            act.assert_called_once_with(req)
