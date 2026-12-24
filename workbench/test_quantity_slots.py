import unittest
from unittest.mock import Mock, patch
from quantity_slots import bind,evaluate,infer


class Quantities(unittest.TestCase):
    def test_distinct_and_sensitive(self):
        msg,vals,k=bind('3 crates with 9 plates each, plus 3 loose. Number only.')
        self.assertIn('@A crates with @B plates each, plus @C loose',msg[1]['content'])
        self.assertEqual(evaluate('A * B + C',vals,k),30)
        for name in vals:
            changed=dict(vals)
            changed[name]+=1
            self.assertNotEqual(evaluate('A * B + C',changed,k),30)
        for expr in ('A * B + A','A * B','A + B - B','A*B+D','A*B+P','A*B+9','A**B+C',
                     'A/B+C','A.__class__','exec(A)','(A + B) * C #'):
            with self.subTest(expr=expr),self.assertRaises((ValueError,SyntaxError)):
                evaluate(expr,vals,k)

    def test_edit_independent_of_bad_prior(self):
        q='11 bundles of 14 cards, then give away 8. Total only.'
        for recorded in [146,162]:
            _,vals,k=bind('Each bundle held 17, not 14. Correct the total.',(q,recorded))
            self.assertEqual(evaluate('A*D-C',vals,k),179)
            for expr in ('A*B-C','A*D','A*D-C+E','P+D','P+B+D'):
                with self.assertRaises(ValueError):evaluate(expr,vals,k)
        _,vals,k=bind('Use that total and distribute 6 more. Number only.',(q,146))
        self.assertEqual(evaluate('P-D',vals,k),140)

    def test_limits(self):
        for q in ('About 7 to 9 dogs','6.4 plus 7','-2 plus 3','[1, 2, 3]','3:15 and 4:00',
                  '7 unknown batches of 9', ' '.join(str(i) for i in range(17))):
            with self.assertRaises(ValueError):bind(q)
        with self.assertRaises(ArithmeticError):evaluate('A//B',dict(A=3,B=0),0)
        with self.assertRaises(ValueError):evaluate('A*B',dict(A=2**100,B=2**100),0)

    def test_guard_and_release(self):
        bank=Mock()
        gen=Mock(return_value=dict(ids=[1],peak=1,tps=4))
        tok=Mock()
        tok.decode.return_value='A+B'
        with patch('reconstruct.checked_folder',return_value='weights'):
            self.assertIsNone(infer({},'Write only 2 stories with 3 characters',None,tok,bank,'',gen,None,Mock()))
            bank.select.assert_not_called()
            self.assertIsNone(infer({},'How many across 3 groups of 5 and 7 more?',None,tok,bank,'',gen,None,Mock()))
            bank.select.assert_called_with(None)

    def test_intent_abstains_and_handles_missing_history(self):
        from quantity_slots import classify_update
        spec={'weights':{'correct':-1.,'using':1.,'@':0.,'then':1.},'threshold':.3}
        self.assertIsNone(classify_update('Different wording',spec))
        self.assertIsNone(classify_update('Correct using 17.',spec))
        self.assertFalse(classify_update('Correct 17.',spec))
        self.assertTrue(classify_update('Then add 17.',spec))

    def test_gate_rejects_stale_previous_value(self):
        import json
        from pathlib import Path
        spec={'revision_gate':{'weights':{'correct':-1.,'@':0.},'threshold':.2}}
        tok=Mock()
        tok.decode.return_value='P + C'
        gen=Mock(return_value=dict(ids=[2],tps=4,peak=1))
        bank=Mock()
        with patch('reconstruct.checked_folder',return_value=Path('weights')),patch('pathlib.Path.read_text',return_value=json.dumps(spec)):
            result=infer({},'Correct the total using 11 per case.',None,tok,bank,'',gen,None,Mock(),
                         prior=('5 cases of 9. Give only the total.',45))
        self.assertIsNone(result)
        gen.assert_called_once()
        bank.select.assert_called_with(None)
