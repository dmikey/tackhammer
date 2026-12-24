import unittest
from flow_anchor import infer


class Trace(unittest.TestCase):
    def test_producer_and_guard(self):
        src="""def normalize(raw):
    return raw.lower()
def check(value):
    if not value: raise TypeError('missing account number')
def handle(raw):
    return check(normalize(raw))
"""
        self.assertEqual(infer(src,'Error: missing account number')[:2],(1,2))
        self.assertIsNone(infer(src,'missing account'))
        self.assertIsNone(infer(src+'def other(x): return check(x)\n','missing account number'))

    def test_unused_option(self):
        src='def calculate(x, digits=0): return round(x,digits)\ndef display(x, digits=0): return calculate(x)\n'
        self.assertEqual(infer(src,'display ignores digits but calculate accepts it')[:2],(2,2))
        self.assertIsNone(infer(src.replace('calculate(x)','calculate(x,digits)'),'display ignores digits but calculate accepts it'))
