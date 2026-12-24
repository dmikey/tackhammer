import json
import unittest
from unittest.mock import Mock
import kody_mcp
from mcp_cards import render
from test_kody_mcp import catalog


class Presentation(unittest.TestCase):
    def check(self,raw):
        result={}
        render(result,'Example','get_data',raw)
        card=result['mcp_card']
        self.assertEqual(card['details'],raw)
        self.assertNotIn('{',result['answer'])
        self.assertNotIn('{"',str(card['items']))
        return card['items'][0]

    def test_fallback(self):
        for raw in ['[]','{}','[1,"two",null]','{"different":{"fields":[true]}}',
                    'Job started\npayload={"state":"starting"}','{"title":"{\\"raw\\":42}"}']:
            with self.subTest(raw=raw):self.check(raw)

    def test_error(self):
        row=self.check('{"isError":true,"error":{"message":"No permission"}}')
        self.assertEqual(row['title'],'Request failed')
        self.assertIn('permission',row['subtitle'])

    def test_destination(self):
        self.assertIsNone(self.check('{"url":"javascript:alert(1)"}')['url'])
        self.assertEqual(self.check('{"url":"https://example.org/job/12"}')['url'],'https://example.org/job/12')

    def test_packages(self):
        raw=json.dumps(dict(packages=[dict(name='@demo/first-tool',visibility='private')]))
        send=Mock(side_effect=[dict(output='packageList'),dict(output=raw)])
        receipt={}
        answer=kody_mcp.run('Show my existing Kody packages',catalog(),send,None,lambda _:None,receipt)
        self.assertNotIn('{',answer)
        card=receipt['mcp_card']
        self.assertEqual(card['items'][0]['url'],'https://kody.codes/@demo/first-tool')
        self.assertEqual(card['details'],raw)
        self.assertEqual(card['action'],'Packages')
