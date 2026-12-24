import unittest
from unittest.mock import patch
import numpy as np
import intent


class Encoder:
    np = np
    calls = 0

    def encode(self, texts):
        self.calls += 1
        return np.array([[float('Python' in text), float('Ruby' in text)] for text in texts],
                        dtype=np.float32)


class TurnTests(unittest.TestCase):
    def test_reuse_and_limit(self):
        cache = intent.TurnVectors(2)
        encoder = Encoder()
        first = cache.encode(encoder, ['Python', 'Ruby', 'Python'])
        np.testing.assert_array_equal(first, cache.encode(encoder, ['Python', 'Ruby', 'Python']))
        self.assertEqual(encoder.calls, 1)
        cache.encode(encoder, ['other'])
        self.assertEqual(len(cache.rows), 2)
        self.assertTrue(all(v.dtype == np.float16 for v in cache.rows.values()))

    def test_selection_is_scoped_and_corrections_invalidate(self):
        history = [dict(user=name,assistant='') for name in ('Python','Ruby','last','recent')]
        with patch('vectors.encoder', return_value=Encoder()), patch.object(intent,'_turn_vectors',intent.TurnVectors()):
            select = intent.relevant_history
            self.assertEqual(select('Python',history),[history[0]]+history[-2:])
            self.assertEqual(select('Python',history[1:]),history[-2:])
            history[0]['user']='Ruby'
            self.assertEqual(select('Python',history),history[-2:])
            history[1]['outcome']='needs-work'
            self.assertNotIn(history[1],select('Ruby',history))

    def test_short_followup_and_budget(self):
        from engine import fit_history
        history=[dict(user=name,assistant='start'+'x'*2300+'end') for name in ('Python','Ruby','recent','Python details')]
        with patch('vectors.encoder', return_value=Encoder()), patch.object(intent,'_turn_vectors',intent.TurnVectors()):
            with patch.object(intent,'likely_topic',return_value=True):
                self.assertEqual(intent.relevant_history('Weather forecast',history),history[-2:])
            with patch.object(intent,'likely_topic',return_value=False):
                selected=intent.relevant_history('Continue',history)
            self.assertEqual(selected,[history[0]]+history[-2:])
        messages=[dict(role='system',content='context'),dict(role='user',content='Continue')]
        def encode(tok,items):
            return ''.join(item['content'] for item in items)
        fitted,ids=fit_history(None,messages,selected,encode)
        self.assertLessEqual(len(ids),3000)
        self.assertEqual(ids.count('end'),3)
        self.assertEqual(fitted[-1],messages[-1])

    def test_long_revision_links_back_to_original_goal(self):
        history=[dict(user=text,assistant='ok') for text in (
            'Python runtime decision','Ruby','Build a Python desktop utility','Make it readable','Try that again')]
        with patch('vectors.encoder',return_value=Encoder()),patch.object(intent,'_turn_vectors',intent.TurnVectors()):
            selected=intent.relevant_history('Polish it further and keep the original constraints in mind',history)
            self.assertIn(history[0],selected)
            self.assertNotIn(history[1],selected)
            self.assertLessEqual(len(selected),4)
            self.assertFalse(intent.session_focus('New topic, what about that?',history))
            self.assertFalse(intent.session_focus('Continue that',[dict(user='private',outcome='needs-work')]))
