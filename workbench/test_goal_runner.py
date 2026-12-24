from unittest import TestCase
from unittest.mock import Mock,patch
import json
from goal_runner import batch
from goal_ledger import Plan


class Interrupted(BaseException):pass


class Recovery(TestCase):
    def setUp(self):
        self.req=dict(session_id='thread',mcp_keys=['connection'],mcp_servers=['Tracker'])
        self.tool=dict(name='save_issue',digest='digest')
        self.items=[dict(team='QA',title='Feature '+str(i),description='Test '+str(i)) for i in range(3)]
        self.remote={}
        self.saved=[]
        self.send=Mock(side_effect=self.exchange)
        self.send.checkpoint=self.save
        self.stop='confirmed'

    def save(self,record):
        self.saved.append(record)
        if record['phase']=='ready' and record['done']=='1' and self.stop=='confirmed':
            raise Interrupted()
        return True

    def exchange(self,index,**call):
        if call['kind']=='discover':return dict(tools=[self.tool])
        self.assertEqual(call['name'],'save_issue')
        item=call['arguments']
        self.assertNotIn(item['title'],self.remote)
        ref='T-'+str(len(self.remote)+1)
        row=dict(item,identifier=ref,url='https://example.org/'+ref)
        self.remote[item['title']]=row
        if self.stop=='uncertain':raise Interrupted()
        return dict(output=json.dumps(row),failed=False)

    def check(self,exchange,index,ref,item):
        row=self.remote.get(item['title'])
        return row if row and row['description']==item['description'] and ref in (None,row['identifier']) else None

    def run_batch(self,**kw):
        with patch('goal_runner.readback',self.check):
            return batch(self.req,0,self.send,lambda _:None,**kw)

    def interrupt(self):
        with self.assertRaises(Interrupted):
            self.run_batch(tool=self.tool,items=self.items,goal='Test a plan')
        self.stop=None
        return self.saved[-1]

    def test_restore_confirmed_and_uncertain(self):
        for phase in ['confirmed','uncertain']:
            self.setUp()
            self.stop=phase
            record=self.interrupt()
            result=self.run_batch(record=record)
            self.assertTrue(result['verified'])
            self.assertEqual(len(self.remote),3)
            self.assertEqual(Plan.load(self.saved[-1]['snapshot']).phase,'complete')
            self.assertTrue(self.run_batch(record=self.saved[-1])['verified'])

    def test_refuse_changed_or_unknown(self):
        record=self.interrupt()
        for change in [dict(thread='other'),dict(server='wrong'),dict(snapshot='{}')]:
            self.assertEqual(self.run_batch(record=dict(record,**change))['_receipt'],'waiting')
        self.remote.clear()
        self.assertEqual(self.run_batch(record=record)['_receipt'],'waiting')
        self.assertFalse(self.remote)

    def test_lost_write_cannot_be_replayed(self):
        self.stop='uncertain'
        record=self.interrupt()
        self.remote.clear()
        self.assertEqual(self.run_batch(record=record)['_receipt'],'waiting')
        self.assertFalse(self.remote)

    def test_progress_is_local_and_resume_scoped(self):
        from goal_context import progress_answer
        from intent_plan import resolve
        req=dict(self.req,operation='chat',_interactive=True,history=[dict(response_state='waiting')],
                 mcp_context='connection',mcp_refs=[self.interrupt()],instruction='Where did we leave off?')
        progress=progress_answer(req)
        self.assertIn('1 of 3',progress['answer'])
        self.assertNotIn('snapshot',progress['answer'])
        self.assertIsNone(progress_answer(dict(req,session_id='different')))
        resume=dict(req,instruction='Resume the interrupted plan')
        self.assertEqual(resolve(resume,None,Mock()).stage,'monitor')
        self.assertIsNone(resolve(dict(resume,session_id='different'),None,Mock()))
        self.assertIsNone(resolve(dict(resume,instruction='Go ahead'),None,Mock()))
