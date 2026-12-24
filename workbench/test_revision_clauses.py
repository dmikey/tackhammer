import unittest
from draft_contract import reconstruct,revision_instruction

class Revision(unittest.TestCase):
    def test_keep(self):
        history=[dict(user='Write an invitation to the design meeting on Friday at 5 PM in Room 8. Sign it Ada.',
                      assistant='Join us for the design meeting on Friday at 5 PM in Room 8.\nAda')]
        c=reconstruct('Move it to Monday at 1 PM. Preserve the venue, event and signature. Show only the updated message.',history)
        self.assertIsNotNone(c)
        self.assertEqual(c.generate(lambda *args:self.fail('unexpected resampling'),lambda *_:None),
                         history[0]['assistant'].replace('Friday at 5','Monday at 1'))

    def test_do_not_drop_edits(self):
        for suffix in ['Move the venue to Room 10.', 'Send it.', 'Keep the venue but remove the greeting.']:
            self.assertFalse(revision_instruction('Move it to Monday at 1 PM. '+suffix))

    def test_change_only_one_field(self):
        original = 'Write three warm sentences inviting friends to a picnic at Birch Park on Tuesday at noon.'
        reply = 'Come to our picnic at Birch Park on Tuesday at noon. Bring a friend. See you there!'
        self.assertIn('exactly 3', reconstruct(original, []).issue(reply.split('.')[0]))
        history = [dict(user=original, assistant=reply)]
        edit = reconstruct('Change only the day to Thursday. Keep the venue and time.', history)
        self.assertEqual(edit.generate(lambda *a: self.fail('resampled'),lambda *_:None),
                         reply.replace('Tuesday', 'Thursday'))
        self.assertFalse(revision_instruction('Change only the time to Friday.'))
        self.assertFalse(revision_instruction('Change only the day to Tuesday and send it.'))
        self.assertIsNone(reconstruct('Change only the day to Friday.', [dict(user=original.replace('Tuesday','Tuesday and Friday'),assistant=reply)]))

    def test_streamed_invitation_preserves_facts(self):
        from longform import prose, ProsePreview
        prompt = 'Write three casual sentences inviting classmates to a workshop at Oak Lodge on Saturday at noon.'
        shown = ProsePreview()
        def model(*args, prefix='', preview_span=None):
            self.assertIn('Oak Lodge', prefix)
            closing = 'It would be wonderful to see you there!'
            shown.render(closing, preview_span)
            return closing
        model.streams_prose=True
        result = reconstruct(prompt, []).generate(prose(model), lambda *_:None)
        self.assertEqual(result, shown.text)
        self.assertIn('Saturday at noon',result)
        self.assertIn('workshop',result)
