import unittest
from studio_agent import assertion_owner
class Ownership(unittest.TestCase):
    def test_unique(self):
        files={'one.py':'def encode(value):return value','two.py':'from one import encode\ndef render(x):return encode(x)'}
        def match(line):return assertion_owner(files,'    assert '+line+'\nAssertionError')
        self.assertEqual(match('render(3)==4'),{'two.py'})
        self.assertEqual(match('encode(4)==5'),{'one.py'})
        for line in ['render(encode(4))','x.render(3)','False, "render()"','render(']:
            self.assertIsNone(match(line))
        files['third.py']='async def render(value):return value'
        self.assertIsNone(match('render(3)'))
