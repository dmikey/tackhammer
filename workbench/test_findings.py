from unittest import TestCase
from unittest.mock import Mock,patch
from intent_plan import run_steps
from findings import publish
from autonomous_job import resume

class Findings(TestCase):
    def setUp(self):
        self.req=dict(operation='chat',_interactive=True,permissions='Auto',network_allowed=True,
              session_id='thread',mcp_servers=['Lab','Tracker'],mcp_keys=['source','dest'],
              instruction='Train a model using Lab on dataset 00000000-0000-0000-0000-000000000001 to predict slow, then create a Tracker ticket with the results.')
        self.record=run_steps(self.req,lambda req:req,Mock())['_handoff']
        self.record.update(target='slow',workflow='metrics',server='source',session_id='s1')
        self.done=dict(verified=True,_receipt='verified',answer='Held-out accuracy 0.7')

    def test_scope(self):
        send=Mock()
        for req in [dict(self.req,session_id='other'),dict(self.req,mcp_keys=['source','new']),
                    dict(self.req,network_allowed=False),dict(self.req,permissions='Preview')]:
            self.assertEqual(publish(req,self.record,self.done,send,Mock())['_receipt'],'waiting')
        for state in ['returned','failed','waiting']:
            publish(self.req,self.record,dict(self.done,_receipt=state),send,Mock())
        send.assert_not_called()

    def test_reconnect(self):
        req=dict(self.req,recover_job=True,mcp_context='source',history=[dict(response_state='waiting')],mcp_refs=[self.record])
        send=Mock(side_effect=[dict(tools=[dict(name='create_issue',schema=dict(properties=dict(title={},description={},team={})))],
                               directories=dict(team=dict(name='list_teams',digest='d'))),dict(choices=[dict(name='Test',id='a',key='T')])])
        with patch('autonomous_job.training_session',return_value=self.done) as read,patch('goal_runner.batch',return_value=dict(answer='Read back')) as batch:
            resume(req,send,None,Mock())
            self.assertEqual(read.call_args.kwargs,dict(session='s1',handoff={k:v for k,v in self.record.items() if k in ('target','thread','destination','directive')}))
            self.assertEqual(batch.call_count,1)
            self.assertIn('accuracy 0.7',batch.call_args.args[5][0]['description'])
            self.assertEqual([c.args[0] for c in send.call_args_list],[1,1])

    def test_provenance(self):
        from dataset_context import timing
        info=dict(target='slow',sampled_before_target=['x','y'],synthetic=True)
        choose=Mock(return_value='TIMING')
        with patch('dataset_context.snapshot',return_value=info):
            self.assertIsNone(timing('Are x and z available?',self.record,choose))
            self.assertIsNone(timing('Are x and y available?',dict(self.record,target='other'),choose))
            self.assertIn('x, y',timing('Are x and y available?',self.record,choose))
            choose.return_value='OTHER'
            self.assertIsNone(timing('Are x and y available?',self.record,choose))
        self.assertEqual(choose.call_count,2)

    def test_no_external_text_in_plan(self):
        req=dict(self.req,instruction='Train a model with Lab then create a Tracker issue with the results and publish it')
        capture=Mock(return_value=dict(verified=False))
        run_steps(req,capture,Mock())
        self.assertNotIn('_handoff',capture.call_args.args[0])

    def test_nested_holdout_requires_matching_model_score_and_population(self):
        from autonomous_job import verify_model
        report=dict(user_report_json=dict(lifecycle='succeeded',headline_result=dict(scope='held_out',metric='accuracy',value=.75,model='tree',baseline=dict(value=.5),n=4)))
        split=dict(candidate=dict(accuracy=.75,confusion_matrix=[[1,1],[0,2]]),baseline=dict(accuracy=.5))
        payload=dict(selected_candidate='tree',holdout=split,validation=dict(accuracy=.75))
        art=dict(artifacts=[dict(filename='metrics.json')],artifact_metadata_json=dict(filename='metrics.json',value=payload))
        self.assertIn('0.7500',verify_model(report,art,None))
        for values in [dict(selected_candidate='other'),dict(holdout=dict(split,candidate=dict(accuracy=.6))),dict(holdout=dict(split,baseline=dict(accuracy=.6))),dict(holdout=dict(split,candidate=dict(accuracy=.75,confusion_matrix=[[3,2],[1,4]])))]:
            with patch.dict(payload,values):
                self.assertIsNone(verify_model(report,art,None))
