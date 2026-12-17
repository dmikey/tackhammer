from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from feedback_repair import options,propose

class FeedbackTests(unittest.TestCase):
    def test_siblings_need_named_owners(self):
        source='class Hot:\n    size = 1\nclass Cold:\n    size = 1\nclass Other:\n    size = 1\n'
        def candidates(issue):
            return list(options(source,issue,'    size = 1','    size = 2'))
        self.assertFalse(candidates('Change Hot only'))
        [(kind,_,text)]=candidates('Normalize Hot and Cold')
        self.assertEqual(kind,'siblings')
        self.assertEqual(text,source.replace('size = 1','size = 2',2))

    def test_protocol_requires_unique_delegate(self):
        source='class Stack:\n    def __getitem__(self, pos):\n        return self.items[pos]\n'
        def propose_length(s):
            return list(options(s,'Stack needs __len__','x','y'))
        [(_,_,text)]=propose_length(source)
        self.assertIn('return len(self.items)',text)
        self.assertFalse(propose_length(text))
        self.assertFalse(propose_length(source.replace('self.items[pos]','self.items[pos],self.ids[pos]')))

    def test_precondition_from_multiple_peers(self):
        s="""class T:
    def check(self,name):
        if not name:raise ValueError
    def a(self):
        self.check('a')
    def b(self):
        self.check('b')
    def send(self):
        'doc'
        return 0
"""
        issue='send() should raise on invalid use'
        [(_,_,text)]=options(s,issue,'x','y')
        self.assertIn("self.check('send')\n        return 0",text)
        self.assertFalse(list(options(text,issue,'x','y')))
        self.assertFalse(list(options(s.replace("self.check('a')","pass"),issue,'x','y')))

    def test_early_guard(self):
        s='if a == 0:\n    pass\n'
        [(_,_,text)]=options(s,'comparison fails','if a == 0:', 'if a == 0 or (isinstance(a, int) and a == 0):')
        self.assertEqual(text,'if isinstance(a, int) and a == 0:\n    pass\n')
        self.assertFalse(list(options(s,'issue','if a == 0:', 'if a == 0 or (isinstance(b, int) and a == 0):')))

    def test_helper(self):
        s='def peer(o):return freeze(o.bar)\nclass Row:\n    def key(self):\n        return (\n            self.tags,\n        )\n'
        [(_,_,text)]=options(s,'Row should freeze tags','x','y')
        self.assertIn('freeze(self.tags)',text)

    def test_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(propose(Path(d),'issue','+++ b/../escape.py',None)[0])

    def test_unknown_receiver_field(self):
        from feedback_anchor import unsupported_reference
        s='class Store:\n    def value(self):\n        return self.data\n'
        self.assertTrue(unsupported_reference(s,3,'return self._missing'))
        self.assertFalse(unsupported_reference(s,3,'return self.data or []'))

    def test_prefer_slice_over_fallback(self):
        source="""class Lookup:
    def __getitem__(self, key):
        if isinstance(key, slice):
            return self.values[key]
        return self.names[key]
"""
        [(_,_,text)]=options(source,'Lookup lacks __len__','x','y')
        self.assertIn('return len(self.values)',text)

    def test_quoted_line(self):
        from feedback_anchor import anchor
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'render.py'
            code='buffer.write(format(message))'
            path.write_text(code)
            self.assertEqual(anchor(Path(d),'See render.py\n'+code)[:2],(path,1))
            path.write_text(code+'\n'+code)
            self.assertIsNone(anchor(Path(d),'See render.py\n'+code))

    def test_metadata_follows_original(self):
        from repair_contract import metadata_repairs
        s="""from functools import partial as bind, update_wrapper
def apply(fn, obj):
    proxy = bind(fn.__get__(obj))
    return proxy
"""
        issue='The partial lost the original metadata'
        [(_,_,text)]=metadata_repairs(s,issue)
        self.assertIn('update_wrapper(bind(fn.__get__(obj)), fn)',text)
        self.assertFalse(list(metadata_repairs(s.replace('fn.__get__(obj)','fn'),issue)))
        self.assertFalse(list(metadata_repairs(s,'Other request')))

    def test_ignored_transform(self):
        from repair_contract import ignored_transform
        s='def emit(result):\n    result[0] = 2\n    result.round(2)\n'
        issue='result.round(2) returns a copy'
        self.assertEqual(ignored_transform(s,3,issue),'result[:] = result.round(2)')
        self.assertIsNone(ignored_transform(s,3,'result.round(2) works in place'))
        self.assertIsNone(ignored_transform(s.replace('result[0]','other[0]'),3,issue))
