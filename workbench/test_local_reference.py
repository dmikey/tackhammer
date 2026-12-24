import unittest
from trivia.reference import choose,respond,verify,options,cards
from trivia.retrieve import Index
from project_creation import EXT

class LocalReference(unittest.TestCase):
    def test_coverage(self):
        langs={r['event'][4:] for r in cards() if r['category']=='programming'}
        self.assertEqual(langs,set(EXT))
    def test_avoid_echo(self):
        rows=[dict(event='regatta',question='Who won the regatta?',answer='Raven',
                   evidence='Raven beat Lark at the regatta.'),
              dict(event='regatta',question='Who placed second in the regatta?',answer='Lark',
                   evidence='Lark placed second in the regatta.')]
        self.assertEqual(Index(rows).rank('Who lost the regatta to Raven?')[0],rows[1])
    def test_boundaries(self):
        for q in ['Write Python to enumerate values','What is the latest Java version?',
                  'Who won the Booker Prize in 2040?', 'Who won in 2025?',
                  'What is the current Nobel Peace Prize news in 2026?',
                  'Which Python method returns my saved contacts?', 'How do I fix a Rust vector?']:
            self.assertIsNone(choose(q),q)
    def test_no_inference_on_shared_nouns(self):
        for q in ['Which Rust method removes an item from a mutable vector?',
                  'In Python, how do I reverse a loop with an index?',
                  'Who won the 2025 International Booker Prize?']:
            req=dict(operation='chat',mode='Automatic',instruction=q)
            self.assertIsNone(respond(req,lambda *a:None,print),q)

    def test_language_api_can_be_in_question(self):
        for c in cards():
            if c['category']=='programming' and c['answer'].lower() in c['question'].lower():
                self.assertEqual(choose(c['question']),c)
    def test_unique_annual_subject(self):
        req=dict(operation='chat',mode='Automatic',instruction='Who took home the Booker Prize in 2025?')
        self.assertIn('Flesh',respond(req,lambda *a:None,print)['answer'])
        self.assertIsNone(choose('Who won the Nobel Prize in 2025?'))

    def test_small_choice_alone_cannot_finish(self):
        req=dict(operation='chat',mode='Automatic',instruction='Which Rust method removes an item from a mutable vector?')
        calls=iter(['1','NO'])
        self.assertIsNone(respond(req,lambda *a:None,print,lambda *a:next(calls)))
        self.assertEqual(list(calls),[])
    def test_choices(self):
        row=choose('How do I append one item to a vector in Rust?')
        self.assertEqual(row['answer'],'Vec::push')
        for invalid in ['0','3','1 and 2','NEED SOURCE','']:
            self.assertIsNone(verify(invalid,row))
        self.assertEqual(verify('2',row),options(row)[1])
    def test_year_followup(self):
        req=dict(operation='chat',mode='Automatic',instruction='And in 2026?',
                 history=[dict(user='Which novel won the 2025 Booker Prize?')])
        def ask(system,prompt,limit):
            self.assertIn('2026 Booker',prompt)
            return '1'
        self.assertIn('2026',respond(req,ask,print)['answer'])
        for flag in ('attachments','pending_tool','browser_page','bot_run_id'):
            self.assertIsNone(respond(dict(req,**{flag:True}),ask,print))
    def test_no_capacity_or_bad_answer(self):
        req=dict(operation='chat',mode='Automatic',instruction='Who won the Nobel Peace Prize in 2025?')
        self.assertEqual(respond(req,lambda *a:None,print)['route'],'Local reference')
        for result in ['NEED SOURCE','Unsupported']:
            self.assertIsNone(respond(req,lambda *a:result,print))
