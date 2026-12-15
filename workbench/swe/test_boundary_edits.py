import ast
import unittest

from structural import normalize_array_index, transform, unicode_literals


class BoundaryEdits(unittest.TestCase):
    def test_preserve_rank_check(self):
        source = '''class Array:
    def _check_index_for_getitem(self, index):
        index = (index, )
    def _parse_index(self, index):
        if isinstance(index, (SYMPY_INTS, Integer)):
            raise ValueError("Only a tuple index is accepted")
        if len(index) != self._rank:
            raise ValueError("Wrong rank")
        return index
'''
        revised = normalize_array_index(source)
        scope = dict(SYMPY_INTS=int, Integer=int)
        exec(revised, scope)
        array = scope['Array']()
        array._rank = 1
        self.assertEqual(array._parse_index(-1), (-1,))
        array._rank = 2
        with self.assertRaises(ValueError):
            array._parse_index(1)
        self.assertEqual(array._parse_index((1, 0)), (1, 0))
        other = source.replace('_check_index_for_getitem', 'other')
        self.assertEqual(normalize_array_index(other), other)

    def test_literal_and_call(self):
        source = '''import re
Function = lambda name: lambda arg: (name, arg)
class Parser:
    _literal = r"[A-Za-z][A-Za-z0-9]*"
    _node_conversions = {"Sin": True}
    def _from_tokens_to_fullformlist(self, expr):
        return Function(expr[0])
    def _from_mathematica_to_tokens(self, s):
        return s
    def parse(self, s):
        s2 = self._from_mathematica_to_tokens(s)
        return s2
'''
        scope = {}
        exec(unicode_literals(source), scope)
        parser = scope['Parser']()
        self.assertRegex('β2', '^' + parser._literal + '$')
        self.assertEqual(parser.parse('Sin(θ)'), ('Sin', 'θ'))
        for expr in ('x(θ)', 'Sin[x]', 'Sin(x)', 'x(y+1)', 'Foo(θ)'):
            self.assertEqual(parser.parse(expr), expr)
        self.assertIsNone(unicode_literals(source * 2))

    def test_modulus_requires_cycle_and_symptom(self):
        source = '''class Abs(Base):
    def eval(arg):
        if arg != conj and arg != -conj:
            return sqrt(expand_mul(arg*conj))
'''
        self.assertIsNone(transform(source, 'recursion'))
        revised, op = transform(source, 'recursion is_zero')
        ast.parse(revised)
        self.assertEqual(op, 'real-modulus')
        self.assertIn('is_extended_real is not True', revised)
