import numpy  # Load once before patch.dict restores sys.modules around mocked generation.
import json
from unittest import TestCase
from unittest.mock import patch,Mock
from types import SimpleNamespace
from browser_agent import page_followup,browse,result_link
import engine

class BrowserFollowups(TestCase):
    def test_continuity(self):
        prior=dict(user='What is on this page?',assistant='Some information',observation='BROWSER',response_state='observed')
        req=dict(operation='chat',history=[prior],mode='4B local',browser_page=True,permissions='Ask first',root='',network_allowed=True,_interactive=True)
        for prompt in ['What does the start argument default to?', 'Does it modify the input?', 'Open the reference result', 'What does map return on this page?', 'On this page, what does the function return?']:
            with self.subTest(prompt=prompt):
                with patch('engine._handle',side_effect=AssertionError('dropped browser context')):
                    self.assertEqual(engine.handle(dict(req,instruction=prompt))['browser_goal'],prompt)
        for prompt in ['Draft an email about it','What time is it?', 'Can you code this?', 'Where is my school?', 'When is my flight?', 'Is it going to rain today?', 'What is a graph?']:
            self.assertIsNone(page_followup(prompt,[prior]))
        for tags in [dict(origin_chat='a'),dict(response_state='failed'),dict(observation='FILES')]:
            self.assertIsNone(page_followup('Does it change?', [dict(prior,**tags)]))

    def test_grounded_click(self):
        c=Mock()
        c.rpc.return_value=dict(tools=[dict(name='browser_click')])
        controls=[dict(id=3,label='Account',role='button'),dict(id=14,label='Reference manual',role='a')]
        start=json.dumps(dict(host='search.example',title='Search',text='Results',controls=controls))
        end=json.dumps(dict(host='docs.example',title='Reference guide',text='Manual',controls=[]))
        c.call.side_effect=[start,'Click',end]
        tok=Mock()
        tok.decode.return_value='14'
        runtime=SimpleNamespace(generate=Mock(return_value={'ids':[1]}))
        with patch.dict('sys.modules',run=runtime):
            result=browse('Open the reference result',lambda _:(None,tok),c)
        self.assertIn('Reference guide',result['answer'])
        self.assertEqual(c.call.call_args_list[1].kwargs,dict(id=14))
        self.assertEqual(c.call.call_count,3)
        runtime.generate.assert_called_once()
        tok.decode.return_value='3'
        with patch.dict('sys.modules',run=runtime), self.assertRaises(ValueError):
            result_link('Click the reference result',dict(controls=controls+[dict(id=19,role='a',label='Reference index')]),lambda _:(None,tok))

    def test_ranked_selection(self):
        page=dict(controls=[dict(role='a',id=7,label='Rivers of the west'),dict(role='a',id=8,label='Coastal ecosystems')],
                  passages=[dict(kind='H1',body='Search Results'),dict(kind='H3',body='Coastal ecosystems'),dict(kind='H3',body='Rivers of the west')])
        tok=Mock()
        tok.decode.return_value='8'
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))):
            self.assertEqual(result_link('Open the second result',page,lambda _:(None,tok))['id'],7)
            for cmd in ['Open the third result','Click the coastal geology link','Open the coastal or rivers result']:
                with self.assertRaises(ValueError):
                    result_link(cmd,page,None)

    def test_prefer_evidence_to_echoed_question(self):
        from browser_agent import read_page
        page=dict(text='',passages=[dict(kind='H3',body='What does the function return?'),
                                  dict(kind='P',body='The function returns a list of updated records.')])
        tok=Mock()
        tok.decode.return_value='NONE'
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))):
            answer=read_page('What does the function return?',page,lambda _:(None,tok))
        self.assertIn('updated records',answer)

    def test_slow_result_only_retries_reads(self):
        c=Mock()
        c.rpc.return_value=dict(tools=[dict(name='browser_click')])
        start=json.dumps(dict(host='search.example',title='Search',text='',controls=[dict(id=2,role='a',label='Handbook')]))
        end=json.dumps(dict(host='docs.example',title='Handbook',text='Foreword',controls=[]))
        tok=Mock()
        tok.decode.return_value='2'
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))),patch('time.sleep'):
            def run():
                return browse('Open the handbook result',lambda _:(None,tok),c)
            c.call.side_effect=[start,ValueError('Navigation failed or is still loading.')]+[ValueError('Open a page and wait for it to load.')]*6+[end]
            self.assertIn('Handbook',run()['answer'])
            self.assertEqual([a.args[0] for a in c.call.call_args_list],['browser_snapshot','browser_click']+['browser_snapshot']*7)
            c.call.reset_mock()
            c.call.side_effect=[start,ValueError('Action cancelled or the page changed.')]
            with self.assertRaisesRegex(ValueError,'cancelled'):run()
            self.assertEqual(c.call.call_count,2)
            c.call.side_effect=[start,'Click',end.replace('Handbook','404 Not Found')]
            self.assertIn('unavailable',run()['answer'])

    def test_numeric_evidence_is_bound_to_snapshot(self):
        from browser_agent import read_page
        page=dict(title='Transit',text='',passages=[dict(kind='P',body='A day pass covers both ferries and buses.')])
        tok=Mock()
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))):
            tok.decode.return_value='1'
            self.assertIn('ferries',read_page('Does it cover buses?',page,lambda _:(None,tok)))
            tok.decode.return_value='0'
            self.assertIn('couldn’t confirm',read_page('Does it cover night buses?',page,lambda _:(None,tok)))

    def test_explanation_beats_example_for_general_question(self):
        from browser_agent import read_page
        page=dict(title='Parser',text='',passages=[dict(kind='P',body='The parser creates a list containing the extracted fields.'),
            dict(kind='P',body='In this example the parser generates a shopping list.')])
        tok=Mock()
        tok.decode.return_value='2'
        with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))):
            self.assertIn('extracted fields',read_page('What does the parser return?',page,lambda _:(None,tok)))

    def test_synthesis_retries_repeats_without_repeating_action(self):
        from browser_agent import page_reply
        prior={'question':'Which days?', 'answer':'The museum opens on weekends.'}
        evidence='The museum opens on weekends. Doors open at 9 each morning.'
        for initial in [prior['answer'],'The museum opens at 10.', 'Go to https://bad.example/museum.']:
            tok=Mock()
            tok.decode.side_effect=[initial,'Doors open at 9.']
            gen=Mock(return_value={'ids':[1]})
            self.assertEqual(page_reply('What time?', 'Museum',evidence,prior,None,tok,gen),'Doors open at 9.')
            self.assertEqual(gen.call_count,2)

    def test_explicit_quote(self):
        from browser_agent import page_reply
        self.assertEqual(page_reply('Quote the text verbatim','Title','Example text.',{},None,None,None),'Example text.')

    def test_prior_exchange_is_context_only(self):
        from browser_agent import read_page
        previous=dict(observation='BROWSER',user='What is this?',assistant='The schedule.')
        page=dict(title='Schedule',text='',passages=[dict(kind='P',body='The venue opens on Friday at noon.')])
        for prior,want in [(previous,True),(dict(previous,origin_chat='another'),False),(dict(previous,observation='FILES'),False)]:
            with patch.dict('sys.modules',run=SimpleNamespace(generate=lambda *args:dict(ids=[]))),patch('browser_agent.page_reply',return_value='Friday.') as reply:
                tok=Mock()
                tok.decode.return_value='1'
                read_page('When does it open?',page,lambda _:(None,tok),[prior])
                self.assertEqual(bool(reply.call_args.args[3]),want)

    def test_unsupported_answer_and_polarity(self):
        from browser_agent import page_reply
        gen=Mock(return_value={'ids':[1]})
        tok=Mock()
        tok.decode.return_value='UNKNOWN'
        self.assertIn('couldn’t confirm',page_reply('Where is parking?', 'Venue','Doors open at noon.',{},None,tok,gen))
        tok.decode.return_value='Yes, the doors open at noon.'
        self.assertEqual(page_reply('When do doors open?', 'Venue','Doors open at noon.',{},None,tok,gen),'The doors open at noon.')

    def test_transient_snapshot_failure(self):
        c=Mock()
        c.rpc.return_value=dict(tools=[])
        c.call.side_effect=[ValueError('A JavaScript exception occurred'),json.dumps(dict(title='Menu',text='New articles',controls=[]))]
        with patch('time.sleep'):
            self.assertIn('New articles',browse('snapshot',None,c)['answer'])
        self.assertEqual([x.args[0] for x in c.call.call_args_list],['browser_snapshot']*2)

    def test_discovery_is_bounded_and_read_only(self):
        from browser_agent import discover_more
        words=lambda s:set(s.lower().split())
        first='The filter collects suspended material.'
        next_step='Next, the filter releases clean water through the bottom outlet.'
        other='Next, the filter casing comes in three different colors.'
        prose=[first,next_step,other]
        with patch('browser_agent.page_reply',return_value='Clean water leaves through the outlet.') as answer:
            args=(first,{},[first],prose,prose,words,None,None,None)
            self.assertEqual(discover_more('What does the filter collect?',*args),first)
            answer.assert_not_called()
            result=discover_more('How does the filter work?',*args)
            answer.assert_called_once()
            self.assertIn('outlet',result)
            self.assertNotIn('colors',result)
            answer.return_value=first
            self.assertEqual(discover_more('How does the filter work?',*args),first)

    def test_discovery_does_not_invent_a_missing_result(self):
        from browser_agent import discover_more
        draft='I couldn’t confirm that on this page.'
        self.assertEqual(discover_more('Where is the ferry?',draft,{},[],[],[],set,None,None,None),draft)
