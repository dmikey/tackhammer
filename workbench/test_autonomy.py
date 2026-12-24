from unittest import TestCase
from unittest.mock import Mock,patch
from autonomous_job import monitor,training,follow
from intent_plan import resolve,run_steps
import agent_mcp
import json


class Flow(TestCase):
    def setUp(self):
        self.prompt='Plan a todo app for me, and then use Tracker to create a series of tickets'
        self.r=dict(instruction=self.prompt,operation='chat',_interactive=True,mcp_servers=['Tracker'],
                    mcp_keys=['t'],network_allowed=True,permissions='Auto')
        self.job=dict(output=dict(job_id='j1',state='running'))
        self.done=dict(output=dict(job_id='j1',state='completed',summary='Processed 14 files'))
        self.tool=dict(name='job_status',digest='d',read_only=True,schema=dict(required=['job_id']))

    def test_recover(self):
        before=[dict(user=self.prompt),dict(user='Use the Tracker MCP',response_state='discovered'),dict(user="Ok let’s go")]
        for i,text in enumerate(['Use the Tracker MCP',"Ok let’s go",'Do them all for me.']):
            req=dict(self.r,history=before[:i+1],instruction=text,mcp_context='t')
            goal=resolve(req,Mock(return_value='RESUME'),Mock())
            self.assertEqual(goal.text,self.prompt)
        for changes in [dict(response_state='verified'),dict(origin_chat='other'),dict(response_state='waiting'),dict(response_state='failed'),dict(user='Cancel it')]:
            self.assertIsNone(resolve(dict(req,history=[before[0],changes]),Mock(return_value='RESUME'),Mock()))
        self.assertIsNone(resolve(req,Mock(return_value='CHANGE'),Mock()))
        self.assertIsNone(resolve(dict(req,instruction='Do not do that'),Mock(return_value='RESUME'),Mock()))

    def test_plan_review(self):
        import engine
        tool=dict(name='save_issue',digest='d',description='Create issues',schema=dict(properties=dict(title={},description={})))
        plan=[dict(title=x,description='Add behavior. Acceptance criteria: check the output.') for x in ('API','Interface','Tests')]
        with patch('agent_mcp.exchange',return_value=dict(count=1,tools=[tool],names=['save_issue'])) as send,patch('agent_mcp.ask',return_value='Keep as draft'),patch('run.generate',return_value={'ids':[]}),patch('engine.resident',return_value=(None,Mock())),patch('engine.decoded',return_value=json.dumps(plan)):
            out=engine.handle(self.r)
            self.assertIn('Nothing submitted',out.get('answer',''))
            send.assert_called_once()

    def test_generic_job(self):
        request=dict(instruction='Start a conversion and monitor until done')
        for tools in [[self.tool],[self.tool,self.tool],[dict(self.tool,read_only=False)]]:
            exchange=Mock(return_value=self.done)
            out=follow(request,0,exchange,Mock(),self.job,tools,'t')
            self.assertEqual(out['_receipt'],'verified' if tools==[self.tool] else 'waiting')
            self.assertEqual(len([c for c in exchange.call_args_list if c.kwargs['kind']=='call']),int(tools==[self.tool]))

    def test_interrupt(self):
        for result in [dict(output=dict(job_id='j2',state='done')),dict(output=dict(job_id='j1',state='cancelled')),
                       'Skipped',OSError(),self.job,dict(output=dict(job_id='j1',state='done',error='bad'))]:
            start=Mock(return_value=self.job)
            verify=Mock()
            out=monitor(start,Mock(side_effect=[result]),verify,Mock(),key='job_id',server='t',limit=1)
            start.assert_called_once()
            verify.assert_not_called()
            self.assertNotEqual(out['_receipt'],'verified')
            self.assertEqual(out['mcp_receipt']['job_id'],'j1')

    def test_steps(self):
        req=dict(self.r,instruction='Run the tests, then check server status')
        for first in [dict(answer='Done'),dict(verified=False),dict(need_project=True),dict(verified=True,answer='OK')]:
            do=Mock(side_effect=[first,dict(verified=True,answer='Good')])
            out=run_steps(req,do,Mock())
            self.assertEqual(do.call_count,2 if first.get('verified') else 1)
            if first.get('verified'):self.assertIn('OK',out['answer'])

    def test_training(self):
        req=dict(self.r,instruction='Train a classifier using Tracker on dataset 00000000-0000-0000-0000-000000000001 to predict y')
        listing=dict(tools=[dict(name=name,digest='d') for name in ['impulse_chat','impulse_session_wait','impulse_session_artifacts']])
        ready=dict(session_id='abc',status='succeeded',user_report_json=dict(lifecycle='succeeded',headline_result=dict(scope='held_out',metric='macro_f1',value=.8,n=20)))
        for sid,value in [('abc',.8),('other',.8),('abc',.4)]:
            artifact=dict(session_id=sid,artifacts=[dict(filename='metrics.json',metadata=dict(test_macro_f1=value,baseline=dict(macro_f1=.8)))])
            send=Mock(side_effect=[listing,dict(output='session_id=abc\nstatus=running'),dict(output=ready),dict(output=artifact)])
            out=training(req,0,send,Mock(side_effect=['TRAIN','SIZE']),Mock())
            self.assertEqual(out['_receipt'],'verified' if value==.8 and sid=='abc' else 'waiting')
            self.assertEqual([c.kwargs.get('name') for c in send.call_args_list].count('impulse_chat'),1)
        for text in ['Train a model using Tracker','Train a model using Tracker, plan only']:
            send=Mock()
            training(dict(req,instruction=text),0,send,Mock(),Mock())
            send.assert_not_called()

    def test_resume_read(self):
        req=dict(self.r,instruction='Go ahead',mcp_context='t',history=[dict(response_state='waiting')],
                 mcp_refs=[dict(server='t',job_id='j1',workflow='monitor')])
        req['_goal']=resolve(req,None,Mock())
        with patch('agent_mcp.exchange',side_effect=[dict(tools=[self.tool]),self.done]) as send:
            out=agent_mcp.route(req,None)
            self.assertEqual(out['_receipt'],'verified')
            self.assertEqual(send.call_args_list[1].kwargs['arguments'],dict(job_id='j1'))
            self.assertEqual(send.call_args_list[1].kwargs['name'],'job_status')
        self.assertIsNone(resolve(dict(req,mcp_context='other'),None,Mock()))
        self.assertIsNone(resolve(dict(req,history=[dict(response_state='verified')]),None,Mock()))
        with patch('agent_mcp.exchange') as send:
            agent_mcp.route(dict(req,network_allowed=False),None)
            send.assert_not_called()

    def test_training_resume_no_start(self):
        req=dict(self.r,instruction='Check its status',mcp_context='t',history=[dict(response_state='waiting')],
                 mcp_refs=[dict(server='t',session_id='abc',workflow='metrics')])
        req['_goal']=resolve(req,None,Mock())
        listing=dict(tools=[dict(name=name,digest='d') for name in ['impulse_session_wait','impulse_session_artifacts']])
        with patch('agent_mcp.exchange',side_effect=[listing,dict(output='session_id=abc\nstatus=cancelled')]) as send:
            out=agent_mcp.route(req,None)
            self.assertEqual(out['_receipt'],'failed')
            self.assertEqual(send.call_args_list[1].kwargs['name'],'impulse_session_wait')

    def test_scope_and_quality(self):
        from plan_review import weak
        from mcp_plan import work_goal
        self.assertNotIn('Tracker',work_goal(self.prompt,'Tracker'))
        items=[dict(title='Add authentication',description='Add user login with JWT. Acceptance criteria: Alex sees only the records they own.'),
               dict(title='Implement API',description='Create the requested update endpoint. Acceptance criteria: Return valid JSON responses for valid requests.')]
        self.assertEqual(len(weak(items,'Plan a personal organizer')),2)
        self.assertFalse(weak(items[:1],'Plan a secure login with JWT'))

    def test_service_receipt_does_not_prove_file_contents(self):
        from autonomous_job import training_session
        listing=dict(tools=[dict(name=name,digest='d') for name in ['impulse_session_wait','impulse_session_artifacts','impulse_chat_status']])
        ready=dict(session_id='abc',status='succeeded',terminal=True,user_report_json=dict(lifecycle='succeeded',headline_result=dict(scope='held_out',metric='accuracy',value=.65,n=40)))
        artifact=dict(session_id='abc',artifacts=[dict(filename='metrics.json',available=True)],
                      artifact_metadata_json=dict(filename='metrics.json',status='unavailable_or_exceeds_metadata_limits'))
        for sid in ['abc','def']:
            send=Mock(side_effect=[listing,dict(output=ready),dict(output=artifact),dict(output=dict(ready,session_id=sid))])
            out=training_session(0,'t',send,None,Mock(),session='abc')
            self.assertNotIn('verified',out)
            self.assertEqual(out['_receipt'],'returned' if sid=='abc' else 'waiting')
            if sid=='abc':self.assertIn('could not read',out['answer'])

    def test_timeout_recovery_reads_only(self):
        start=Mock(return_value=self.job)
        wait=Mock(side_effect=['MCP request timed out. Check the connection and try again.',TimeoutError(),self.done])
        out=monitor(start,wait,lambda *a:'Confirmed',Mock(),key='job_id',server='t',sleep=Mock())
        self.assertTrue(out['verified'])
        start.assert_called_once()
        self.assertEqual([c.args for c in wait.call_args_list],[('j1',)]*3)
        wait=Mock(return_value='Skipped. No tool ran.')
        monitor(start,wait,Mock(),Mock(),key='job_id',server='t',identifier='j1',sleep=Mock())
        wait.assert_called_once()
        start.assert_called_once()

    def test_failed_quality_review_preserves_scope(self):
        r=dict(job_id='m1',status='failed',failure_reason='evaluator_correction_limit',
               user_report_json=dict(lifecycle='failed',first_validation_result=dict(
                   split_role='validation',primary_metric=dict(name='accuracy',candidate=.6,baseline=.3))))
        out=monitor(lambda:dict(output=r),None,None,Mock(),key='job_id',server='t')
        self.assertFalse(out['verified'])
        self.assertIn('Preliminary validation',out['answer'])
        self.assertIn('correction limit',out['answer'])

    def test_crash_after_submission(self):
        import engine
        from autonomous_job import recover
        saved=[]
        request=dict(self.r,instruction='Train a classifier using Tracker on dataset 00000000-0000-0000-0000-000000000001 to predict y')
        listing=dict(tools=[dict(name=name,digest='d') for name in ['impulse_chat','impulse_session_wait','impulse_session_artifacts']])
        send=Mock(side_effect=[listing,dict(output='session_id=abc\nstatus=running'),SystemExit()])
        send.checkpoint=lambda entry:saved.append(json.loads(json.dumps(entry))) or True
        with self.assertRaises(SystemExit):training(request,0,send,Mock(return_value='TRAIN'),Mock())
        self.assertEqual([row['workflow'] for row in saved],['submitting','metrics'])
        restored=dict(request,recover_job=True,mcp_context='t',history=[dict(response_state='waiting')],mcp_refs=saved[-1:])
        with patch('agent_mcp.exchange',side_effect=[listing,dict(output='session_id=abc\nstatus=cancelled')]) as read:
            self.assertEqual(engine.handle(restored)['response_state'],'failed')
            self.assertEqual([c.kwargs.get('name') for c in read.call_args_list],[None,'impulse_session_wait'])
            self.assertEqual(read.call_args.kwargs['arguments']['session_id'],'abc')
        for changes in [dict(network_allowed=False),dict(permissions='Ask first'),dict(mcp_keys=['elsewhere']),dict(scheduled_delivery=True)]:
            with patch('agent_mcp.exchange',side_effect=AssertionError):
                self.assertEqual(recover(dict(restored,**changes))['response_state'],'waiting')
        send=Mock(return_value=listing)
        send.checkpoint=lambda entry:False
        self.assertIn('No training job',training(request,0,send,Mock(return_value='TRAIN'),Mock())['answer'])
        self.assertEqual(send.call_count,1)

    def test_tracker_ids_are_evidence_only(self):
        import engine
        req=dict(self.r,mode='Automatic',root='',instruction='Can you provide the specific ticket IDs or list for the first task?',
            history=[dict(user=self.prompt,assistant='Invented BAD-77'),dict(user='Do them all for me.',assistant='No access')])
        with patch('agent_mcp.exchange',side_effect=AssertionError),patch('engine.local_chat',side_effect=AssertionError):
            out=engine.handle(req)
            self.assertIn('confirmed Tracker',out['answer'])
            self.assertNotIn('BAD-77',out['answer'])
            req['mcp_refs']=[dict(server='t',workflow='created_items',item_1='ABC-123'),dict(server='other',workflow='created_items',item_1='BAD-1')]
            req.update(mcp_context='t')
            req['history'][-1]['response_state']='observed'
            self.assertNotIn('BAD-1',engine.handle(req)['answer'])
            req['mcp_refs'].pop()
            answer=engine.handle(req)['answer']
            self.assertIn('ABC-123',answer)
            self.assertNotIn('BAD-1',answer)
