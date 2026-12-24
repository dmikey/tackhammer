import unittest
from unittest.mock import patch
import public_lookup as public


class PublicLookup(unittest.TestCase):
    def setUp(self):
        self.req = dict(operation='chat', permissions='Ask first', network_allowed=True,
                        instruction='Can you get me the phone number for the Elm High School in Elm SD')

    def test_contact_scope(self):
        self.assertEqual(public.directory(self.req)['web_query'], 'Elm High School in Elm SD phone number')
        self.assertEqual(public.directory(dict(self.req, instruction='What is the number for Elm Library?')), None)
        for text in ('Elm Library phone number', 'Find the main phone for Harbor Museum',
                     'What is the telephone number for North Clinic?'):
            self.assertEqual(public.directory(dict(self.req,instruction=text))['lookup_id'], 'directory')
        for text in ('Find my phone number for Elm School', 'Get the phone number for Pat Jones',
                     'Do not look up the phone for Elm School', 'Phone number for our bank',
                     'Write a story about a phone number for East School'):
            self.assertIsNone(public.directory(dict(self.req,instruction=text)))
        for change in (dict(network_allowed=False),dict(permissions='Preview only')):
            self.assertNotIn('web_query',public.directory(dict(self.req,**change)))
        for field in ('relative','scheduled_delivery','pending_tool','image_notes'):
            self.assertIsNone(public.directory(dict(self.req,**{field:True})))

    def test_recheck_without_leaking_draft_or_context(self):
        answer = dict(answer="I can’t look that up. Try an unreliable site.")
        question = 'When was the first electric tram built?'
        req = dict(self.req, instruction=question,history=[dict(answer='private project')])
        self.assertEqual(public.recover(req,answer)['web_query'],question)
        for text in ('What is my private key?', 'What is the address of my clinic?',
                     'What is in this attachment?', 'How many people work here?', 'Write a refusal'):
            self.assertIsNone(public.recover(dict(req,instruction=text),answer))
        for field in ('web_query','error','links','mcp_receipt','_receipt'):
            self.assertIsNone(public.recover(req,dict(answer,**{field:True})))
        self.assertIsNone(public.recover(dict(req,network_allowed=False),answer))
        self.assertIsNone(public.recover(req,dict(answer='A complete answer.')))

    def test_match_one_record(self):
        record='{"city":"Elm","state":"SD","name":"Elm Library","fax_number":"555-555-0100","phone_number":"555-555-0111"}'
        self.assertEqual(public.number(record*2,'Elm Library','Elm SD'),'555-555-0111')
        self.assertIsNone(public.number(record,'Elm Library','Elm NY'))
        self.assertIsNone(public.number(record,'Elm School','Elm SD'))
        self.assertIsNone(public.number(record+record.replace('0111','0199'),'Elm Library','Elm SD'))

    def test_lookup_requires_approval(self):
        with patch('web_search.search') as search:
            with self.assertRaises(ValueError):
                public.lookup(dict(self.req,instruction='Elm Library phone number'))
            search.assert_not_called()

    def test_engine_replaces_refusal_before_finishing(self):
        import engine
        question = 'How many moons does Saturn have?'
        with patch('engine._handle', return_value=dict(answer="I can't check that.",route='Local')):
            result = engine.handle(dict(self.req, root='', history=[], instruction=question))
        self.assertEqual(result.get('web_query'),question)
        self.assertEqual(result['response_state'],'waiting')

    def test_approved_directory_handoff(self):
        import engine
        link=dict(title='Elm High School',url='https://example.org')
        record='{"city":"Elm","state":"SD","name":"Elm High School","phone_number":"555-555-0101"}'
        with patch('web_search.search', return_value=dict(links=[link])), patch('bot_page.fetch',return_value=record):
            result=engine.handle(dict(self.req,root='',history=[],operation='lookup',online_approved=True,
                                      lookup_id='directory',instruction='Elm High School in Elm SD phone number'))
        self.assertIn('555-555-0101',result.get('answer',''))
        self.assertEqual(result['links'],[link])

    def test_page_metadata_is_bounded_and_does_not_follow_links(self):
        from bot_page import page_metadata
        raw = """<title>Developer guide</title><meta name="description" content="Start here">
        <link rel="canonical" href="https://example.org/?secret=hidden">
        <script>console.log("hidden")</script><h1>Guide</h1><img alt=""><img>"""
        audit = page_metadata(raw)
        for expected in ('canonical: 1','img: 2','missing alt: 1','h1: 1','title: Developer guide','description: Start here'):
            self.assertIn(expected,audit)
        self.assertNotIn('hidden',audit)
