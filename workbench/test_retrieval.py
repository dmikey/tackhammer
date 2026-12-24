import unittest
from unittest.mock import patch
import engine
from retrieval import compact,rank


class Retrieval(unittest.TestCase):
    example='When will apple release an M6 Ipad Pro?'

    def request(self,text,history=None,online=True,operation='chat'):
        return engine.handle(dict(instruction=text,mode='Automatic',operation=operation,history=history or [],
                                  root='',permissions='Auto',network_allowed=online))

    def test_screenshot(self):
        history=[dict(user=self.example,assistant='Confirmed in late 2025, private text')]
        with patch('engine.local_chat',side_effect=AssertionError),patch('web_search.search',side_effect=AssertionError):
            for operation in ('chat','side'):
                for q in (self.example,'Can you search the web','Look it up','Check that online'):
                    out=self.request(q,history,operation=operation)
                    self.assertEqual(out.get('web_query'),self.example[:-1],out)
                    self.assertIn('off',self.request(q,history,False,operation)['answer'])

    def test_privacy_and_scope(self):
        for fields in [dict(origin_chat='foreign'),dict(outcome='needs-work'),dict(timer_setup=True),dict(source_paths=['x'])]:
            self.assertNotIn('web_query',self.request('Can you search the web',[dict(user=self.example,assistant='',**fields)]))
        for text in ('What is my secret password?', 'Is user@example.org available?', 'New topic'):
            self.assertNotIn('web_query',self.request('Can you search the web',[dict(user=self.example,assistant=''),dict(user=text,assistant='')]))

    def test_model_and_duplicate(self):
        snippets=['Apple M5 iPad Pro release','Apple M6 iPad Pro release date','Apple M6 iPad Pro release date']
        pairs=[(s,dict(url='https://example.org/release?q='+str(i))) for i,s in enumerate(snippets)]
        self.assertEqual(rank(self.example,pairs),[pairs[1]])
        self.assertFalse(rank(self.example,pairs[:1]))

    def test_middle(self):
        history=[dict(user='Build this',assistant='x '*590+'M7ZX release calculation '+'y '*590) for i in range(4)]
        selected=compact('M7ZX release calculation',history)
        self.assertLessEqual(sum(len(i['assistant']) for i in selected),2060)
        from vectors import encoder
        if encoder():self.assertIn('M7ZX',selected[-1]['assistant'])
        self.assertGreater(len(history[-1]['assistant']),2000)

    def test_conflicting_recent_entities(self):
        rows=[dict(user='Specs for Z'+str(i),assistant='Details') for i in (17,18,19)]
        self.assertEqual(compact('Power of Z17?',rows),rows[:1])
        self.assertEqual(compact('Compare Z17 and Z18',rows),rows[:2])
        self.assertEqual(compact('Compare them',rows),rows)

    def test_named_browser(self):
        with patch('engine.local_chat',side_effect=AssertionError),patch('web_search.search',side_effect=AssertionError):
            for text in ('Can you look on google for yankton oil changes?','Google yankton oil changes','Find yankton oil changes on Google'):
                for op in ('chat','side'):
                    out=self.request(text,operation=op)
                    self.assertEqual((out['web_query'],out['lookup_id']),('yankton oil changes','google'))
                    self.assertNotIn('web_query',self.request(text,online=False,operation=op))
            self.assertNotIn('web_query',self.request('Search Google for my password'))
            self.assertNotIn('web_query',self.request('Google that',[dict(user='some text',assistant='extra')]))

    def test_google_previous_public_question(self):
        previous=[dict(user='What is the WebKit browser engine?',assistant='Never transmit this')]
        self.assertEqual(self.request('Can you Google that?',previous)['web_query'],'What is the WebKit browser engine')
        for block in [dict(origin_chat='different'),dict(user='What is my password?'),dict(source_paths=['local'])]:
            self.assertNotIn('web_query',self.request('Google that',[dict(previous[0],**block)]))

    def test_verified_reference_before_embeddings(self):
        from intent import relevant_history
        query='What did ops-42 cover?'
        earlier=dict(user='file these',assistant='.'*4200+' OPS-42 Fix sync '+'x'*1200,response_state='verified')
        turns=[earlier,dict(earlier,assistant='OPS-421 unrelated'),dict(earlier,origin_chat='other'),
               dict(earlier,response_state='conversation'),dict(user='hi'),dict(user='hello')]
        with patch('vectors.encoder',side_effect=AssertionError):
            chosen=compact(query,relevant_history(query,turns))
        self.assertEqual(len(chosen),3)
        self.assertIn('OPS-42 Fix sync',chosen[0]['assistant'])
        self.assertLessEqual(len(chosen[0]['assistant']),420)


class CompactionStatus(unittest.TestCase):
    def test_only_shortened_input(self):
        turns=[dict(user='Question',assistant='answer')]
        self.assertFalse(engine.context_reduced([],[]))
        self.assertFalse(engine.context_reduced(turns,[dict(content='Question'),dict(content='answer')]))
        self.assertTrue(engine.context_reduced(turns,[]))
        self.assertTrue(engine.context_reduced(turns,[dict(content='Question'),dict(content='ans')]))
        self.assertTrue(engine.context_reduced(turns,[dict(content='Q'),dict(content='answer')]))

    def test_fit_history_budget(self):
        turns=[dict(user='Question',assistant='a'*2000)]
        for budget,expected in [(0,False),(2000,True)]:
            messages,_=engine.fit_history(None,[dict(content='current')],turns,
                lambda _,items: range(budget+sum(len(m['content']) for m in items)))
            self.assertEqual(engine.context_reduced(turns,messages[:-1]),expected)

class Capacity(unittest.TestCase):
    def test_late_constraint_without_embedding(self):
        prior='start '*1300+'The fluxwidget was released from dock 9.'+' middle'*700
        with patch('vectors.encoder',return_value=None):
            result=compact('Where was fluxwidget released?', [dict(user='notes',assistant=prior)])
            self.assertIn('dock 9',result[0]['assistant'])
            self.assertLessEqual(len(result[0]['assistant']),800)

    def test_reserves_decode_space(self):
        from types import SimpleNamespace
        with patch('recording_policy.budget') as budget:
            model=SimpleNamespace(model_type='qwen3_5')
            budget.return_value.model='4B'
            self.assertEqual(engine.chat_window(model),(6144,8192))
            budget.return_value.model='defer'
            self.assertEqual(engine.chat_window(model),(3000,4096))
            self.assertEqual(engine.chat_window(None),(3000,4096))

    def test_single_record_and_ambiguity(self):
        from retrieval import matching_record
        table='\n'.join(f'Invoice {n} has {n%8} parts.' for n in range(500,620))
        self.assertEqual(matching_record('Parts for invoice 573?',table),'Invoice 573 has 5 parts.')
        self.assertIsNone(matching_record('Compare invoices 504 and 573',table))
        self.assertIsNone(matching_record('Invoice 573?',table+'\nInvoice 573 has 6 parts.'))
