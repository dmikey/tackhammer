import os
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4
import agent_mcp,engine,project_agent,site_preview,tool_reply,turn_planner
from urllib.request import build_opener,ProxyHandler

goal='Can you write me a NodeJS server, that says Hello World?'

class Response(unittest.TestCase):
    def test_access(self):
        for server in ['Impulse','Atlas Office']:
            request=dict(_interactive=True,operation='chat',mode='Automatic',root='',mcp_servers=[server],
                         mcp_keys=['key'],network_allowed=True,permissions='Auto',
                         instruction=f'can you use the {server} mcp tools?')
            with patch('agent_mcp.exchange',return_value=dict(count=2,names=['auth_status','write'])) as send, patch('engine.resident',side_effect=AssertionError('Unexpected model call')):
                r=engine.handle(request)
                self.assertEqual(r['answer'],f'Yes, I can use {server}.')
                self.assertEqual(send.call_count,1)
                self.assertEqual(send.call_args.kwargs['kind'],'discover')
                self.assertEqual(r['mcp_context'],'key')

    def test_status(self):
        for raw,word in [('mode=authenticated\nemail=secret\nuser_id=secret','signed in'),
                         ('{"authenticated":false,"email":"secret"}','not signed in'),
                         ('{"status":"ok","user_id":"secret"}','couldn’t confirm')]:
            text=tool_reply.connection_reply('Demo','demo_auth_status',dict(output=raw))
            self.assertIn(word,text)
            self.assertNotIn('secret',text)

    def test_auth_receipt(self):
        self.assertIsNone(tool_reply.connection_reply('Lab','session_status',dict(output='status=training')))
        tool=dict(name='demo_auth_status',schema=dict(properties={}),description='Check login',digest='digest')
        listing=dict(count=1,names=[tool['name']],tools=[tool])
        result=dict(output='mode=authenticated\nemail=private@example.invalid\nuser_id=secret',failed=False)
        req=dict(instruction='Call Demo demo_auth_status {}',_interactive=True,network_allowed=True,
                 permissions='Auto',mcp_servers=['Demo'],mcp_keys=['key'])
        with patch('agent_mcp.exchange',side_effect=[listing,result]) as send:
            reply=agent_mcp.route(req,None)
            self.assertIn('signed in',reply['answer'])
            self.assertNotIn('private',str(reply))
            self.assertNotIn('secret',str(reply))
            self.assertEqual(send.call_count,2)

    def test_scope(self):
        history=[dict(user=goal,assistant='Unverified')]
        req=dict(root='/tmp',history=history)
        for prompt in ['can you run this server?', 'you execute it','open it in the browser','is it running?']:
            self.assertEqual(turn_planner.plan(dict(req,instruction=prompt)).route,'review')
        self.assertEqual(project_agent.intent('can you run this serer?',req),'server')
        self.assertFalse(tool_reply.access_question('Can you use Demo tools to delete my account?', 'Demo'))
        for prompt in ['do not run this server','explain how to start it','you execute it','open it in the browser']:
            self.assertIsNone(project_agent.intent(prompt,dict(req,history=history+[dict(user='write a poem')])))
        self.assertEqual(project_agent.intent('you execute it',req),'server')

    @unittest.skipUnless(os.getenv('TACKHAMMER_GUEST'),'signed VM required')
    def test_live(self):
        with tempfile.TemporaryDirectory() as root:
            history=[]
            self.addCleanup(site_preview.stop)
            session=str(uuid4())
            def turn(user,owner=session):
                r=engine.handle(dict(operation='chat',mode='Automatic',root=root,session_id=owner,
                    instruction=user,history=history.copy(),permissions='Auto',network_allowed=True,_interactive=True))
                if owner==session:history.append(dict(user=user,assistant=r['answer']))
                return r
            for user in [goal,'can you run this serer?', 'you execute it','open it in the browser']:
                r=turn(user)
                self.assertTrue(r.get('verified'),r)
                with build_opener(ProxyHandler({})).open(r['preview_url'],timeout=10) as res:
                    self.assertEqual((res.status,res.read()),(200,b'Hello World'))
            self.assertFalse(turn('open it in the browser',str(uuid4())).get('preview_url'))
            self.assertTrue(turn('is it running?').get('verified'))
            self.assertIn('stopped',turn('stop the server')['answer'])
            self.assertIsNone(site_preview._current)
            expired=turn('open it in the browser')
            self.assertFalse(expired.get('preview_url'))
            self.assertIn('No responding preview',expired['answer'])
