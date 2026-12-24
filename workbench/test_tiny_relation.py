import unittest
from pathlib import Path
from unittest.mock import patch
from tiny_relation import inverse
class InverseTests(unittest.TestCase):
    def check(self,values,question='Which of the two has Ash as its symbol?',extra=None):
        rows=[dict(user='What is the symbol of Vale?'),dict(user='And Lake?')]
        if extra:rows[-1].update(extra)
        with patch('reference_context.find',side_effect=values):
            return inverse(question,rows,Path(__file__))
    def test_swap(self):
        for a,b in [('Ash','Pine'),('Pine','Ash')]:
            result=self.check([('Lake',f'The symbol of Lake is {a}.'),('Vale',f'{b} is the symbol of Vale.')])
            self.assertEqual(result['answer'],'Lake.' if a=='Ash' else 'Vale.')
    def test_no_guess(self):
        for value in [None,('Vale','The symbol of Vale is Ash.'),('Vale','Ash and Elm is the symbol of Vale.'),('Vale','The symbol of Vale might be Pine.')]:
            self.assertIsNone(self.check([('Lake','The symbol of Lake is Ash.'),value]))
        self.assertIsNone(self.check([],extra={'attachments':['example']}))
        self.assertIsNone(self.check([],question='Which of the two has Ash as its name?'))
    def test_no_substrings(self):
        self.assertIsNone(self.check([('Lake','The symbol of Lake is Ash Tree.'),('Vale','The symbol of Vale is Ashland.')]))
