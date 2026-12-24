import unittest
from unittest.mock import patch
import fact_grounding as facts

class CivicReference(unittest.TestCase):
    def test_current_versus_historical(self):
        query='Who is the president of the united states in 2026'
        self.assertTrue(facts.current_us_presidency(query,2026))
        self.assertFalse(facts.current_us_presidency(query,2027))
        self.assertFalse(facts.current_us_presidency('Who is the president of France in 2026',2026))

    def test_official_heading_and_ambiguous_names(self):
        page='<h2>Vice President Taylor Hill</h2><h2>President Casey Lee</h2>'
        self.assertEqual(facts.administration_president(page),'Casey Lee')
        self.assertIsNone(facts.administration_president(page+'<h2>President Morgan Reed</h2>'))

    def test_unrelated_links_are_not_citations(self):
        req=dict(instruction='who is the president of Freedonia',online_approved=True)
        with patch('web_search.search',return_value=dict(answer='Free filing\nGet help filing your tax return today with online filing.',links=[dict(title='Tax returns',url='https://example.org')])):
            self.assertFalse(facts.lookup(req).get('links'))
