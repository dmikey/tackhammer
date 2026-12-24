from unittest import TestCase
from unittest.mock import patch
from io import BytesIO
import engine
import live_skills
import web_search
from retrieval import rank


class Research(TestCase):
    def test_linkedin_permissions(self):
        text='Can you find project management jobs on LinkedIn?'
        req=dict(instruction=text,operation='chat',mode='Automatic',root='',network_allowed=True)
        with patch('web_search.search',side_effect=AssertionError):
            for policy in ['Ask first','Auto']:
                result=engine.handle(dict(req,permissions=policy))
                self.assertEqual(result['web_query'],'site:linkedin.com/jobs/view/ project management jobs')
            offline=engine.handle(dict(req,permissions='Auto',network_allowed=False))
            self.assertNotIn('web_query',offline)
            self.assertIn('off',offline['answer'])

    def test_scope(self):
        for prompt in ['Find my saved jobs on LinkedIn','List failed jobs in the queue',
                       'Find jobs on LinkedIn and apply','Look up our private support matrix',
                       'Send a message to LinkedIn contacts','Find scheduled jobs in the repo']:
            self.assertIsNone(live_skills.select(prompt),prompt)

    def test_subject(self):
        query='Which versions of Django are still supported'
        self.assertEqual(live_skills.select(query),('web','Django supported versions official documentation'))
        rows=[('Versions definition',dict(url='https://dictionary.example/versions')),
              ('Supported Django versions',dict(url='https://framework.example/releases'))]
        self.assertEqual(rank(query,rows),rows[1:])

    def test_verified_host_and_role(self):
        body=b"""<rss><channel>
        <item><title>Rust developer</title><link>https://www.linkedin.com/jobs/view/1</link></item>
        <item><title>Java developer</title><link>https://linkedin.com/jobs/view/2</link></item>
        <item><title>Rust developer</title><link>https://fake-linkedin.com/jobs/view/3</link></item>
        </channel></rss>"""
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=BytesIO(body)
            out=web_search.search('site:linkedin.com/jobs/view/ Rust developer jobs')
        self.assertEqual([r['title'] for r in out['links']],['Rust developer'])
        self.assertIn('couldn’t verify',out['answer'])

    def test_domain_continuity(self):
        from memory_router import recall
        from intent import session_focus
        from vectors import encoder
        if not encoder():
            self.skipTest('Local embedding model unavailable')
        for query,domain in [('Plan a rollout with dependencies and owners','project management'),
                             ('Prioritize onboarding improvements based on user research','product management'),
                             ('Write a story about a lonely sailor','writing')]:
            self.assertIn(domain,recall(query,{})[0])
        prior=dict(user='Write a story about a lonely sailor')
        self.assertIn('writing',recall('Make it shorter',dict(history=[prior]))[0])
        for restriction in [dict(origin_chat='other'),dict(response_state='cancelled')]:
            self.assertFalse(session_focus('Make it shorter',[dict(prior,**restriction)]))

    def test_download_is_not_support_evidence(self):
        body=b"""<rss><channel><item><title>Framework 8.0</title>
        <link>https://framework.example/download</link>
        <description>Download the latest version</description></item></channel></rss>"""
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=BytesIO(body)
            out=web_search.search('Framework supported versions official documentation')
        self.assertEqual(len(out['links']),1)
        self.assertIn('couldn’t verify',out['answer'])
