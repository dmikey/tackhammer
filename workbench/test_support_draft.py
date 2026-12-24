from unittest import TestCase
from longform import draft_issue

class SupportDraft(TestCase):
    def test_relative_clause_is_background(self):
        task="Draft an email to a customer who reports two charges. Ask for the invoice numbers."
        body="Dear Customer,\n\nThank you for reporting the duplicate charges. Could you share the invoice numbers so we can review them?"
        self.assertFalse(draft_issue(task,body,'mail'))

    def test_named_recipient_is_still_required(self):
        task="Draft an email to Jane Doe who reports two charges."
        self.assertTrue(draft_issue(task,"Dear John,\n\nThank you for reporting the duplicate charge.",'mail'))
