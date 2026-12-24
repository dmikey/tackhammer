import unittest
from unittest.mock import Mock,patch
from dataset_resume import resume_data

class Resume(unittest.TestCase):
    def setUp(self):
        self.req=dict(operation='chat',_interactive=True,permissions='Auto',network_allowed=True,
                      instruction='Find the North Ridge dataset and resume the Lab session',
                      mcp_keys=['k'],mcp_servers=['Lab'],mcp_context='k',
                      mcp_refs=[dict(workflow='metrics',server='k',session_id='existing')])
        self.calls=[]
    def exchange(self,i,**plan):
        if plan['kind']=='discover':return dict(tools=[dict(name=plan['query'],digest='x')])
        self.calls.append(plan)
        data=dict(impulse_session_pending_input=dict(session_id='existing',awaiting_user=True,
            decision_reason='agent_requested_clarification',decision_fingerprint='a'*64,question='Do you have a dataset?'),
            impulse_list_datasets=dict(items=[]),impulse_dataset_upload=dict(upload_id='transfer'),impulse_dataset_upload_append=dict(received_bytes=3),impulse_dataset_upload_finish=dict(dataset_id='b'*36),
            impulse_session_respond=dict(session_id='existing'))
        return dict(output=data[plan['name']],failed=False)

    def test_scope(self):
        for values in (dict(network_allowed=False),dict(mcp_keys=['different']),dict(mcp_refs=[]),
                       dict(instruction='Find the North Ridge dataset but do not resume the Lab session')):
            resume_data(dict(self.req,**values),Mock(),self.exchange,Mock())
        self.assertFalse(self.calls)

    def test_check_target(self):
        table=dict(data=b"123",rows=103,targets=['price'],url='https://example.org',columns=['id','price'])
        with patch('dataset_resume.candidates',return_value=[table]),patch('dataset_resume.training_session',return_value=dict(answer='done')) as train:
            for prediction in ['id','price']:
                self.calls=[]
                resume_data(self.req,Mock(side_effect=['RESUME',prediction]),self.exchange,Mock())
                called=[p['name'] for p in self.calls]
                self.assertNotIn('impulse_chat',called)
                self.assertEqual(called.count('impulse_session_respond'),int(prediction=='price'))
            self.assertEqual(train.call_args.kwargs['session'],'existing')

    def test_other_session(self):
        def mismatch(index,**plan):
            value=self.exchange(index,**plan)
            if plan['kind']=='call':value['output']['session_id']='different'
            return value
        out=resume_data(self.req,Mock(return_value='RESUME'),mismatch,Mock())
        self.assertEqual(len(self.calls),1)
        self.assertEqual(out['_receipt'],'waiting')

    def test_two_tables(self):
        with patch('dataset_resume.candidates',return_value=[{},{}]):
            out=resume_data(self.req,Mock(return_value='RESUME'),self.exchange,Mock())
            self.assertEqual(out['_receipt'],'waiting')
            self.assertEqual([p['name'] for p in self.calls],['impulse_session_pending_input','impulse_list_datasets'])

    def test_transfer_mismatch(self):
        def mismatch(index,**plan):
            value=self.exchange(index,**plan)
            if plan.get('name')=='impulse_dataset_upload_append':value['output']['received_bytes']=1
            return value
        table=dict(data=b'123',rows=100,targets=['cost'],columns=['a','cost'])
        with patch('dataset_resume.candidates',return_value=[table]):
            out=resume_data(self.req,Mock(side_effect=['RESUME','cost']),mismatch,Mock())
            self.assertEqual(out['_receipt'],'waiting')
            self.assertEqual(self.calls[-1]['name'],'impulse_dataset_upload_append')

    def test_review_no_payload(self):
        import mcp_review
        card,_=mcp_review.preview('https://example.org',dict(name='impulse_dataset_upload_append',
            arguments=dict(upload_id='abc',chunk_base64='YWJj')),None)
        self.assertNotIn('YWJj',str(card))
        self.assertIn('SHA-256',str(card))

    def test_existing_failure_is_closed_by_default(self):
        def read(i,**plan):
            if plan['kind']=='discover':return self.exchange(i,**plan)
            self.calls.append(plan)
            return dict(output=dict(session_id='existing',awaiting_user=False,status='failed',
                terminal=True,error_message='Run admission failed before execution',ml_model_attempt_count=0))
        out=resume_data(self.req,Mock(return_value='RESUME'),read,Mock())
        self.assertEqual(out['_receipt'],'failed')
        self.assertIn('before training',out['answer'])
        self.assertEqual([c['name'] for c in self.calls],['impulse_session_pending_input','impulse_chat_status'])

    def test_resume_active_is_read_only(self):
        def read(i,**plan):
            if plan['kind']=='discover':return self.exchange(i,**plan)
            self.calls.append(plan)
            return dict(output=dict(session_id='existing',awaiting_user=False,status='running'))
        with patch('dataset_resume.training_session') as monitor:
            resume_data(self.req,Mock(return_value='RESUME'),read,Mock())
            self.assertEqual(monitor.call_args.kwargs,dict(session='existing'))
            self.assertEqual(len(self.calls),2)

    def test_separate_evaluation_requires_zero_attempts_and_verified_failure(self):
        req=dict(self.req,instruction=self.req['instruction']+', if it failed before training start one separate evaluation')
        table=dict(data=b'123',rows=100,targets=['cost'],columns=['a','cost'])
        def read(i,**plan):
            if plan['kind']=='discover':return self.exchange(i,**plan)
            outputs={'impulse_session_pending_input':dict(session_id='existing',awaiting_user=False),
                'impulse_chat_status':dict(session_id='existing',status='failed',terminal=True,
                    error_message='Run admission failed before execution',ml_model_attempt_count=count),
                'impulse_list_datasets':dict(items=[dict(name='North Ridge',id='a'*36,status='ready',size=3,rows=100,columns=2)])}
            return dict(output=outputs[plan['name']])
        for count in (None,1,0):
            with patch('dataset_resume.candidates',return_value=[table]),patch('dataset_resume.training_session',return_value=dict(answer='done')) as train:
                resume_data(req,Mock(side_effect=['RESUME','cost']),read,Mock())
                self.assertEqual(train.call_count,int(count==0))
