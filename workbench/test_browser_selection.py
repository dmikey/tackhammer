import sys
import unittest
from unittest.mock import patch, Mock
from types import SimpleNamespace

from browser_agent import select_browser


class BrowserSelection(unittest.TestCase):
    def choose(self, text, choice, page=False):
        tok = Mock()
        tok.decode.return_value = choice
        runtime = SimpleNamespace(generate=lambda *args: {'ids': [0]})
        with patch.dict(sys.modules, run=runtime):
            return select_browser(text, page, lambda _: (None, tok))

    def test_capability_and_user_supplied_destination(self):
        prompt = 'Can you open the browser and navigate to example.org'
        self.assertEqual(self.choose(prompt, 'OPEN'), 'https://example.org')
        self.assertIsNone(self.choose(prompt, 'OTHER'))
        self.assertIsNone(self.choose('Visit somewhere', 'OPEN', True))
        self.assertIsNone(self.choose('Do not open example.org', 'OPEN'))
        self.assertIsNone(self.choose('Compare example.org and example.net', 'OPEN'))
        self.assertIsNone(self.choose('Read main.py', 'OPEN'))
        self.assertEqual(self.choose('Take me to example.org/test and find links', 'OPEN'),
                         'https://example.org/test find links')

    def test_page_requires_visible_context(self):
        text = 'Find the contact link on this page'
        self.assertEqual(self.choose(text, 'YES', True), text)
        self.assertIsNone(self.choose(text, 'YES'))
        self.assertIsNone(self.choose(text, 'NO', True))
        self.assertIsNone(self.choose(text, 'shell', True))

class PageOverview(unittest.TestCase):
    def test_overview_ignores_empty_heading_tags_and_duplicates(self):
        from browser_agent import read_page
        tok = Mock()
        tok.decode.return_value = 'NONE'
        page = dict(title='Discussions', headings=['H2', 'H2', '  ', 'DIV'], text='New topics\nPopular posts')
        with patch.dict(sys.modules, run=SimpleNamespace(generate=lambda *args: {'ids': []})):
            summary = read_page('Describe this page', page, lambda _: (None, tok))
            self.assertEqual(summary, 'Discussions\n• New topics\n• Popular posts')
            page['headings'] = ['H1', 'Local news', 'Local news', 'Weekend events']
            self.assertEqual(read_page('Describe this page', page, lambda _: (None, tok)),
                             'Discussions\n• Local news\n• Weekend events')
