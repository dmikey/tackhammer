"""Activity receipts should describe executed work, including side-chat tools."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import engine


class ActivityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()

    def chat(self, prompt, operation='chat', permissions='Auto'):
        events = []
        with patch('engine.activity', side_effect=lambda _, label: events.append(label)):
            result = engine.handle(dict(root=str(self.root), mode='Automatic', operation=operation,
                                        instruction=prompt, permissions=permissions, network_allowed=False))
        return result, events

    def test_file_receipt_only_after_success(self):
        (self.root / 'main.py').write_text('print(123)')
        result, events = self.chat('/read main.py')
        self.assertIn('123',result['answer'])
        self.assertEqual([e for e in events if not e.startswith(('Intent · ','Response · '))],['Reading file','Read file'])
        result, events = self.chat('/read missing.py')
        self.assertIn('error',result)
        self.assertEqual([e for e in events if not e.startswith(('Intent · ','Response · '))],['Reading file'])

    def test_side_clock(self):
        result, events = self.chat('What time is it?',operation='side')
        self.assertIn('Received results from System clock',events)
        self.assertEqual(result['route'],'System clock')

    def test_preview_does_not_claim_execution(self):
        result, events = self.chat('Create a NodeJS app that says hello world',permissions='Preview only')
        self.assertEqual(events[-1],'Preview only')
        self.assertFalse(result.get('created'))
        self.assertFalse(any(e.startswith('Running ') for e in events))
