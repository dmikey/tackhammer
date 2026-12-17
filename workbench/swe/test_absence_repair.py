import tempfile
import unittest
from pathlib import Path
from absence_repair import candidates
from absence_teacher import examples


class Contracts(unittest.TestCase):
    def find(self, source, issue):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'model.py').write_text(source)
            (root/'test_model.py').write_text(source)
            hits = candidates(root, issue)
            for _, _, _, edit in hits:
                compile(edit, 'edited', 'exec')
            return hits

    def test_empty(self):
        source = """class Filter:
    def __init__(self):
        self.keys = None
    def accept(self, k):
        if not self.keys:
            return True
        else:
            return k in self.keys
"""
        hit, = self.find(source, 'empty keys treated as missing')
        ns = {}
        exec(hit[-1],ns)
        obj = ns['Filter']()
        self.assertTrue(obj.accept(1))
        obj.keys = []
        self.assertFalse(obj.accept(1))
        self.assertFalse(self.find(source.replace('= None','= []'),'empty keys treated as missing'))
        self.assertFalse(self.find(source,'empty values ignored'))

    def test_operand(self):
        source = """class Pair:
    def join(self, rhs):
        if self.flags is None and rhs is not None:
            return list(rhs.flags)
        elif rhs is None:
            return list(self.flags)
        else:
            return self.flags + rhs.flags
"""
        hit, = self.find(source, 'flags missing from one input')
        ns = {}
        exec(hit[-1],ns)
        a,b = ns['Pair'](),ns['Pair']()
        a.flags,b.flags = [1],None
        self.assertEqual(a.join(b),[1])
        self.assertEqual(b.join(a),[1])
        self.assertEqual(a.join(None),[1])
        b.flags = [2]
        self.assertEqual(a.join(b),[1,2])
        self.assertFalse(self.find(source.replace('list(rhs.flags)','[]'),'missing flags'))

    def test_sparse(self):
        source = """from collections import Counter
def tally(n, fast):
    bag = Counter()
    if fast:
        return n, {'ok': n}
    bag['ok'] += n
    return sum(bag.values()), dict(bag)
"""
        hit, = self.find(source,'tally should produce empty dict for zero')
        ns = {}
        exec(hit[-1],ns)
        for fast in (True, False):
            self.assertEqual(ns['tally'](0,fast),(0,{}))
            self.assertEqual(ns['tally'](3,fast),(3,{'ok':3}))
        self.assertFalse(self.find(source,'tally should preserve zero keys'))

    def test_hook(self):
        source = """class Field:
    def id_for_label(self, key):
        'Return None if no ID available'
        return key
class Caption(Field):
    text = 'hello'
"""
        hit, = self.find(source,'Caption label points at non-labelable text')
        ns = {}
        exec(hit[-1],ns)
        self.assertEqual(ns['Field']().id_for_label('x'),'x')
        self.assertIsNone(ns['Caption']().id_for_label('x'))
        self.assertFalse(self.find(source,'Caption label needs a different color'))

    def test_reports(self):
        rows = [q for split in ('train','dev','test') for _,q in examples(split)]
        self.assertEqual(len(set(rows)),70)
