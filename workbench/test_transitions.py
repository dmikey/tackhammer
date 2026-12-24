import unittest
from unittest.mock import patch
from transitions import decode, transition, evaluate, explicit_expression, infer

class StateTests(unittest.TestCase):
    def test_sequence(self):
        value,steps=decode('Reverse [6,4,2], then take the first 2 and sum them. Just the result.')
        self.assertEqual(evaluate(value,steps,['reverse','head','sum']),6)
    def test_text(self):
        value,steps=decode('Split "al|go" on "|", then join with "-" and uppercase.')
        self.assertEqual(evaluate(value,steps,['split','join','upper']),'AL-GO')
    def test_partial(self):
        with self.assertRaises(ValueError):evaluate('owl',[('uppercase',[]),('other',[])],['upper'])
        with self.assertRaises(ValueError):transition('divide',8,[3])
        with self.assertRaises(ValueError):transition('append','z'*240,['b'])
    def test_source(self):
        self.assertEqual(explicit_expression('Given [2,5,4] return `sum(xs[::-2])`',None),6)
        self.assertEqual(explicit_expression('Give `sorted(values)`',[2,1]),[1,2])
        self.assertIsNone(explicit_expression('Give `x+y`',[2,1]))
        with self.assertRaises((KeyError,ValueError)):explicit_expression('Give `open("a")`',None)
    def test_replay(self):
        for source,expected in [('14',18),('7',11)]:
            q={'history':[{'user':'How many?', 'assistant':source}]}
            with patch('transitions.predict',return_value=['add']):
                out=infer(q,'Add 4',None,None,None,lambda *_:None)
            self.assertEqual(out['answer'],str(expected))
    def test_context_and_format(self):
        value,steps=decode('[1, 3, 7] are this week’s readings. Multiply each reading by 3, then sum. Return only the total.')
        self.assertEqual(evaluate(value,steps,['multiply','sum']),33)
    def test_quoted_delimiters(self):
        value,steps=decode('Split "a and b" on " and ", then join with ", ". Only the answer.')
        self.assertEqual(evaluate(value,steps,['split','join']),'a, b')
    def test_intermediate_binding(self):
        seen=[]
        def choose(model,tok,texts,base):
            seen.extend(texts)
            return ['sum'] if len(seen)==1 else ['multiply']
        with patch('transitions.predict',side_effect=choose):
            out=infer({},'Sum [5,4], then multiply by 6.',None,None,None,lambda *_:None)
        self.assertEqual(out['answer'],'54')
        self.assertEqual(seen[1],'State 9 | multiply by 6')
    def test_abstention_discards_partial(self):
        with patch('transitions.predict',side_effect=[['sum'],['abstain']]):
            self.assertIsNone(infer({},'Sum [1,2], then explain why.',None,None,None,self.fail))
