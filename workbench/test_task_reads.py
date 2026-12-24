from unittest import TestCase
from unittest.mock import Mock
from task_reads import scoped,receipt,select
from autonomous_job import follow

class TaskReads(TestCase):
    def setUp(self):
        self.tool=dict(name='render_wait',read_only=True,digest='v1',schema=dict(required=['operation_id']))
        self.args=dict(operation_id='p-85')
    def test_scope(self):
        self.assertEqual(scoped(self.tool,dict(self.args,max_wait_seconds=10)),'operation_id:p-85')
        for arg in (dict(path='/tmp'),dict(max_wait_seconds=999),dict(filename='../x.json'),dict(session_id='other'),dict(cancel=True)):
            self.assertIsNone(scoped(self.tool,dict(self.args,**arg)))
        for name in ('delete_status','updateProgress','status_and_submit','cancel_wait','upload_results'):
            self.assertIsNone(scoped(dict(self.tool,name=name),self.args))
        self.assertIsNone(scoped(dict(self.tool,read_only=False),self.args))
    def test_collision(self):
        self.assertIsNone(receipt(self.args,'operation_id=other'))
        self.assertIsNone(receipt(self.args,'job_id=b'))
        self.assertEqual(receipt({},'info\noperation_id=p-85'),'operation_id:p-85')
    def test_stable_choice(self):
        self.assertEqual(select([self.tool,dict(self.tool,name='render_status')],'operation_id','status'),[self.tool])
    def test_result_check(self):
        for other,note,expected in [('x','Done','waiting'),('p-85','{"debug":true}','waiting'),('p-85','Ready','verified')]:
            exchange=Mock(side_effect=[dict(output=dict(self.args,status='done')),dict(output=dict(operation_id=other,summary=note))])
            result=follow(dict(instruction='Convert the video'),0,exchange,Mock(),
                dict(output=dict(self.args,state='queued',terminal=False)),
                [self.tool,dict(self.tool,name='render_result')],'server',origin=dict(name='encode'))
            self.assertEqual(result['_receipt'],expected)
            self.assertEqual([p.kwargs['name'] for p in exchange.call_args_list],['render_wait','render_result'])

    def test_restart_uses_live_integer_schema(self):
        from autonomous_job import resume
        schema=dict(required=['operationId'],properties={'operationId':{'type':'integer'}})
        reader=dict(self.tool,name='pollRender',schema=schema)
        saved=dict(reader,name='renderOutput')
        exchange=Mock(side_effect=[dict(tools=[reader,saved]),
             dict(output=dict(operationId=71,state='done')),dict(output=dict(operationId=71,summary='All set'))])
        request=dict(instruction='Check status',permissions='Auto',network_allowed=True,
                     mcp_context='server',mcp_keys=['elsewhere','server'],
                     mcp_refs=[dict(workflow='monitor',operation_id='71',server='server')],
                     history=[dict(response_state='waiting')])
        result=resume(request,exchange,None,Mock())
        self.assertEqual(result['_receipt'],'verified')
        self.assertEqual(exchange.call_args_list[0].kwargs['observe_key'],'operation_id')
        for call in exchange.call_args_list[1:]:
            self.assertEqual(call.args[0],1)
            self.assertEqual(call.kwargs['arguments'],{'operationId':71})

    def test_no_guessing_on_ambiguous_results(self):
        result=dict(output=dict(self.args,state='done',summary='success'))
        send=Mock(return_value=result)
        out=follow(dict(instruction='Track the export'),0,send,Mock(),
                   dict(output=dict(self.args,state='running')),
                   [self.tool,dict(self.tool,name='render_result'),dict(self.tool,name='render_output')],'s')
        self.assertEqual(out['_receipt'],'waiting')
        self.assertEqual(send.call_count,1)

    def test_no_unannotated_or_mutating_reader(self):
        for tool in (dict(self.tool,read_only=False,unannotated_read=True),
                     dict(self.tool,name='cancelOperationStatus')):
            self.assertIsNone(scoped(tool,self.args))
        self.assertIsNone(receipt({'operation_id':'a'},'{"operationId":"b"}'))
