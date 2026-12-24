"""Short, model-free replay and failure probes. Run from workbench."""
import unittest
from verified_plan import Step,apply,verify,ledger,prior_user,revised,solve,sequence

def propose(*labels):
    return lambda _: [(label,.8) for label in labels]

class CheckedPlanTests(unittest.TestCase):
    def test_chain(self):
        self.assertEqual(sequence('Reverse [4, 3, 4, 8], then remove duplicates, then sum.',propose('reverse','unique','total')),15)
        self.assertEqual(sequence('Uppercase "perch", then reverse.',propose('upper','reverse')),'HCREP')

    def test_verifier_rejects_valid_looking_outputs(self):
        for old,op,args,wrong in [
            ([3,1,2],'sort',(),[1,1,3]),('abc','reverse',(),'bac'),
            ('lake','upper',(),'LAKE!'),(9,'add',(4,),5),
            ('abcd','even_positions',(),'ac'),('abc','rotate_left',(2,),'bca')]:
            with self.subTest(op=op), self.assertRaises(ValueError):
                verify(old,Step(op,args),wrong)

    def test_changed_operand(self):
        old='Started with 12 bags of 7. Sold 15. How many left? Just the number.'
        rows=[dict(user=old,assistant='112')]
        q='Use 8 instead of 7. Return only the number.'
        self.assertEqual(solve(q,prior_user(rows,q),propose('keep','loss')),81)
        with self.assertRaises(ValueError):revised('12 plus 12','13 instead of 12')
        with self.assertRaises(ValueError):revised('12 plus 3','13 instead of 12 plus 5')

    def test_replay_without_trusting_answers(self):
        first='Reverse "cold". Output only the result.'
        q='Uppercase that result. Output only the result.'
        rows=[dict(user=first,assistant='invented')]
        self.assertEqual(solve(q,prior_user(rows,q),lambda xs:propose('reverse' if 'Reverse' in xs[0] else 'upper')(xs)),'DLOC')

    def test_context_boundary(self):
        old=dict(user='Reverse "wind". Give just the answer.',assistant='dniw')
        self.assertIsNone(prior_user([old],'New topic. Continue.'))
        for item in [dict(observation='MCP'),dict(response_state='failed'),dict(timer_setup=True),dict(pending_tool='ask'),dict(source_paths=['notes'])]:
            self.assertIsNone(prior_user([old,{**old,**item}],'What was that result?'))

    def test_uncertain_partial_and_overflow(self):
        with self.assertRaises(ValueError):sequence('Reverse "spring"',lambda _:[('reverse',.01)])
        with self.assertRaises(ValueError):sequence('Reverse "spring", then uppercase',propose('reverse'))
        with self.assertRaises(ValueError):apply('a'*239,Step('append',('xy',)))
        with self.assertRaises(ValueError):ledger('10 pairs and 8 more. Minus 2.',propose('keep','loss'))
        with self.assertRaises(ValueError):ledger('5 teams and 3.5 more.',propose('keep','gain'))
        with self.assertRaises(ValueError):solve('Send the reversed list [1, 2] only.',None,propose('reverse'))

    def test_inverse_checks(self):
        self.assertEqual(apply('abcd',Step('rotate_left',(5,))),'bcda')
        self.assertEqual(apply([9,8,7,6],Step('odd_positions',())),[9,7])
        self.assertEqual(apply(['blue','tan'],Step('upper',(),True)),['BLUE','TAN'])
        self.assertEqual(ledger('6 bins of 7, 3 bins of 8, removed 9.',propose('keep','keep','loss')),57)

    def test_correction_anchors(self):
        original='15 crates of 11, sold 17.'
        self.assertEqual(revised(original,'15 crates held 14 oranges each, not 11.'),'15 crates of 14, sold 17.')
        with self.assertRaises(ValueError):revised(original,'13 crates held 14 oranges each, not 11.')
        with self.assertRaises(ValueError):revised(original,'15 crates held 14 oranges each, not 11. Also add 3.')

    def test_independent_ledger(self):
        from unittest.mock import patch
        with patch('quantity_slots.evaluate',return_value=0):
            with self.assertRaises(ValueError):ledger('12 bins of 6, removed 9.',propose('keep','loss'))
        with self.assertRaises(ValueError):ledger('12 bins of 6, cost 9.',propose('keep','unrelated'))
        with self.assertRaises(ValueError):ledger('12 bins of 6, removed 9.',lambda _:[('keep',.95),('loss',.01)])
