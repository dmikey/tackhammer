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
