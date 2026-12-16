import unittest
from unittest.mock import Mock, patch

import engine


class ChatLoopTests(unittest.TestCase):
    def simulate(self, *outputs, history=None, prompt='What is a bicycle?', mode='0.6B local'):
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
            result = engine.local_chat(dict(root='', mode=mode, history=history or [],
                                            _fixture_hits=[], network_allowed=False,
                                            instruction=prompt))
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

    def test_repeated_reply_retries_once(self):
        old = 'I am ready to help you work on your projects today!'
        past = [dict(user='Good afternoon', assistant=old)]
        answer, attempts = self.simulate(old.upper(), 'A bicycle has two wheels.', history=past)
        self.assertEqual(answer, 'A bicycle has two wheels.')
        self.assertEqual(len(attempts), 2)

    def test_repeat_is_intentional(self):
        old = 'The meeting starts after lunch on Thursday afternoon.'
        past = [dict(user='What time?', assistant=old)]
        for prompt in ('Repeat that please', 'What time?', 'Say that again'):
            self.assertEqual(self.simulate(old, history=past, prompt=prompt)[0], old)
        self.assertFalse(engine.prior_replies('Time?', [dict(user='When?',assistant='At noon.')]))
        self.assertFalse(engine.prior_replies('Code?', [dict(user='Example?',assistant='```'+old+'```')]))

    def test_persistent_duplicate_is_not_returned(self):
        old = 'The same answer appears again and does not help.'
        past = [dict(user='Hi', assistant=old)]
        answer, attempts = self.simulate(old, old, history=past)
        self.assertNotEqual(answer, old)
        self.assertEqual(len(attempts), 2)
