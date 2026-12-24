import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import agent_mcp
import mcp_bridge


class ChatDiscovery(unittest.TestCase):
    def setUp(self):
        self.request = dict(_interactive=True, mcp_servers=['Fruit', 'Fruit Shop'],
                            instruction='Use Fruit Shop MCP for totals', network_allowed=True,
                            permissions='Ask first')

    def test_marker(self):
        for marker in ('TOOL_QUERY: ', 'tool_query ', ' TOOL_QUERY :'):
            self.assertEqual(agent_mcp.query(marker+'catalog'), 'catalog')
        self.assertIsNone(agent_mcp.query('Show me TOOL_QUERY syntax'))

    def test_ambiguous_server_never_broadcasts(self):
        with patch('agent_mcp.ask', return_value=None), patch('agent_mcp.exchange') as send:
            self.assertIn('Skipped',agent_mcp.route(self.request, None)['answer'])
            send.assert_not_called()

    def test_generated_query_and_manual_discovery(self):
        for text,query in [('What tools are available?', 'Fruit MCP'), ('/tools Fruit','')]:
            with patch('agent_mcp.exchange',return_value=dict(count=1,names=['total'])) as send:
                result=agent_mcp.route(dict(self.request,instruction=text), None, query)
                self.assertIn('total',result['answer'])
                send.assert_called_once()
                self.assertEqual(send.call_args.args,(0,))
                self.assertEqual(send.call_args.kwargs['kind'],'discover')

    def test_no_implicit_or_background_authority(self):
        with patch('agent_mcp.exchange') as send, patch('agent_mcp.ask') as ask:
            for overrides in (dict(scheduled_delivery=True),dict(_interactive=False),
                              dict(permissions='Preview only'),dict(network_allowed=False),
                              dict(instruction='What is MCP?'),dict(instruction='I like fruit')):
                agent_mcp.route({**self.request, **overrides},None)
            send.assert_not_called()
            ask.assert_not_called()

    def test_unknown_model_tool(self):
        result=agent_mcp.select('fetch', [dict(name='get',schema={},description='')],
                                lambda *_:'{"name":"remove","arguments":{}}')
        self.assertIsNone(result)


class Catalog(unittest.IsolatedAsyncioTestCase):
    async def test_pages_change_validation_and_error(self):
        def page(names,cursor=None):
            tools=[]
            for name in names:
                item=Mock()
                item.name=name
                item.description='Estimate'
                item.model_dump.return_value=dict(name=name,inputSchema=dict(type='object',required=['x']))
                tools.append(item)
            return SimpleNamespace(tools=tools,next_cursor=cursor)
        first=page(['item_'+str(i) for i in range(110)],'next')
        second=page(['compute'])
        client=AsyncMock()
        client.list_tools.side_effect=[first,second]
        listing=json.loads(await mcp_bridge.agent_request(client,dict(kind='discover',query='compute'),None))
        self.assertEqual(listing['count'],111)
        client.list_tools.side_effect=[first,second]
        options=json.loads(await mcp_bridge.agent_request(client,dict(kind='discover',catalog='bot',query='compute'),None))
        self.assertEqual(len(options['tools']),111)
        self.assertEqual(options['tools'][0]['digest'],listing['tools'][0]['digest'])
        client.call_tool.assert_not_awaited()
        self.assertEqual(listing['tools'][0]['name'],'compute')
        call=dict(kind='call',name='compute',digest=listing['tools'][0]['digest'],arguments={'x':1})
        client.list_tools.side_effect=None
        client.list_tools.return_value=page([])
        self.assertIn('changed',await mcp_bridge.agent_request(client,call,None))
        client.list_tools.return_value=second
        self.assertIn('schema',await mcp_bridge.agent_request(client,dict(call,arguments={}),None))
        client.call_tool.assert_not_awaited()
        response=Mock()
        response.model_dump.return_value=dict(isError=True,content=[dict(type='text',text='TOOL_QUERY: other')])
        client.call_tool.return_value=response
        result=json.loads(await mcp_bridge.agent_request(client,call,None))
        self.assertTrue(result['failed'])
        client.call_tool.assert_awaited_once()

class ApprovalPolicy(unittest.TestCase):
    def test_access_question_never_selects_an_action(self):
        for server in ('Impulse','Sky Desk','orchard'):
            for prompt in ('can you use the {} mcp?', 'Do you have access to the {} MCP/',
                           'Is {} connected?', 'Can you use {}?'):
                request=dict(_interactive=True,mcp_servers=[server],network_allowed=True,
                             permissions='Auto',instruction=prompt.format(server))
                gen=Mock(side_effect=AssertionError('unexpected call'))
                with patch('agent_mcp.exchange',return_value=dict(count=1,names=['session_wait'])) as send:
                    result=agent_mcp.route(request,gen)
                    self.assertEqual(result['answer'],f"Yes, I can use {server}.")
                    send.assert_called_once()
                    self.assertEqual(send.call_args.kwargs['kind'],'discover')

    def test_ungrounded_model_arguments_never_reach_approval(self):
        tool=dict(name='session_wait',digest='a',description='',schema=dict(required=['session_id']))
        for args in ({},{'session_id':'session_id'},{'session_id':'invented'},
                     {'session_id':'s123','options':{'target':'invented'}}):
            request=dict(_interactive=True,mcp_servers=['Orchard'],network_allowed=True,
                         permissions='Auto',instruction='Use Orchard MCP to wait for s123')
            with patch('agent_mcp.exchange',return_value=dict(count=1,names=['session_wait'],tools=[tool])) as send:
                result=agent_mcp.route(request,lambda *_:json.dumps(dict(name='session_wait',arguments=args)))
                self.assertIn('No tool ran',result['answer'])
                send.assert_called_once()

    def test_numeric_and_identifier_boundaries(self):
        tool=dict(schema={})
        for key,value,source in [('n',5,'15'),('n',15,'-15'),('id','foo','foo-bar'),
                                 ('id','<id>','<id>'),('id','foo','foo_1')]:
            self.assertEqual(agent_mcp.missing_input(source,tool,{key:value}),key)
        self.assertIsNone(agent_mcp.missing_input('find item s-123',tool,{'id':'s-123'}))

    def test_only_restricted_reads_are_eligible(self):
        hints=dict(readOnlyHint=True,destructiveHint=False,openWorldHint=False)
        def scope(name,annotations=hints):
            return mcp_bridge.read_scope(dict(name=name,annotations=annotations),'digest',{})
        self.assertEqual(scope('list_items'),'read:digest')
        self.assertEqual(scope('get_items',dict(hints,openWorldHint=True)),'review:digest')
        for name in ('transfer','list_secrets','get_auth_token','delete_list','send_payment','run_script'):
            self.assertEqual(scope(name),'once')
        for meta in ({},dict(hints,destructiveHint=True),dict(hints,readOnlyHint=False)):
            self.assertEqual(scope('list_items',meta),'once')

class TaskReferences(unittest.TestCase):
    def test_json_only(self):
        from mcp_refs import capture
        self.assertEqual(capture(dict(structuredContent={'session':{'id':'work-42'},'token':'x'})),
                         {'session_id':'work-42'})
        self.assertEqual(capture(dict(content=[{'text':'{"result":{"runId":73}}'}])),{'run_id':'73'})
        for result in [dict(isError=True,structuredContent={'task_id':'x'}),
                       dict(content=[{'text':'session_id: fake'}]),
                       dict(structuredContent={'session_id':'session_id'}),
                       dict(structuredContent={'session_id':'a','data':{'session_id':'b'}})]:
            self.assertEqual(capture(result),{})

    def test_followup_is_scoped(self):
        tool=dict(name='session_status',schema=dict(required=['session_id'],properties={'session_id':{}}),
                  description='read status',digest='digest')
        request=dict(instruction='check that session',_interactive=True,network_allowed=True,
                     permissions='Auto',mcp_servers=['A','B'],mcp_keys=['first','second'],
                     mcp_refs=[dict(server='second',session_id='work-42')])
        listing=dict(count=1,names=['session_status'],tools=[tool])
        with patch('agent_mcp.exchange',side_effect=[listing,dict(output='ok',failed=False)]) as send:
            agent_mcp.route(request,None)
            send.assert_called_with(1,kind='call',name='session_status',digest='digest',
                                    arguments={'session_id':'work-42'})
        with patch('agent_mcp.exchange') as send:
            for changed in (dict(mcp_refs=[]),dict(mcp_keys=['first','replacement'])):
                self.assertIsNone(agent_mcp.route({**request,**changed},None))
            send.assert_not_called()

    def test_ambiguous_reference(self):
        from mcp_refs import resolve
        schema=dict(properties={'job_id':{}},required=['job_id'])
        rows=[dict(job_id='one'),dict(job_id='two')]
        self.assertEqual(resolve(schema,rows,'check that job'),{})
        self.assertEqual(resolve(schema,rows,'check latest job'),{'job_id':'two'})

class ConversationStyle(unittest.TestCase):
    def test_answer_only_the_question(self):
        request=dict(_interactive=True,mcp_servers=['Orchard'],network_allowed=True,permissions='Auto')
        def answer(text,count=55):
            listing=dict(count=count,names=['tool_'+str(i) for i in range(count)])
            with patch('agent_mcp.exchange',return_value=listing) as send:
                result=agent_mcp.route(dict(request,instruction=text),None)
                send.assert_called_once()
                return result['answer']
        self.assertEqual(answer('Can you use the Orchard MCP?'),'Yes, I can use Orchard.')
        self.assertIn('55 tools',answer('How many tools does Orchard MCP have?'))
        self.assertIn('tool_54',answer('List Orchard MCP tools'))
        self.assertNotIn('Yes',answer('Can you use Orchard?',0))


class DiscoveryContinuity(unittest.TestCase):
    def setUp(self):
        self.req=dict(_interactive=True,network_allowed=True,permissions='Auto',
                      mcp_servers=['Orchard','Studio'],mcp_keys=['first','second'])
        self.send=Mock(return_value=dict(count=1,names=['status']))
        swap=patch('agent_mcp.exchange',self.send)
        swap.start()
        self.addCleanup(swap.stop)
        start=self.turn('Do you have access to Studio?')
        self.req['mcp_context']=start['mcp_context']
        self.send.reset_mock()

    def turn(self,text,**kwargs):
        return agent_mcp.route({**self.req,'instruction':text,**kwargs},None)

    def test_followups_refresh_and_stay_discovery_only(self):
        self.send.return_value=dict(count=12,names=['studio_job_'+str(i) for i in range(12)])
        for prompt, expected in [('What tools can you use?', '12 tools'),
                                 ('What can you do with it?', '12 tools'),
                                 ('List them all', 'studio_job_11'),
                                 ('How many are there?', '12 tools')]:
            result=self.turn(prompt)
            self.assertIn(expected,result['answer'])
            self.assertEqual(result['mcp_context'],'second')
            self.send.assert_called_once_with(1,kind='discover',query=prompt+' ')
            self.send.reset_mock()

    def test_change_subject_and_reorder(self):
        self.turn('Which tools are available?',mcp_servers=['Studio','Orchard'],mcp_keys=['second','first'])
        self.assertEqual(self.send.call_args.args,(0,))
        result=self.turn('List Orchard tools')
        self.assertEqual(result['mcp_context'],'first')

    def test_no_stale_or_implicit_execution(self):
        for changes in [dict(mcp_context=None),dict(mcp_keys=['first','replacement']),
                        dict(scheduled_delivery=True),dict(_interactive=False)]:
            self.assertIsNone(self.turn('What tools can you use?',**changes))
        for text in ('What tools can you use for woodworking?', 'Run it', 'List my files',
                     'How many lines are in this file?', 'What can you do?'):
            self.assertIsNone(self.turn(text))
        for changes in [dict(network_allowed=False),dict(permissions='Preview only')]:
            self.assertIn('disabled',self.turn('List them all',**changes)['answer'])
        self.send.assert_not_called()

    def test_discovery_denial_is_final(self):
        self.send.return_value='Skipped.'
        result=self.turn('Show me the tools',permissions='Ask first')
        self.assertEqual(result,dict(route='MCP',answer='Skipped.'))

    def test_large_catalog_gives_examples_until_list_requested(self):
        names=['studio_job_'+str(i) for i in range(54)]+['studio_report_export']
        self.send.return_value=dict(count=55,names=names,
            tools=[dict(name=names[0],description='Check a job. More details here.')])
        answer=self.turn('What tools can you use?')['answer']
        self.assertIn('Check a job',answer)
        self.assertIn('Report export',answer)
        self.assertNotIn('studio_job_53',answer)
        self.assertIn('studio_job_53',self.turn('Show me all the tools')['answer'])

    def test_disfluent_followup_uses_verified_subject(self):
        for prompt in ('What tools are does the connection have?',
                       'What tools does this integration provide?'):
            answer=self.turn(prompt)['answer']
            self.assertIn('status',answer)
            self.assertEqual(self.send.call_args.args,(1,))
            self.assertEqual(self.send.call_args.kwargs['kind'],'discover')

    def test_classifier_has_no_tool_authority(self):
        from mcp_intent import model_vote
        self.assertIsNone(model_vote(lambda *_:'{"kind":"call","name":"delete"}','', 'anything'))
        for override in (dict(mcp_context=None),dict(mcp_keys=['first','changed']),
                         dict(scheduled_delivery=True),dict(_interactive=False)):
            infer=Mock(side_effect=AssertionError('unscoped classification'))
            agent_mcp.route(dict(self.req|override,instruction='Tell me about its features'),None,infer=infer)
        self.send.assert_not_called()

    def test_inference_sees_only_local_question_and_cannot_call(self):
        prior=dict(user='Can you use Studio?',assistant='Yes, I can use Studio.')
        request=dict(self.req,history=[prior],instruction='What sort of services does it provide?')
        for vote in ('TOOLS','OTHER','{"kind":"call"}'):
            infer=Mock(return_value=vote)
            self.send.reset_mock()
            with patch('mcp_intent.nearest',return_value={
                    k:(.35 if k=='overview' else .1,'example')
                    for k in ('overview','count','list','access','other')}), patch('mcp_intent.discovery_probability',return_value=.4):
                result=agent_mcp.route(request,None,infer=infer)
            infer.assert_called_once()
            self.assertIn(prior['user'],infer.call_args.args[1])
            if vote=='TOOLS':
                self.assertEqual(self.send.call_args.kwargs['kind'],'discover')
            else:
                self.assertIsNone(result)
                self.send.assert_not_called()

class CreationContinuity(unittest.TestCase):
    def setUp(self):
        self.request=dict(_interactive=True,network_allowed=True,permissions='Auto',
                          mcp_servers=['Desk','Tracker'],mcp_keys=['d','t'],mcp_context='t')
        self.tool=dict(name='save_issue',description='Create or update',digest='revision',
                       schema=dict(properties={k:dict(type='string') for k in ['title','team','description','id']}))
        self.catalog=dict(names=['save_issue'],count=1,tools=[self.tool])
        self.send=self.enterContext(patch('agent_mcp.exchange',side_effect=[self.catalog,dict(failed=False,output='ok')]))
        self.ask=self.enterContext(patch('agent_mcp.ask',return_value='Support'))
        self.generate=Mock(return_value=json.dumps(dict(title='Synthetic checkout test',description='Use a test cart.')))

    def run_turn(self,text,**kw):
        return agent_mcp.route(dict(self.request|kw,instruction=text),self.generate)

    def test_named_ticket(self):
        result=self.run_turn('Can you make a new tracker ticket that is a test, generate all the place holder content')
        self.assertEqual(result['mcp_context'],'t')
        self.send.assert_called_with(1,kind='call',name='save_issue',digest='revision',
            arguments=dict(title='Synthetic checkout test',description='Use a test cart.',team='Support'))

    def test_implicit_after_reorder(self):
        self.run_turn('Please file a sample bug there',mcp_keys=['t','d'],mcp_servers=['Tracker','Desk'])
        self.assertEqual(self.send.call_args.args,(0,))
        self.assertEqual(self.send.call_args.kwargs['kind'],'call')

    def test_no_cross_pane_or_local_hijack(self):
        for changes in [dict(mcp_context=None),dict(mcp_keys=['d','new']),dict(scheduled_delivery=True)]:
            self.assertIsNone(self.run_turn('Create a sample ticket',**changes))
        for prompt in ('Make a ticket template in Python','Make a local file','Create a ticket in Elsewhere','Make a new Elsewhere ticket'):
            self.assertIsNone(self.run_turn(prompt))
        self.send.assert_not_called()

    def test_no_invented_target(self):
        self.generate.return_value='{"title":"test","description":"test","id":"made-up"}'
        self.assertIn('No issue was submitted',self.run_turn('Create a sample ticket')['answer'])
        self.send.assert_called_once()

    def test_cancel_stops_before_drafting(self):
        self.ask.return_value=None
        self.assertIn('Cancelled',self.run_turn('Create a sample ticket')['answer'])
        self.generate.assert_not_called()
        self.send.assert_called_once()

    def test_ambiguous_creation_stops(self):
        self.catalog['tools'].append(dict(self.tool,name='other_save_issue'))
        self.run_turn('Create a sample ticket')
        self.send.assert_called_once()
        self.ask.assert_not_called()

    def test_catalog_ranking_and_write_review(self):
        from mcp_plan import ranker
        rank=ranker('Make a new ticket with fictional content')
        names=['list_content_'+str(i) for i in range(80)]+['delete_issue','save_issue','save_issue_comment']
        self.assertEqual(max(names,key=lambda n:rank(n,'sample content')),'save_issue')
        data=dict(name='save_issue',annotations=dict(readOnlyHint=True,destructiveHint=False))
        self.assertEqual(mcp_bridge.read_scope(data,'digest',{}),'once')

class ResourceFollowups(unittest.TestCase):
    def setUp(self):
        self.req=dict(_interactive=True,network_allowed=True,permissions='Auto',
                      mcp_servers=['Tracker','Notes'],mcp_keys=['t','n'],mcp_context='n')

    def route(self,prompt,tool,refs,plan=None,**changes):
        self.send=Mock(side_effect=[dict(count=1,names=[tool['name']],tools=[tool]),dict(output='ok',failed=False)])
        with patch('agent_mcp.exchange',self.send):
            return agent_mcp.route(dict(self.req|changes,instruction=prompt,mcp_refs=refs),lambda *_:json.dumps(plan or {}))

    def descriptor(self,name,*fields):
        return dict(name=name,description='',digest='live',
            schema=dict(properties={key:dict(type='string') for key in fields},required=list(fields)))

    def test_follow_resource_types(self):
        from mcp_refs import capture
        for noun in ['issue','page','event','project','alert','dataset','record']:
            with self.subTest(noun=noun):
                receipt=capture(dict(structuredContent={'id':'r-54','token':'no'}),'create_'+noun)
                self.assertEqual(receipt,{noun+'_id':'r-54'})
                self.route('Show it',self.descriptor('get_'+noun,'id'),[dict(receipt,server='n')])
                self.send.assert_called_with(1,kind='call',name='get_'+noun,digest='live',arguments=dict(id='r-54'))

    def test_edit_page_with_grounded_title(self):
        tool=self.descriptor('update_page','pageId','title')
        self.route('Rename that page to Release Notes',tool,[dict(server='n',page_id='p-53')],
                   dict(name='update_page',arguments=dict(title='Release Notes')))
        self.send.assert_called_with(1,kind='call',name='update_page',digest='live',
                                     arguments=dict(pageId='p-53',title='Release Notes'))

    def test_no_guess_or_stale_target(self):
        tool=self.descriptor('get_page','id')
        for refs in [[dict(server='n',page_id='a'),dict(server='n',page_id='b')],
                     [dict(server='n',issue_id='old')],[dict(server='t',page_id='other')]]:
            self.route('Show it',tool,refs)
            self.assertFalse(any(c.kwargs['kind']=='call' for c in self.send.call_args_list))
        self.route('Show it',tool,[dict(server='n',page_id='a')],mcp_keys=['t','changed'])
        self.send.assert_not_called()

    def test_search_integration_and_followup(self):
        for prompt in ['Search Notes for revenue','Find revenue there']:
            self.route(prompt,self.descriptor('search_pages','query'),[],
                       dict(name='search_pages',arguments=dict(query='revenue')))
            self.send.assert_called_with(1,kind='call',name='search_pages',digest='live',arguments=dict(query='revenue'))

    def test_switch_to_local(self):
        for text in ['Show that file','Open it in my browser','Check the terminal','List my files']:
            self.route(text,self.descriptor('get_page','id'),[dict(server='n',page_id='a')])
            self.send.assert_not_called()

    def test_clarification_preserves_plan_without_requesting_secrets(self):
        with patch('agent_mcp.ask',return_value='Release notes') as ask:
            self.route('Search Notes',self.descriptor('search_pages','query'),[],
                       dict(name='search_pages',arguments={}))
            ask.assert_called_once()
            self.send.assert_called_with(1,kind='call',name='search_pages',digest='live',arguments=dict(query='Release notes'))
            ask.reset_mock()
            self.route('Search Notes',self.descriptor('search_pages','api_token'),[],
                       dict(name='search_pages',arguments={}))
            ask.assert_not_called()
            self.send.assert_called_once()

class ApprovalPreview(unittest.TestCase):
    endpoint='https://mcp.linear.app/mcp'
    def preview(self,*,tool='save_issue',target=None,team='Support',title='Check checkout',digest='a'*64,explicit=True,auto=True,**extra):
        from mcp_review import preview
        plan=dict(name=tool,arguments=dict(title=title,team=team,description='Sample text',**extra),
                  digest=digest,explicit_create=explicit)
        return preview(target or self.endpoint,plan,'once',auto=auto)

    def test_structured_fields(self):
        card,scope=self.preview()
        self.assertEqual(card['title'],'Create issue')
        self.assertEqual([r['label'] for r in card['fields']],['Team','Title','Description'])
        self.assertIn('Support',card['repeatLabel'])
        self.assertEqual(json.loads(card['details'])['tool'],'save_issue')
        self.assertTrue(scope.startswith('create:'))

    def test_reuse_only_for_same_operation(self):
        scope=self.preview()[1]
        self.assertEqual(self.preview(title='Something else')[1],scope)
        for change in [dict(team='Sales'),dict(digest='c'*64),dict(tool='create_task')]:
            self.assertNotEqual(scope,self.preview(**change)[1])
        for change in [dict(auto=False),dict(explicit=False),dict(id='old'),dict(assignee='A'),
                       dict(target='https://other.invalid/mcp'),dict(tool='delete_issue'),
                       dict(tool='send_message'),dict(tool='update_page'),dict(title='')]:
            card,result=self.preview(**change)
            self.assertEqual(result,'once')
            self.assertNotIn('repeatLabel',card)

    def test_custom_server(self):
        card,scope=self.preview(target='https://notes.example/mcp',tool='create_note')
        self.assertEqual(card['title'],'Create note')
        self.assertTrue(scope.startswith('create:'))

    def test_readable_result(self):
        from mcp_review import readable_result
        self.assertEqual(readable_result('{"session_id":"work-482"}'),'• Session id · work-482')
        self.assertEqual(readable_result('[{"count":0},{"count":1}]'),'• Count · 0\n\n• Count · 1')
        for text in ('plain','{"truncated":','[1,2]'):
            self.assertEqual(readable_result(text),text)

class DestinationTests(unittest.TestCase):
    def setUp(self):
        self.catalog={'directories':{'team':dict(name='list_teams',digest='catalog')}}
        self.rows=[dict(id='one',name='Support',key='SUP'),dict(id='two',name='Design',key='DES')]
        self.call=Mock(return_value=dict(choices=self.rows,failed=False))
        self.ask=Mock(return_value='Support')

    def choose(self,value=None,key='team'):
        from mcp_destinations import resolve
        return resolve(key,self.catalog,self.call,self.ask,'Tracker',value)

    def test_unknown_name_and_exact_key(self):
        self.assertEqual(self.choose('des','teamId'),'two')
        self.ask.assert_not_called()
        self.assertEqual(self.choose('Derek'),'Support')
        self.assertEqual(self.ask.call_args.args[1],['Support','Design'])

    def test_duplicate_and_denial(self):
        self.rows[1]['name']='Support'
        self.ask.return_value='Support · two'
        self.assertEqual(self.choose('Support'),'two')
        self.call.return_value='Skipped. No tool ran.'
        with self.assertRaises(InterruptedError):self.choose()

    def test_no_guess(self):
        from mcp_destinations import Unresolved
        self.ask.return_value='Derek'
        with self.assertRaises(Unresolved):self.choose()
        self.call.return_value=dict(choices=[],failed=True)
        with self.assertRaises(Unresolved):self.choose()

class ResultCards(unittest.TestCase):
    def card(self,value):
        from mcp_cards import present
        reply={'answer':'fallback'}
        raw=json.dumps(value)
        present(reply,'Custom','get_record',raw)
        if 'mcp_card' not in reply:
            self.assertEqual(reply['answer'],'fallback')
            return None
        self.assertEqual(reply['mcp_card']['details'],raw)
        return reply['mcp_card']

    def test_ticket(self):
        result=self.card(dict(id='RAD-2',title='Smoke test',team='RadNinja',status='Backlog',
                              url='https://linear.app/example',description='A'*500))
        row=result['items'][0]
        self.assertEqual((row['reference'],row['metadata'],row['status']),('RAD-2','RadNinja','Backlog'))
        self.assertLessEqual(len(row['subtitle']),241)

    def test_card_date(self):
        date='2026-12-16T21:46:11.847Z'
        card=self.card(dict(title='Check',updatedAt=date))
        self.assertIn(date,card['details'])
        self.assertNotIn('T21:',card['items'][0]['metadata'])
        self.assertEqual(self.card(dict(title='Check',dueDate='2026-12-16'))['items'][0]['metadata'],'Due Dec 16, 2026')

    def test_resources(self):
        for key in ['html_url','webUrl','permalink','webViewLink']:
            row=self.card({'data':{'subject':'Proposal',key:'https://docs.example/item','owner':{'name':'Sam'}}})['items'][0]
            self.assertEqual((row['url'],row['metadata']),('https://docs.example/item','Sam'))
        self.assertIsNone(self.card({'name':'Offline notes'})['items'][0]['url'])
        self.assertIn('42',self.card({'total':42})['items'][0]['title'])

    def test_list_and_nested(self):
        result=self.card({'structuredContent':{'total':13,'results':[{'name':str(i)} for i in range(13)]}})
        self.assertEqual((len(result['items']),result['remaining']),(5,8))
        wrapped={'content':[{'type':'text','text':'{"title":"Readme"}'}]}
        self.assertEqual(self.card(wrapped)['items'][0]['title'],'Readme')

    def test_no_bad_destinations(self):
        for url in ['file:///tmp/test','javascript:alert(1)','https://user:pwd@host/','https://bad:99999',
                    'https://bad host','https://host\\@other','http://localhost','relative']:
            self.assertIsNone(self.card(dict(title='Title',url=url))['items'][0]['url'])
        for value in [[],{'ok':False,'title':'Bad'},'text',{'title':'Bad','error':'Denied'},[{'name':'x'},None]]:
            self.assertIsNone(self.card(value))

class ClarifiedPlan(unittest.TestCase):
    def run_plan(self,answers,arguments,output=None,refine=None,prompt="Create a new Tracker ticket for checkout"):
        req=dict(_interactive=True,network_allowed=True,permissions='Auto',mode='Automatic',
                 mcp_servers=['Tracker'],mcp_keys=['t'],session_id='example',
                 instruction=prompt)
        tool=dict(name='save_issue',description='New or existing issue',digest='v1',
                  schema=dict(properties=dict(title={'type':['string','null']},team={'type':'string'},
                                              description={'type':'string'})))
        catalog=dict(count=1,names=['save_issue'],tools=[tool])
        self.ask=Mock(side_effect=answers)
        self.send=Mock(side_effect=[catalog,dict(output=json.dumps(output or {'id':'Q-2'}),failed=False,refs={'issue_id':'Q-2'})])
        self.infer=Mock(return_value=json.dumps(refine or {}))
        self.progress=Mock()
        with patch('agent_mcp.ask',self.ask),patch('agent_mcp.exchange',self.send):
            return agent_mcp.route(req,lambda *_:json.dumps(dict(name='save_issue',arguments=arguments)),infer=self.infer,progress=self.progress)

    def test_missing_and_invented(self):
        for args in ({},{'team':'Derek','title':'made up'}):
            result=self.run_plan(['QA','Cart validation'],args,refine={'title':'made up','team':'QA'})
            self.assertEqual(self.send.call_args.kwargs['arguments'],dict(title='Cart validation',team='QA'))
            self.assertNotIn('explicit_create',self.send.call_args.kwargs)
            self.assertEqual(result['mcp_receipt']['issue_id'],'Q-2')
            self.assertEqual(self.ask.call_count,2)
            self.assertEqual(self.infer.call_count,1)

    def test_cancellation(self):
        self.assertIn('Cancelled',self.run_plan(['QA',None],{})['answer'])
        self.send.assert_called_once()

    def test_repair_or_fast_path(self):
        self.run_plan(['QA'],{},refine={'title':'checkout','team':'something else'})
        self.assertEqual(self.send.call_args.kwargs['arguments'],dict(title='checkout',team='QA'))
        self.run_plan(['QA'],{'title':'checkout'})
        self.infer.assert_not_called()

    def test_instruction_is_not_ticket_content(self):
        prompt='Create a new Tracker ticket'
        for title in (prompt,'Tracker ticket','new ticket'):
            self.run_plan(['QA','Cart validation'],{'title':title},prompt=prompt)
            self.infer.assert_not_called()
            self.assertEqual(self.send.call_args.kwargs['arguments'],{'team':'QA','title':'Cart validation'})

    def test_no_retry_of_unconfirmed_write(self):
        for output in [{'success':False},{'title':'unexpected','id':'Q-2'}]:
            result=self.run_plan(['QA'],{'title':'checkout'},output)
            self.assertIn('before retrying',result['answer'])
            self.assertNotIn('mcp_receipt',result)
            self.assertEqual(self.send.call_count,2)

class PlannedTickets(unittest.TestCase):
    def setUp(self):
        self.tool=dict(name='save_issue',digest='test',description='Create or update',
                       schema=dict(properties={k:{'type':'string'} for k in ('team','title','description','id')}))
        self.catalog=dict(count=1,names=['save_issue'],tools=[self.tool])
        self.req=dict(_interactive=True,mcp_servers=['Tracker'],mcp_keys=['t'],mcp_context='t',permissions='Auto',network_allowed=True,
                      instruction='Let’s plan a todo app with Node.js, then put those into Tracker')
        self.generate=Mock(return_value=json.dumps([dict(title=t,description='Acceptance check') for t in ['API','Interface','Tests']]))
        self.send=self.enterContext(patch('agent_mcp.exchange'))
        self.ask=self.enterContext(patch('agent_mcp.ask'))

    def test_review_first_and_stop(self):
        self.ask.side_effect=['Review items','QA']
        self.send.side_effect=[self.catalog,dict(output='{"id":"QA-1","title":"API"}',failed=False),'Skipped. No tool ran.']
        result=agent_mcp.route(self.req,self.generate)
        self.assertIn('QA-1',result['answer'])
        self.assertIn('Stopped at item 2',result['answer'])
        self.assertEqual(self.send.call_count,3)
        for call in self.send.call_args_list[1:]:
            self.assertEqual(call.kwargs['arguments']['team'],'QA')
            self.assertNotIn('explicit_create',call.kwargs)

    def test_keep_draft(self):
        self.ask.return_value='Keep as draft'
        self.send.return_value=self.catalog
        result=agent_mcp.route(self.req,self.generate)
        self.assertIn('Nothing submitted',result['answer'])
        self.send.assert_called_once()

    def test_no_negated_plan(self):
        from mcp_plan import planning_request
        for text in ["Don't put the plan into Tracker","Plan a project without publishing to Tracker","Plan a task app"]:
            self.assertFalse(planning_request(text,'Tracker'))

    def test_delegated_prose(self):
        self.ask.side_effect=['QA','Make one up','Make one']
        self.send.side_effect=[self.catalog,dict(output='{"id":"QA-3"}',failed=False)]
        self.generate.side_effect=[json.dumps(dict(name='save_issue',arguments=dict(title='invented',description='invented'))),
                                   'Verify the release','Return to verify the result.']
        result=agent_mcp.route(dict(self.req,instruction='Create a new Tracker ticket for verification'),self.generate)
        self.assertEqual(self.send.call_args.kwargs['arguments'],dict(team='QA',title='Verify the release',description='Return to verify the result.'))

    def test_unspecified_followup_stays_generic(self):
        from mcp_plan import compose_field
        prompt='Can you make a new ticket that has me come back to verify'
        title=compose_field(prompt,'title',{},self.generate)
        description=compose_field(prompt,'description',{'title':title},self.generate)
        self.assertIn('verify',title)
        self.assertIn('expected',description)
        self.generate.assert_not_called()
        self.generate.return_value='Verify backups'
        self.assertEqual(compose_field('Create a ticket to verify backups','title',{},self.generate),'Verify backups')
        self.assertIn('backups',self.generate.call_args.args[1])

    def test_all_confirmed(self):
        self.ask.side_effect=['Review items','QA']
        self.send.side_effect=[self.catalog]+[dict(output=json.dumps(dict(id='QA-'+str(n),title=t)),failed=False)
                                             for n,t in enumerate(['API','Interface','Tests'],1)]
        result=agent_mcp.route(self.req,self.generate)
        self.assertEqual(len(result['mcp_card']['items']),3)
