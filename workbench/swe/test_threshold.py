import ast
import tempfile
import unittest
from pathlib import Path

from contract_extensions import search
from threshold_teacher import examples

class Threshold(unittest.TestCase):
    def find(self, source, issue, peer='', peer_name='peer.py'):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'logic.py').write_text(source)
            if peer:
                path=root/peer_name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(peer)
            hits=search(root,issue)
            for hit in hits:
                ast.parse(hit[-1])
            return hits

    def test_split(self):
        train,dev=[list(examples(s)) for s in ('train','dev')]
        self.assertEqual((54,24),(len(train),len(dev)))
        self.assertEqual(len(set(q for l,q in train+dev)),78)
        self.assertFalse({q.splitlines()[0] for _,q in train}&{q.splitlines()[0] for _,q in dev})

    def test_directory(self):
        source="""def show(self):
    try:
        os.getcwd()
        abspath = False
    except OSError:
        abspath = True
    return self.config.format(abspath=abspath)
"""
        issue='relative directory changed'
        self.assertFalse(self.find(source,issue))
        hit,=self.find(source,issue,'start = self.invocation_params.dir','config/__init__.py')
        self.assertIn('os.getcwd() != os.fspath(',hit[-1])
        self.assertIn('except OSError:',hit[-1])

    def test_header(self):
        source="""from .peer import Writer
class Rows:
    start_line = 4
class Report(Writer):
    _format_name = "report"
    data_class = Rows
    def __init__(self):
        super().__init__(center=True)
    def write(self, rows):
        return [rows[1]] + rows + [rows[1]]
"""
        issue='write output.report with header_rows'
        self.assertFalse(self.find(source,issue))
        hit,=self.find(source,issue,'class Writer:\n    def __init__(self,header_rows=None):\n        self.header.header_rows = header_rows\n')
        self.assertIn('len(self.header.header_rows) + 3',hit[-1])
        self.assertIn('center=True, header_rows=header_rows',hit[-1])

    def test_error_order_and_duplicates(self):
        source="""class FieldProblem(Exception):
    def __init__(self, value):
        if isinstance(value, list):
            self.error_list=value
        elif isinstance(value, dict):
            self.error_dict=value
        else:
            self.message=value
            self.code=None
            self.params={'values':[1,2]}
"""
        hit,=self.find(source,'FieldProblem __eq__ should ignore order')
        ns={}
        exec(hit[-1],ns)
        problem=ns['FieldProblem']
        a,b=problem('a'),problem('b')
        left=problem({'x':[a,b]})
        right=problem({'x':[b,problem('a')]})
        self.assertEqual(left,right)
        self.assertEqual(hash(left),hash(right))
        self.assertNotEqual(left,problem({'x':[a,a,b]}))
        self.assertNotEqual(left,problem({'y':[a,b]}))
        self.assertNotEqual(a,'a')
