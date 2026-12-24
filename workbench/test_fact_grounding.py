import json
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import fact_grounding as facts
from browser_agent import browse, navigation_search, select_browser


class CompoundIntent(unittest.TestCase):
    def test_queries(self):
        for prompt, expected in [
            ('Open google.com and search for “popcorn"', 'popcorn'),
            ('Please visit www.bing.com, then look up "C++ & Rust".', 'C++ & Rust'),
            ('Go to DuckDuckGo and find café tables', 'café tables'),
            ('Open youtube.com and search for “balloon flight”', 'balloon flight'),
            ('Browse reddit.com and search terrariums', 'terrariums'),
        ]:
            with self.subTest(prompt=prompt):
                goal=select_browser(prompt, True, None)
                self.assertEqual(list(parse_qs(urlsplit(goal).query).values()), [[expected]])

    def test_no_shortcuts(self):
        for text in ['Do not open google.com and search for frogs',
                     'Write a script to open google.com and search for frogs',
                     'Open google.com and search for my password',
                     'Open google.com and search for trams then click the ad',
                     'Open google.com and search for "rails" and send it',
                     'Open google.com.evil.org and search for whales']:
            self.assertIsNone(navigation_search(text))

    def test_verified_result(self):
        goal=navigation_search('Visit Google and search for hay bales')
        for body,title,valid in [('Google', 'Google', False),
                                 ('Unusual traffic', 'Hay bales', False),
                                 ('Hay bales for sale','Hay bales - Search', True)]:
            client=Mock()
            client.rpc.return_value={'tools':[]}
            client.call.side_effect=['opened',json.dumps(dict(title=title,text=body,
                controls=[dict(label='Local hay bales',role='link')]))]
            result=browse(goal, None, client)
            self.assertEqual('Results for' in result['answer'],valid)
            self.assertEqual(client.call.call_args_list[0].kwargs['text'],goal)


class References(unittest.TestCase):
    def request(self,text,**extra):
        return facts.propose(dict(instruction=text,operation='chat',network_allowed=True,
                                  permissions='Ask first',**extra),lambda _:None)

    def test_boundaries(self):
        for text in ['Who is my client?', 'What is this?', 'Who is our president?',
                     'What is the file name?', 'Who is Alex Smith without internet?']:
            self.assertIsNone(self.request(text))
        self.assertIsNone(self.request('Who is the mayor?', mode='Literal'))
        self.assertIsNone(self.request('Who is the mayor?', attachments=['resume']))
        with self.assertRaises(ValueError):
            facts.lookup(dict(instruction='Who is the mayor?'))

    @patch('fact_grounding.reference')
    def test_scope(self,ref):
        ref.side_effect=lambda name: ('April Evans','April Evans is the mayor of Green Valley.',{}) if name=='April Evans' else None
        self.assertNotIn('web_query',self.request('Who is mayor in 2026?'))
        result=self.request('Who is mayor in 2026?',history=[dict(user='Who is April Evans?')])
        self.assertEqual(result['web_query'],'Who is mayor in 2026 Green Valley')
        self.assertNotIn('web_query', self.request('Who is mayor in 2026?',history=[dict(user='Who is April Evans?',attachments=['x'])]))

    @patch('public_evidence.recall')
    def test_cache(self,recall):
        recall.return_value=dict(answer='Source\n\nThe otter is a mammal.',links=[{}])
        self.assertEqual(self.request('What kind of mammal is an otter?'),recall.return_value)
        recall.assert_called_once_with('otter')
        self.request('Who is the mayor of London?')
        recall.assert_called_once()

    @patch('web_search.search')
    def test_stale(self,search):
        search.return_value=dict(links=[{}],answer='Mayor of London\nA historical biography of the first mayor of London.')
        result=facts.lookup(dict(instruction='Who is mayor of London in 2026',online_approved=True))
        self.assertIn('couldn’t verify',result['answer'])

class ConversationDispatch(unittest.TestCase):
    def request(self,text,online=True):
        import engine
        return engine.handle(dict(operation='chat',mode='Automatic',_interactive=True,
            instruction=text,root='',permissions='Ask first',network_allowed=online,
            browser_page=False,history=[]))

    def test_compound_before_chat(self):
        prompt='Open google.com and search for “popcorn"'
        with patch('engine._handle',side_effect=AssertionError('lost compound request')):
            self.assertEqual(self.request(prompt)['browser_goal'],'https://www.google.com/search?q=popcorn')
            self.assertNotIn('browser_goal',self.request(prompt,False))

    @patch('public_evidence.recall',return_value=None)
    def test_independent_source(self,unused):
        with patch('fact_grounding.reference',return_value=('Otter','An otter is a mammal.',{'url':'https://example.org'})):
            response=self.request('What kind of mammal is an otter?',False)
        self.assertEqual(response['route'],'Offline Wikipedia')
        self.assertTrue(response['links'])

    def test_approval(self):
        with patch('web_search.search') as search:
            self.assertEqual(self.request('Who is the mayor of Paris?')['lookup_id'],'reference')
            self.assertNotIn('web_query',self.request('Who is the mayor of Paris?',False))
            search.assert_not_called()

    def test_offline_vector_readback(self):
        import tempfile
        from pathlib import Path
        import public_evidence as cache
        if cache.encoder() is None:
            self.skipTest('Bundled vector assets unavailable')
        with tempfile.TemporaryDirectory() as tmp, patch.object(cache,'DB',Path(tmp).resolve()/'cache.sqlite'):
            link=dict(title='Thermal insulation',url='https://example.org/insulation')
            cache.remember('thermal insulation',[('Thermal insulation reduces heat transfer between objects at different temperatures.',link)])
            with patch('web_search.search',side_effect=AssertionError('offline')):
                result=self.request('What is thermal insulation?',False)
            self.assertEqual(result['route'],'Local web cache')
            self.assertEqual(result['links'],[link])
