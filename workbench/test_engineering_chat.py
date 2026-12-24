import unittest
from unittest.mock import patch
import phase_router as router


class EngineeringChat(unittest.TestCase):
    def test_ambiguous_chat_abstains(self):
        with patch('vectors.encoder', return_value=None):
            self.assertIsNone(router.technical_phase('It costs five dollars.'))
            self.assertIsNone(router.technical_phase('Write a poem about the ocean.', {'user': 'Explain Python exceptions.'}))


    def test_follow_up_uses_user_goal(self):
        prior = 'Explain Python exceptions.'
        with patch('vectors.encoder', return_value='stub'), patch.object(router,'predict_phase',return_value='explain') as classify:
            self.assertEqual(router.technical_phase('How do I catch them?', {'user':prior}), 'explain')
            classify.assert_called_once_with('stub', 'How do I catch them?', prior)

    def test_missing_weights_abstain(self):
        with patch.object(router,'_weights',side_effect=FileNotFoundError):
            self.assertIsNone(router.predict_phase(object(),'Explain Python exceptions.'))

    def test_no_stack_name_needs_strong_domain(self):
        with patch('vectors.encoder', return_value='stub'), patch('expertise.predict_domain',return_value='engineering'), patch.object(router,'predict_phase',return_value='explain'):
            self.assertEqual(router.technical_phase('Explain transaction isolation.'),'explain')

    def test_quantities_need_a_question_and_context(self):
        from turn_policy import quantitative_question
        self.assertFalse(quantitative_question('Please write about two brothers and three sisters.'))
        self.assertFalse(quantitative_question('How many are left?'))
        self.assertTrue(quantitative_question('We sold four. How many are left?',{'assistant':'15'}))

    def test_bound_reference_to_previous_user(self):
        prior={'user':'Review API pagination.','assistant':'stale claim'}
        context=router.answer_contract('Change it for cursor paging.',prior)
        self.assertIn('Review API pagination.',context)
        self.assertNotIn('stale claim',context)
        self.assertFalse(router.answer_contract('Explain matrix rotations.',prior))
        self.assertFalse(router.answer_contract('Change it.',dict(prior,outcome='needs-work')))

    def test_explicit_answer_formats(self):
        from turn_policy import concise_answer
        block='```js\nfn(value)\n```'
        reply='First\n'+block+'\nResult\n'+block
        self.assertEqual(concise_answer('One-line change?',reply,engineering=True),block)
        self.assertEqual(concise_answer('Explain this one-line change',reply,engineering=True),reply)
        different=reply.replace('value','other',1)
        self.assertEqual(concise_answer('One-line change?',different,engineering=True),different)
        self.assertEqual(concise_answer('Just the number.', '7 - 2 = 5',numeric=True),'5')
        self.assertEqual(concise_answer('Just the number.', '5 or 6',numeric=True),'5 or 6')
