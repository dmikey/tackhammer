import unittest
from unittest.mock import Mock, patch

import engine


class ChatLoopTests(unittest.TestCase):
    def simulate(self, *outputs):
        tok = Mock(decode=''.join, apply_chat_template=lambda messages, **kw: list(messages[0]['content']))
        attempts = []

        def generate(model, tokenizer, messages, mode, limit, emit, prompt_ids, **kwargs):
            attempts.append((limit, len(prompt_ids)))
            tokens = []
            for token in outputs[len(attempts)-1][:limit]:
                tokens.append(token)
                if emit(tokens) is False:
                    break
            self.assertLessEqual(len(tokens), 200)
            return dict(ids=tokens, tps=1, peak=1, prefix_reused=0, prompt=len(prompt_ids))

        with patch.object(engine, 'resident', return_value=(object(), tok)), patch('run.generate', generate):
            result = engine.local_chat(dict(root='', mode='0.6B local', history=[],
                                            _fixture_hits=[], network_allowed=False,
                                            instruction='What is a bicycle?'))
        return result['answer'], attempts

    def test_retry(self):
        answer, attempts = self.simulate('wheels '*200, 'A human-powered vehicle.')
        self.assertEqual(answer, 'A human-powered vehicle.')
        self.assertEqual(attempts[1][0], 256)
        self.assertGreater(attempts[1][1], attempts[0][1])

    def test_bounded_failure(self):
        answer, attempts = self.simulate('abc '*200, 'different words '*200)
        self.assertEqual(len(attempts), 2)
        self.assertIn('stopped', answer)
        self.assertNotIn('different words', answer)

    def test_keep_complete_part(self):
        intro = 'A bicycle has two wheels, a frame, pedals, handlebars and a saddle for the rider.'
        answer, attempts = self.simulate(intro+'\nAnother item: '+'pedals, '*200)
        self.assertEqual(len(attempts), 1)
        self.assertTrue(answer.startswith(intro))
        self.assertNotIn('Another item', answer)
