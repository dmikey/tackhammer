import itertools
import unittest
from unittest.mock import Mock

from browser_agent import select_browser
from longform import deliverable, guidance
from project_creation import plan
from email_draft import compose_intent


class Deliverables(unittest.TestCase):
    def test_same_topic_different_outputs(self):
        for prefix, (request,kind), topic in itertools.product(
                ['', 'Please ', 'Could you ', 'Would you please ', 'Help me ', 'Now '],
                [('write a short poem','verse'),('compose a haiku','verse'),
                 ('draft a warm email','mail'),('start a letter','mail'),
                 ('write a Python script','code'),('build a Node.js app','code')],
                ['about google.com','for a search website','about a code review','about an email client']):
            text=prefix+request+' '+topic
            with self.subTest(text=text):
                self.assertEqual(deliverable(text),kind)
                self.assertIsNone(select_browser(text,True,None))
                if kind=='code':
                    self.assertFalse(guidance(text))
                else:
                    self.assertIsNone(plan(text))
                    self.assertTrue(guidance(text))
                if 'start a letter' in text:
                    self.assertIn('only the requested opening',guidance(text))

    def test_software(self):
        for text in ['Write a JavaScript email validator','Write a Python script to parse email',
                     'Build a Node.js letter generator','Build a React newsletter editor',
                     'Create a poem generator in JavaScript']:
            with self.subTest(text=text):
                self.assertEqual(deliverable(text),'code')
                self.assertFalse(guidance(text))
                self.assertFalse(compose_intent(text))
        self.assertEqual(plan('Write a Python script to parse email').language,'python')
        self.assertEqual(plan('Build a Node.js recipe tracker').language,'javascript')

    def test_edits(self):
        for edit in ['Make it warmer','rewrite that','Please make it shorter','change the opening']:
            for brief in ['Compose a poem about databases','Draft an email to the team']:
                self.assertIn('Revise the previous draft',guidance(edit,brief))
            self.assertNotIn('Revise',guidance(edit,'Open google.com'))
        self.assertEqual(deliverable('Turn this into a haiku'),'verse')
        self.assertIn('only the requested opening',guidance('Write the first paragraph of a letter to a customer'))

    def test_action_boundaries(self):
        for prompt in ['Do not write a letter','Can you open google.com','How do I write a poem?',
                       'Send an email to the team','Open a website','What is a sonnet?']:
            self.assertIsNone(deliverable(prompt))
        self.assertEqual(select_browser('Open Google and search for "poem generator"',False,None),
                         'https://www.google.com/search?q=poem+generator')
