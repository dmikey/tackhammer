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
