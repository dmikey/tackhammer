"""Exercise the browser operation emitted by the desktop composer, bypassing chat."""
import json
import unittest
from unittest.mock import Mock, patch, call
from urllib.parse import parse_qs, urlsplit

from browser_agent import browse


def page(*controls,host='example.org',heading=''):
    return json.dumps(dict(host=host,title=heading,text=heading,controls=controls,
                           headings=[heading] if heading else []))


def browser(*responses):
    client=Mock()
    client.rpc.return_value={'tools':[{'name':'browser_'+a} for a in ('open','snapshot','type','click')]}
    client.call.side_effect=responses
    return client


class Composer(unittest.TestCase):
    def test_direct_browser_operation(self):
        import engine
        for host in ['google.com','www.bing.com','duckduckgo.com','reddit.com','youtube.com']:
            for join in [' and search for ', ', then look up ', ' and then search ', ' then search for ']:
                for term in ['“popcorn"', '“popcorn”', '"popcorn"', 'popcorn']:
                    goal='https://'+host+join+term
                    with self.subTest(goal=goal):
                        client=browser('Opened',page(host=host,heading='Fresh popcorn recipes'))
                        with patch('browser_agent.Client',return_value=client),patch('browser_agent.decide',side_effect=AssertionError('lost the query')):
                            result=engine.handle(dict(root='',instruction=goal,operation='browser',mode='Automatic',
                                                      permissions='Ask first',network_allowed=True))
                        self.assertIn('Results for “popcorn”',result['answer'])
                        self.assertEqual(client.call.call_count,2)
                        url=urlsplit(client.call.call_args_list[0].kwargs['text'])
                        self.assertEqual(url.hostname.removeprefix('www.'),host.removeprefix('www.'))
                        self.assertEqual(list(parse_qs(url.query).values()),[['popcorn']])

    def test_no_false_success(self):
        for snap in [page(host='www.google.com',heading='Google'),
                     page(host='elsewhere.org',heading='Popcorn recipes'),
                     page(host='google.com',heading='No results for popcorn'),
                     page(host='google.com',heading='Popcorn captcha')]:
            client=browser('Opened',snap)
            self.assertNotIn('Results for',browse('https://google.com and search for popcorn',None,client)['answer'])

    def test_unknown_search_form(self):
        field=dict(id=1,role='searchbox',on=True,label='Search')
        button=dict(id=2,role='button',on=True,label='Search')
        client=browser('Opened',page(field,button),'typed',page(field,dict(button,id=7)),
                       'clicked',page(heading='River otters in Oregon'))
        result=browse('https://example.org and search for “river otters”',None,client)
        self.assertIn('Results for “river otters”',result['answer'])
        self.assertEqual(client.call.call_args_list,[call('browser_open',text='https://example.org'),
            call('browser_snapshot'),call('browser_type',id=1,text='river otters'),
            call('browser_snapshot'),call('browser_click',id=7),call('browser_snapshot')])

    def test_ambiguous_or_changed(self):
        field=dict(id=1,role='searchbox',on=True,label='Search')
        for snap in [page(field,dict(field,id=3)),page(field,host='other.org'),page(dict(field,on=False))]:
            client=browser('Opened',snap)
            result=browse('https://example.org and search for trees',None,client)
            self.assertNotIn('Results for',result['answer'])
            self.assertEqual(client.call.call_count,2)

    def test_rejected_query(self):
        for query in ['my password','"clouds" then send it','trees and click buy','private token']:
            client=browser()
            result=browse('https://google.com and search for '+query,None,client)
            client.call.assert_not_called()
            self.assertIn('No search',result['answer'])

    @patch('time.sleep')
    def test_redirect_read_only(self,sleep):
        client=browser('Opened',ValueError('Open a page and wait for it to load.'),
                       ValueError('Page changed.'),page(host='google.com',heading='Night sky telescopes'))
        result=browse('https://google.com and search for telescopes',None,client)
        self.assertIn('Results for',result['answer'])
        self.assertEqual([x.args[0] for x in client.call.call_args_list],
                         ['browser_open','browser_snapshot','browser_snapshot','browser_snapshot'])
        client=browser('Opened',ValueError('Action cancelled.'))
        with self.assertRaisesRegex(ValueError,'cancelled'):
            browse('https://google.com and search for telescopes',None,client)
        self.assertEqual(client.call.call_count,2)
