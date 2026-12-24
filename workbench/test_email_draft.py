import base64
from email import policy
from email.parser import BytesParser
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import email_draft

class EmailTests(TestCase):
    def create(self,fields):
        return email_draft.draft('/email '+fields,Path('/nonexistent'),None)

    def test_multipart(self):
        body='At 11:30 & 14:00\n## Sessions\n- Café\n- <script>alert(1)</script>\n'+('Long text '*120)+'end.'
        result=self.create('Newsletter | June & July — 夏 | '+body+' | https://example.org/?a=1&b=2')
        mail=BytesParser(policy=policy.default).parsebytes(base64.b64decode(result['email_draft']))
        self.assertEqual(mail['Subject'],'June & July — 夏')
        self.assertEqual(mail['X-Unsent'],'1')
        self.assertIsNone(mail['To'])
        self.assertEqual(mail.get_content_type(),'multipart/alternative')
        html=mail.get_body(('html',)).get_content()
        self.assertEqual(html.strip().replace('\r',''),result['email_html'])
        self.assertIn(body,mail.get_body(('plain',)).get_content().replace('\r',''))
        self.assertNotIn('<script>',html)
        for item in ('&lt;script&gt;', '<ul ', '<h2 ', 'a=1&amp;b=2', '[Unsubscribe link]'):
            self.assertIn(item,html)

    def test_no_transport(self):
        html=self.create('Gmail draft | Hello | Thanks!')['email_html']
        self.assertNotIn('<a ',html)
        self.assertNotIn('Unsubscribe',html)

    def test_invalid(self):
        for link in ['javascript:foo','http://example.org','https://foo:bar@example.org','https://[','https://example.org:bad']:
            self.assertNotIn('email_draft',self.create('campaign | Hi | Body | '+link))
        self.assertNotIn('email_draft',self.create('reply | Hello\nBcc: outsider | Body'))

    @patch('email_draft.predict')
    @patch.object(Path,'is_file',return_value=True)
    def test_format_priority(self,exists,predict):
        predict.return_value=dict(style='invite',cta='register')
        self.assertIn('Newsletter',self.create('newsletter | A | B')['email_html'])
        predict.assert_not_called()
        self.assertIn('Invitation',self.create('gather attendees | A | B')['email_html'])
        predict.return_value=dict(style='invite',cta='reply')
        self.assertNotIn('email_draft',self.create('something | A | B'))

    @patch('email_draft.select',return_value='news')
    def test_no_cold_switch(self,select):
        from specialist_intent import advice
        base=advice('mail','write an update',Path('.'),None)
        select.assert_not_called()
        guided=advice('mail','write an update',Path('.'),None,fast_ready=True)
        self.assertIn('what changed',guided)
        self.assertTrue(guided.startswith(base))

    def test_newsletter_intents(self):
        from vectors import encoder
        if not encoder(): self.skipTest("requires local embeddings")
        for request in ("Can you write me a news letter, show me a preview in the web browser",
                        "Can you write me an email news letter, show me a preview in the web browser",
                        "Draft a newsletter for gardeners about composting",
                        "Make an HTML newsletter with a preview"):
            self.assertTrue(email_draft.compose_intent(request),request)
        for request in ("Open my newsletter in the browser","Find a newsletter about marketing",
                        "Do not write a newsletter","How do I write a newsletter?",
                        "Create a newsletter signup form","Send my newsletter to everyone"):
            self.assertFalse(email_draft.compose_intent(request),request)

    def test_generated_draft(self):
        from unittest.mock import Mock
        tokenizer=Mock()
        tokenizer.decode.return_value='Subject: A garden | this week\n\nCompost & soil.\n\n## Try this\n- Mix leaves | coffee grounds'
        with patch('run.generate',return_value={'ids':[1,2,3]}):
            result=email_draft.compose('Write a newsletter and preview it',Path('.'),lambda *a,**kw:(None,tokenizer))
            self.assertTrue(result['email_preview'])
            self.assertIn('leaves | coffee grounds',result['email_html'])
            self.assertIn('Compost &amp; soil',result['email_html'])
            tokenizer.decode.return_value="I can't write newsletters."
            result=email_draft.compose('Draft a newsletter',Path('.'),lambda *a,**kw:(None,tokenizer))
            self.assertNotIn('email_html',result)

class InboxRouting(TestCase):
    def test_destination(self):
        for prompt in ('Create an HTML welcome email','Design an HTML newsletter','Draft a marketing email','Make an email template in HTML'):
            self.assertTrue(email_draft.inbox_request(prompt),prompt)
        for prompt in ('Build an HTML email editor','Make an HTML newsletter signup form','Design a landing page for an email campaign','Send the HTML email','How do I build an HTML email?'):
            self.assertFalse(email_draft.inbox_request(prompt),prompt)

    def test_static_action(self):
        out=email_draft.draft('/email campaign | Workshop | Try it | https://example.org/start',Path('.'),None)
        self.assertIn('bgcolor=',out['email_html'])
        self.assertIn('[if mso]',out['email_html'])
        for fragment in ('<form','<script','javascript:','display:grid','display:flex'):
            self.assertNotIn(fragment,out['email_html'])
