import ast
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import guard_teacher
import residual_head as head
from structural_routes import search


class GuardRoutes(unittest.TestCase):
    def test_splits(self):
        train,dev=[guard_teacher.examples(split) for split in ('train','dev')]
        self.assertEqual(len({q for _,q in train+dev}),64)
        self.assertEqual((len(train),len(dev)),(48,16))

    def test_head(self):
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'test.npz'
            w=np.zeros((2,5))
            w[0,2]=3
            np.savez(file,weights=w,mean=np.zeros(2),labels=head.LABELS)
            with patch.object(head,'extract',return_value=np.array([1,0,2,1,0,0,0])):
                self.assertEqual(head.predict(None,None,'',file),'siblings')
            with patch.object(head,'extract',return_value=np.full(7,np.nan)):
                self.assertEqual(head.predict(None,None,'',file),'abstain')
            np.savez(file,weights=w,mean=np.zeros(2),labels=head.LABELS[::-1])
            with self.assertRaises(ValueError):
                head.predict(None,None,'',file)

    def test_shared_printing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'types.py').write_text('class RangeBase: pass\nclass Low(RangeBase, Application): pass\nclass High(RangeBase, Application): pass\n')
            (root/'format.py').write_text("""class TargetPrinter:
    def _print_Function(self, obj):
        return self.stringify(obj.args)
def output_code(x): pass
""")
            hit,=search(root,'output_code fails for Low\nLow(x) should give Low[x]')
            ast.parse(hit[-1])
            self.assertIn('_print_RangeBase = _print_Function',hit[-1])
            self.assertFalse(search(root,'output_code fails for Low\nLow(x)'))

    def test_signs_require_shared_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'sibling.py').write_text('from .util import svd_flip\nx, y = svd_flip(x,y)')
            source="""import numpy as np
from scipy.linalg import eigh
class Projection:
    def train(self):
        if dense:
            self.s, self.u = eigh(X)
        else:
            self.s, self.u = eigsh(X)
        order = self.s.argsort()
"""
            path=root/'kernel.py'
            path.write_text(source)
            issue='Projection kernel signs vary'
            hit,=search(root,issue)
            ast.parse(hit[-1])
            self.assertIn('svd_flip(self.u',hit[-1])
            path.write_text(source.replace('self.u = eigsh','self.v = eigsh'))
            self.assertFalse(search(root,issue))
