import unittest
from literal_check import result

class Checks(unittest.TestCase):
    def test_expression(self):
        first="In Python, values = [6,9,1,2]. What is sum(values[1:])?"
        self.assertEqual(result(first,None),'12')
        self.assertEqual(result("What is values[-1]?",{'user':first}),'2')

    def test_abstain(self):
        for expr in ('obj.pop()', 'globals()', 'obj ** 999', 'obj.__class__', 'obj / 0', 'open(obj)', 'obj * "x"', 'obj + missing'):
            self.assertIsNone(result('In Python, obj = 4. What is '+expr+'?',None))
        self.assertIsNone(result('What is obj[1]?',None))

    def test_literal_sequence_methods_and_decimals(self):
        prior={'user':"In Python, token = 'aardvark'. What is len(token)?"}
        self.assertEqual(result("What is token.index('v')?",prior),'4')
        self.assertEqual(result("What is token.count('a')?",prior),'3')
        self.assertIsNone(result("What is token.format(4)?",prior))
        self.assertIsNone(result("In Python, x = 42.25. What is x+1?",None))

    def test_equations(self):
        from literal_check import equation
        self.assertEqual(equation('(11 + 4) × 9 = 125'),'135')
        self.assertEqual(equation('22-7'),'15')
        for bad in ['delete(0)', '2**100000', '3 / 0', '5-4 = 1 or 2', '2.99']:
            self.assertIsNone(equation(bad))
