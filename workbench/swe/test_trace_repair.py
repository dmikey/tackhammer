import tempfile
import unittest
from pathlib import Path
from trace_repair import identity, lifecycle, override
from trace_pairs import compare
from trace_teacher import examples


class TraceTests(unittest.TestCase):
    def test_identity_preserves_domain(self):
        source="""class Scale:
    def __mul__(self, other):
        product = self.factor * other.factor
        if product == 1:
            return 1
        elif isinstance(other, Scale):
            return product
        return self.factor * other

    def __truediv__(self, other):
        product = self.factor / other.factor
        if product == 1:
            return 1
        return product
"""
        [(label,_,edit)]=identity(source,'x * y collapses to 1')
        self.assertEqual(label,'protocol')
        scope={}
        exec(edit,scope)
        from fractions import Fraction
        from types import SimpleNamespace
        scale=scope['Scale']()
        scale.factor=Fraction(1)
        self.assertIsInstance(scale / scale,Fraction)
        self.assertIsInstance(scale * scale,Fraction)
        class Other:
            factor=Fraction(1)
            def __rmul__(self,left):return self
        other=Other()
        self.assertIs(scale * other,other)
        self.assertFalse(list(identity(source,'Problems with lists')))

    def test_lifecycle_requires_scaling(self):
        source="""class Box:
    def __init__(self):
        self._width = 10
    def __getstate__(self):
        state = super().__getstate__()
        return state
"""
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/'engine.py'
            path.write_text('box._original_width = box.width\n')
            self.assertFalse(list(lifecycle(source,'width doubles on unpickling',root)))
            path.write_text(path.read_text()+'width = zoom * box._original_width\n')
            [(_,_,edit)]=lifecycle(source,'width doubles on unpickling',root)
            scope={}
            exec(edit,scope)
            obj=scope['Box']()
            obj._original_width=5
            self.assertEqual(obj.__getstate__()['_width'],5)
            self.assertEqual(obj._width,10)

    def test_dispatch_through_intermediate_class(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'hooks.py').write_text("""class Base:
    def emit(self):
        if not self.get_active():
            return
class Middle(Base):
    pass
class Pulse(Middle):
    name = 'pulse'
    def emit(self):
        self.start()
        super().emit()
""")
            [(_,role,_,edit)]=override(root,'pulse ignores set_active(False)')
            self.assertEqual(role,'guard')
            self.assertIn('if not self.get_active():\n            return\n        self.start()',edit)
            self.assertFalse(list(override(root,'other ignores set_active(False)')))

    def test_unrelated_failures_are_visible(self):
        old=dict(status=1,cases={'a':'failed','b':'skipped'})
        new=dict(status=1,cases={'a':'passed','b':'skipped'})
        self.assertTrue(compare({'a'},old,new).startswith('targets repaired'))
        new['cases']['b']='failed'
        self.assertEqual(compare({'a'},old,new),'other results changed')
        del new['cases']['b']
        self.assertEqual(compare({'a'},old,new),'target or coverage mismatch')

    def test_teacher(self):
        rows=sum((examples(split) for split in ('train','dev','test')),[])
        self.assertEqual(len(rows),110)
        self.assertEqual(len({q[:500] for _,q in rows}),len(rows))
