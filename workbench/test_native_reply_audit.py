import unittest
from qa.native_replies import audit


class TranscriptChecks(unittest.TestCase):
    def test_revision_flags_independent_of_tier(self):
        text = ('turn 1 Small unconfirmed See the stars.\n'
                'turn 2 Large unconfirmed See the stars.\n'
                'turn 3 Medium unconfirmed Stars shine.')
        self.assertEqual(audit(text, ['A title.', 'Shorten it.', 'Another without the word stars.']),
                         ['2 repeated response', '2 length did not decrease', '3 excluded word used'])

    def test_memory_events_are_not_prose(self):
        text = ('turn 1 A unconfirmed A title in four words.\n'
                'memory Waiting for memory · larger model\nmemory Memory available · resuming\n'
                'turn 2 B unconfirmed Small World.\n'
                'turn 3 B unconfirmed What would you change?')
        self.assertEqual(audit(text, ['Title', 'Make it shorter.', 'Ask me a question.']), [])
