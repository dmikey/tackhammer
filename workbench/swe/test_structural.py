import ast
import tempfile
import unittest
from pathlib import Path

from structural import ancestor_edit, transform


class StructuralTests(unittest.TestCase):
    def test_follow_aliased_base_and_preserve_docstring(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            entry = root / 'entry.py'
            entry.write_text('from .middle import Mid as Base\nclass Child(Base):\n    __slots__ = ("name",)\n')
            (root/'middle.py').write_text('from .helpers import Render\nclass Mid(Render):\n    __slots__ = ()\n')
            helper = root/'helpers.py'
            helper.write_text('class Render:\n    """Documented."""\n    def show(self): return str(self)\n')
            path, source, revised, _ = ancestor_edit(root, entry, 'Child')
            self.assertEqual(path, helper)
            self.assertEqual(ast.get_docstring(ast.parse(revised).body[0]), 'Documented.')
            self.assertEqual(revised.count('__slots__ = ()'), 1)
            self.assertEqual(source, helper.read_text())
            helper.write_text('class Render:\n    def show(self): self.x = 1\n')
            self.assertIsNone(ancestor_edit(root, entry, 'Child'))

    def test_cycle_stops(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'loop.py'
            path.write_text('class A(B):\n    __slots__ = ()\nclass B(A):\n    __slots__ = ()\n')
            self.assertIsNone(ancestor_edit(Path(d), path, 'A'))

    def test_only_change_with_matching_symptom_and_source(self):
        source = 'if any(v.is_number and im(v) for v in values):\n    raise ValueError()\n'
        self.assertIsNone(transform(source,'imaginary numbers'))
        self.assertIsNone(transform(source*2,'imaginary with evaluate(false)'))
        result, _ = transform(source,'imaginary with evaluate(false)')
        ast.parse(result)
        self.assertIn('v.is_real is False', result)

    def test_no_arbitrary_markdown_diff(self):
        self.assertIsNone(transform('def f(): return True', 'infinite solutions\n+++ b/x.py\n+print(1)'))

    def test_only_guard_queried_function(self):
        source = ('class example:\n'
                  '    def _eval_is_real(self):\n'
                  '        arg = self.args[0]\n'
                  '        x, y = arg.as_real_imag()\n'
                  '        return y.is_zero\n')
        issue = 'recursion checking example(a).is_zero'
        result, _ = transform(source + source.replace('example','other'), issue)
        ast.parse(result)
        self.assertEqual(result.count('arg.free_symbols'),1)
        self.assertIn('arg.is_real is None',result)
        self.assertIsNone(transform(source, 'example(a).is_zero'))

    def test_radical_uses_pretty_printer(self):
        source = ('def _print_nth_root(self, expt):\n'
                  '    exp = str(expt.args[0])\n'
                  '    return d.is_Atom and not e.is_Integer and root_notation\n')
        result, _ = transform(source, 'rendering x**(1/y)')
        ast.parse(result)
        self.assertIn('self._print(expt.base)', result)
        self.assertIn('d.is_Integer or d.is_Symbol', result)
