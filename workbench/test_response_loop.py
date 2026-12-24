import unittest
from unittest.mock import Mock,patch
import engine
from response_loop import Plan

class ResponseLoop(unittest.TestCase):
    def run_turn(self,op,value,text='Check it',focus='BRIEF'):
        progress=Mock()
        plan=Plan.begin(dict(operation=op,instruction=text),progress)
        out=plan.finish(value,progress,lambda q:(focus,.99))
        return out

    def test_evidence(self):
        for op,result,state in [
            ('chat',dict(answer='The server is running.'),'unconfirmed'),
            ('chat',dict(answer='I created the issue.'),'unconfirmed'),
            ('side',dict(answer='I sent it.'),'unconfirmed'),
            ('chat',dict(verified=False,created=['a.js']),'failed'),
            ('artifact',dict(artifact={'format':'docx'}),'proposed'),
            ('browser',dict(browser_goal='Open'),'waiting'),
            ('chat',dict(timer_reviewed=True),'waiting'),
            ('bash',dict(answer='Exit 1\nerror'),'failed'),
            ('bash',dict(answer='Exit 0\nok'),'verified'),
            ('chat',dict(route='Stopped',answer='Stopped'),'stopped'),
            ('chat',dict(route='MCP',_receipt='discovered'),'discovered'),
            ('chat',dict(route='MCP',_receipt='failed',mcp_card={'items':[]}), 'failed'),
            ('verify',dict(validation='not tested'),'observed'),
            ('botRun',dict(error='missing'),'failed'),
            ('table',dict(chart=[{'value':2}]),'observed'),
            ('chat',dict(verified=True,need_project=True),'waiting')]:
            with self.subTest(op=op,state=state):
                self.assertEqual(self.run_turn(op,result)['response_state'],state)
    def test_response(self):
        result=dict(route='MCP',_receipt='returned',answer='Demo · Jobs returned\n\nstatus=running\nuser_id=test\ntotal=3')
        for focus,content in [('COUNT','3 results'),('BRIEF','running'),('DETAIL','Total · 3')]:
            out=self.run_turn('chat',result,focus=focus)
            self.assertIn(content,out['answer'])
            self.assertNotIn('user_id',out['answer'])
        self.assertEqual(self.run_turn('chat',result,'Show raw JSON')['answer'],result['answer'])
    def test_no_replay(self):
        with patch('engine._handle',return_value=dict(answer='I sent the email.')) as run:
            r=engine.handle(dict(operation='chat',instruction='Send it',mode='Automatic'))
            run.assert_called_once()
            self.assertEqual(r['response_state'],'unconfirmed')
            self.assertNotIn('sent the email',r['answer'])

    def test_training_capability_across_turns(self):
        req=dict(operation='chat',root='',mode='Automatic',_interactive=True,
            mcp_servers=['Other','Demo'],mcp_keys=['k1','k2'],permissions='Auto',network_allowed=True)
        listing=dict(count=1,tools=[dict(name='start_session',description='Start a session for training and validation')])
        with patch('agent_mcp.exchange',return_value=listing) as exchange:
            for q in ['Can you train a model using Demo?', 'Can you train a model using it']:
                r=engine.handle(dict(req,instruction=q))
                self.assertIn('predict',r['answer'])
                self.assertEqual(r['response_state'],'discovered')
                self.assertEqual(r['mcp_context'],'k2')
                req.update(mcp_context=r['mcp_context'],history=[dict(user=q,assistant=r['answer'])])
            self.assertEqual(exchange.call_count,2)
            for call in exchange.call_args_list:
                self.assertEqual(call.args,(1,))
                self.assertEqual(call.kwargs['kind'],'discover')
            listing['tools']=[dict(name='training_status',description='Show training status')]
            self.assertIn('couldn’t confirm',engine.handle(dict(req,instruction=q))['answer'])
            req.update(network_allowed=False)
            self.assertIn('disabled',engine.handle(dict(req,instruction=q))['answer'])
            self.assertEqual(exchange.call_count,3)

    def test_training_ranking(self):
        import mcp_plan,tool_reply
        _,goal,query=tool_reply.capability(dict(instruction='Can you train a model using Example?',mcp_servers=['Example']))
        rank=mcp_plan.ranker(query)
        entries=[dict(name='dataset_upload_'+str(i),description='Upload one dataset') for i in range(30)]
        entries.append(dict(name='chat',description='Start a session for training, validation and forecasts'))
        top=sorted(entries,key=lambda t:rank(t['name'],t['description']),reverse=True)[:8]
        self.assertIn('predict',tool_reply.capability_reply('Example',goal,dict(tools=top)))
