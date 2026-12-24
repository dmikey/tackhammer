import unittest
from unittest.mock import Mock, patch

import engine


class ChatLoopTests(unittest.TestCase):
    def simulate(self, *outputs, history=None, prompt='What is a bicycle?', mode='0.6B local'):
        tok = Mock(decode=''.join, apply_chat_template=lambda messages, **kw: list(messages[0]['content']))
        attempts = []
        self.prompts = []

        def generate(model, tokenizer, messages, mode, limit, emit, prompt_ids, **kwargs):
            self.prompts.append([dict(m) for m in messages])
            attempts.append((limit, len(prompt_ids)))
            tokens = []
            for token in outputs[len(attempts)-1][:limit]:
                tokens.append(token)
                if emit(tokens) is False:
                    break
            self.assertLessEqual(len(tokens), 200)
            return dict(ids=tokens, tps=1, peak=1, prefix_reused=0, prompt=len(prompt_ids))

        with patch.object(engine, 'resident', return_value=(Mock(model_type='qwen3_5'), tok)) as load, patch('run.generate', generate):
            self.load = load
            result = engine.local_chat(dict(root='', mode=mode, history=history or [],
                                            _fixture_hits=[], network_allowed=False,
                                            instruction=prompt))
        return result['answer'], attempts

    def test_internal_tool_query_is_never_the_answer(self):
        with patch('tool_catalog.hints', return_value='Find available tools'):
            for marker in ('TOOL_QUERY: ', 'TOOL_QUERY '):
                answer, attempts = self.simulate(marker+'catalog', marker+'catalog')
                self.assertEqual(answer, 'Find available tools')
                self.assertEqual(len(attempts), 2)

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
        answer, attempts = self.simulate(intro+'\nAnother item: '+'pedals, '*200, 'oops '*200)
        self.assertEqual(len(attempts), 2)
        self.assertEqual(self.load.call_count,1)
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

    def test_capabilities_use_live_session(self):
        answer,_ = self.simulate('Pick a folder to start.',prompt='What can you do?')
        self.assertEqual(answer,'Pick a folder to start.')
        system = self.prompts[0][0]['content']
        self.assertIn('Offline mode',system)
        self.assertIn('Projects',system)
        self.assertNotIn('web search (asks',system)

    def test_elliptical_question_keeps_subject(self):
        prior = dict(user='How do I open a folder?',assistant='Choose + beside Projects.')
        with patch.object(engine,'coding_path',return_value=None):
            from turn_policy import Budget
            for mode,lean in [('Automatic',False),('Automatic',True),('0.6B local',False)]:
                with patch('turn_policy.budget',return_value=Budget(lean,False,2 if lean else 4,1)):
                    self.simulate('Beside Projects.',history=[prior],prompt='Where?',mode=mode)
                context=self.prompts[0]
                self.assertIn(prior['assistant'],[m['content'] for m in context])
                self.assertIn('Resolve the missing subject',context[-1]['content'])
                self.assertEqual(self.load.call_args.args[0],lean or mode=='0.6B local')
                self.assertNotIn('Apple VM',context[0]['content'])

    def test_explicit_subject_unchanged(self):
        self.simulate('A language.',history=[dict(user='What is an IDE?',assistant='An editor.')],
                      prompt='What is Python?')
        self.assertEqual(self.prompts[0][-1]['content'],'What is Python?')

    def test_auto_retries_long_loop_with_other_family(self):
        intro='A ship was sailing through the night when a sailor noticed the distant lighthouse. '
        from turn_policy import Budget
        for lean in (False,True):
            with self.subTest(lean=lean), patch.object(engine,'coding_path',return_value=True), patch(
                    'turn_policy.budget',return_value=Budget(lean,False,2 if lean else 4,1)):
                answer,attempts=self.simulate(intro+'more '*120,'The sailor made it home.',
                                              mode='Automatic',prompt='Tell me a story')
                self.assertEqual(answer,'The sailor made it home.')
                self.assertEqual(len(attempts),2)
                self.assertTrue(self.load.call_args_list[0].kwargs['coding'])
                if lean:
                    self.assertTrue(all(call.args[0] for call in self.load.call_args_list))
                else:
                    self.load.assert_called_with(False,coding=False)

    def test_auto_preserves_clean_prefix_if_both_fail(self):
        intro='A ship was sailing through the night when a sailor noticed the distant lighthouse. '
        with patch.object(engine,'coding_path',return_value=True):
            answer,attempts=self.simulate(intro+'more '*120,'oops '*120,mode='Automatic')
        self.assertEqual(len(attempts),2)
        self.assertTrue(answer.startswith(intro.strip()))
        self.assertNotIn('oops',answer)

    def test_ordinary_prose_does_not_get_toolbar_or_vm(self):
        self.simulate('Once upon a time.',prompt='Tell me a bedtime story.')
        system = self.prompts[0][0]['content']
        self.assertNotIn('Projects',system)
        self.assertNotIn('Apple VM',system)
