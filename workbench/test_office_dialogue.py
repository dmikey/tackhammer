import itertools
import time
import unittest
from unittest.mock import patch
import fact_grounding as f

YEAR=time.localtime().tm_year
class OfficeDialogue(unittest.TestCase):
    def route(self,q,history=(),**options):
        req=dict(operation='chat',instruction=q,history=[dict(user=x) for x in history],
                 permissions='Auto',network_allowed=True)
        return f.office_response(dict(req,**options),lambda _:None)

    @patch('fact_grounding.administration_lookup',side_effect=lambda role:dict(role=role))
    def test_permutations(self,read):
        formats=['{} of the {} in {year}','{} in {year} of the {}','{} of {}','{} for the {}','{} in the {} during {year}']
        for opening,office,scope,template in itertools.product(
                ['Who is','Who’s the','What is the correct name of the','What is the full name of the','Name the','Who currently is the'],
                ['president','vice president'],['US','U.S.','USA','United States','United States of America'],formats):
            q=opening+' '+template.format(office,scope,year=YEAR)+'?'
            with self.subTest(question=q):
                self.assertEqual(self.route(q),dict(role=office))
        print('Checked',read.call_count,'official source selections')

    @patch('fact_grounding.administration_lookup',return_value={'verified':True})
    def test_dialogue(self,read):
        history=['Who is president?','I meant the US','What about the VP?']
        self.assertTrue(self.route('And the president?',history)['verified'])
        self.assertIn('2012',self.route('And in 2012?',history)['web_query'])
        other=self.route('What about 2012?',history)
        self.assertIn('vice president of United States in 2012',other['web_query'])
        self.assertIsNone(self.route('And the VP?',history+['Write a poem']))
        self.assertEqual(read.call_count,1)

    @patch('fact_grounding.administration_lookup',side_effect=AssertionError('wrong live source'))
    def test_boundaries(self,read):
        for office,scope,year in itertools.product(['president','vice president'],['France','Mexico','the US','Canada','the United States'],[1996,2021,YEAR+1]):
            result=self.route(f'Who was {office} of {scope} in {year}?')
            self.assertIn(str(year),result['web_query'])
        for q in ['Who is president of France?', 'Who is president of the US Senate?', 'Who is governor of Washington?', 'Who is president of the US and Canada?','Who is CEO of Apple?']:
            self.route(q)
        for kwargs in [dict(attachments=['x']),dict(mode='Literal'),dict(browser_page=True),dict(pending_tool=True),dict(bot_run_id='test')]:
            self.assertIsNone(self.route('Who is the US president?',**kwargs))
        self.assertIsNone(self.route('Who is my president?'))
        self.assertIn('web_query',self.route('Who is president of the US?',permissions='Ask first'))
        self.assertNotIn('web_query',self.route('Who is president of the US?',network_allowed=False))

    def test_role_is_not_interchangeable(self):
        page='<h2>President Kelly King</h2><h2>Vice President Alex Cruz</h2>'
        self.assertEqual(f.administration_president(page,'vice president'),'Alex Cruz')
        self.assertEqual(f.administration_president(page),'Kelly King')
