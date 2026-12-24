import unittest
from autonomous_job import resume
from goal_context import progress_answer


class Recovery(unittest.TestCase):
    def setUp(self):
        self.tool=dict(name='get_report',digest='v1',read_only=True,repeatable_read=True)
        self.record=dict(workflow='lookup',server='a',thread='t',name='get_report',digest='v1',arguments='{"id":"r1"}')
        self.request=dict(session_id='t',mcp_servers=['Reports'],mcp_keys=['a'],mcp_context='a',
                          recover_job=True,history=[dict(response_state='waiting')],mcp_refs=[self.record],
                          permissions='Auto',network_allowed=True)
        self.calls=[]

    def exchange(self,index,**plan):
        if plan['kind']=='discover':return dict(tools=[self.tool])
        self.calls.append(plan)
        return dict(failed=False,output='Report ready')

    def run_saved(self):
        return resume(self.request,self.exchange,None,None)

    def test_bound_read(self):
        self.assertEqual(self.run_saved()['_receipt'],'returned')
        self.assertEqual(self.calls,[dict(kind='call',name='get_report',digest='v1',arguments={'id':'r1'})])

    def test_invalid_scope(self):
        for key,value in [('session_id','other'),('mcp_keys',['b']),('network_allowed',False),
                          ('recover_job',False),('mcp_keys',['a','a'])]:
            original=self.request[key]
            self.request[key]=value
            self.assertIsNone(self.run_saved())
            self.request[key]=original
        self.assertFalse(self.calls)

    def test_changed_tool(self):
        for key,value in [('digest','v2'),('read_only',False),('repeatable_read',False)]:
            original=self.tool[key]
            self.tool[key]=value
            self.assertIsNone(self.run_saved())
            self.tool[key]=original
        self.assertFalse(self.calls)

    def test_no_arbitrary_payload(self):
        for payload in ['{"token":"hidden"}','{"id":"https://example.org"}','{"page":true}','[]']:
            self.record['arguments']=payload
            self.assertIsNone(self.run_saved())
        self.assertFalse(self.calls)

    def test_progress_never_executes(self):
        self.record.update(workflow='created_items',item_1='T-12')
        self.request.update(_interactive=True,operation='side',instruction='where were we?')
        self.assertIn('T-12',progress_answer(self.request)['answer'])
        self.request.update(mcp_context='different')
        self.assertIsNone(progress_answer(self.request))
