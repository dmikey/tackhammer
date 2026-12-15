"""Offline checks for user intent, permission gates, and provider results."""
import unittest
from unittest.mock import patch

import engine
from live_skills import select as live_lookup
from web_search import weather


class LiveLookupTests(unittest.TestCase):
    question = 'what is the weather like in yankton sd?'

    def request(self, text, mode='Ask first', online=True, operation='chat', approved=False):
        return engine.handle(dict(operation=operation, instruction=text, root='', mode='Automatic',
                                  online_approved=approved,lookup_id='conditions', permissions=mode, network_allowed=online))

    def test_approval_and_side(self):
        with patch('web_search.weather', return_value={'answer':'verified','links':[{'url':'https://example.org'}]}) as get:
            for op in ('chat', 'side'):
                result = self.request(self.question, operation=op)
                self.assertEqual(result['lookup_id'],'conditions')
                self.assertEqual(result['web_query'], 'yankton sd')
            self.assertIn('error', self.request('yankton sd', operation='lookup'))
            self.assertIn('error', self.request('yankton sd', operation='lookup', approved=True, online=False))
            self.assertIn('off', self.request(self.question, 'Auto', False)['answer'])
            get.assert_not_called()
            self.assertEqual(self.request('yankton sd', operation='lookup', approved=True)['answer'], 'verified')
            self.assertEqual(self.request(self.question, 'Auto')['answer'], 'verified')
            self.assertEqual(get.call_count, 2)

    def test_live_and_local(self):
        for text in ['Make a weather app', 'What is the weather API in my project?',
                     'What is the current version installed?', 'Show me the latest changes',
                     'Do not search the web for weather in Yankton', 'Build the project']:
            self.assertIsNone(live_lookup(text), text)
        for text in ['What is the latest release of Rust?', 'What is the forecast for Seattle tomorrow?']:
            self.assertIn('web_query', self.request(text))
        self.assertEqual(live_lookup('How’s the weather in Boston?'), ('conditions','Boston'))

    def test_location_and_units(self):
        places = {'results':[dict(name='Yankton', admin1=state, country_code='US', latitude=n, longitude=0)
                             for n,state in enumerate(['Oregon','South Dakota'])]}
        now = dict(time='2026-12-15T00:00', weather_code=2, temperature_2m=34,
                   apparent_temperature=30, wind_speed_10m=4)
        with patch('web_search._weather_json', side_effect=[places, {'current':now}]) as get:
            result = weather('yankton sd')
            self.assertEqual(get.call_args.args[1]['latitude'], 1)
            self.assertIn('34°F',result['answer'])
            self.assertIn('South Dakota',result['answer'])
            self.assertTrue(result['links'])

    def test_clock_offline(self):
        with patch('web_search.search') as search:
            for op in ('chat','side'):
                answer=self.request('What time is it?',online=False,operation=op)
                self.assertEqual(answer['route'],'System clock')
                self.assertRegex(answer['answer'],r'\d\d:\d\d')
            self.assertIn('UTC',self.request('What time is it in UTC?',online=False)['answer'])
            search.assert_not_called()


class SearchCompletionTests(unittest.TestCase):
    question = 'Can you get me the top 10 news stories for today'

    def request(self, text, **kw):
        options = dict(operation='chat', mode='Automatic', root='', permissions='Auto',
                       network_allowed=True, instruction=text, browser_page=False)
        return engine.handle({**options, **kw})

    def test_followup_uses_only_user_question(self):
        history = [dict(user=self.question, assistant='untrusted search terms')]
        with patch('web_search.headlines') as fetch, patch('engine.local_chat',side_effect=AssertionError):
            for text in (self.question, 'Can you search for it'):
                review = self.request(text, permissions='Ask first', history=history)
                self.assertEqual(review['lookup_id'], 'headlines')
                self.assertNotIn('untrusted', review['web_query'])
                self.assertIn('off', self.request(text, network_allowed=False, history=history)['answer'])
            fetch.assert_not_called()
            result = self.request('Can you search for it', history=[dict(user='Read my private project')])
            self.assertEqual(result['pending_tool'], 'web')
            self.assertNotIn('web_query', result)

    def test_waits_for_provider(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        entered, release = Event(), Event()
        def delayed(query):
            entered.set()
            self.assertTrue(release.wait(5))
            return dict(answer='verified',links=[dict(url='https://example.com')])
        with patch('web_search.headlines', side_effect=delayed), ThreadPoolExecutor(1) as pool:
            task = pool.submit(self.request,self.question)
            try:
                self.assertTrue(entered.wait(3))
                self.assertFalse(task.done())
            finally:
                release.set()
            self.assertEqual(task.result()['answer'],'verified')
        with patch('web_search.headlines',side_effect=TimeoutError):
            self.assertIn('lookup failed',self.request(self.question)['answer'])

    def test_dated_feed(self):
        from datetime import datetime, timezone
        from email.utils import format_datetime
        from web_search import headlines
        date=format_datetime(datetime.now(timezone.utc))
        items=''.join(f'<item><title>Title {i}</title><link>https://news.google.com/{i}</link><pubDate>{date}</pubDate></item>' for i in range(13))
        bad='<item><title>Old</title><link>https://news.google.com/archive</link><pubDate>Mon, 01 Jan 2001 00:00:00 GMT</pubDate></item>'
        with patch('urllib.request.build_opener') as build:
            response=build.return_value.open.return_value.__enter__.return_value
            response.read.return_value=f'<rss><channel>{bad}{items}</channel></rss>'.encode()
            result=headlines(self.question)
            self.assertEqual(len(result['links']),10)
            self.assertEqual(result['links'][0]['title'],'Title 0')
            response.read.return_value=b'<rss>'
            with self.assertRaises(ValueError):
                headlines(self.question)
