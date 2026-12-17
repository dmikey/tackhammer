import json, tempfile, unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch
from contrast_teacher import examples
from source_retry import shortlist
from guest_profiles import packages

class ContrastChecks(unittest.TestCase):
    def test_teacher(self):
        train,probe=examples('train'),examples('probe')
        issues=lambda pairs:{q.splitlines()[0] for _,q in pairs}
        self.assertFalse(issues(train)&issues(probe))
        for rows in (train,probe):
            labels=Counter(l for l,_ in rows)
            self.assertEqual(len(labels),5)
            self.assertEqual(len(set(labels.values())),1)
            self.assertEqual(len(set(rows)),len(rows))
            for context in {q.partition('Evidence:')[0] for _,q in rows}:
                self.assertEqual(len({l for l,q in rows if q.startswith(context)}),5)

    def test_live_diagnostic_and_shared_helper(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/'aaa.py').write_text('def demo():\n    """Sample app.F312."""\n    pass\n')
            (p/'implementation.py').write_text("""def render():
    return 'app.F312', left(), right()

def left():
    return common()

def right():
    return common()

def common():
    return 1
""")
            (p/'test_dummy.py').write_text("def render(): return 'app.F312'")
            ranked=shortlist(p,'Rendered diagnostic app.F312')
            self.assertEqual([x[4] for x in ranked[:2]],['render','common'])
            self.assertFalse(any(r[1].startswith('test') for r in ranked))

    def test_package_isolation(self):
        with patch.dict('os.environ',{'SWE_PY37':'1','SWE_NUMPY118':'1','SWE_PYTEST71':'1'}):
            names=lambda k:[row[1] for row in packages(k)]
            self.assertTrue(any('3.7.10' in x for x in names('sympy')))
            self.assertTrue(any('numpy-1.18.' in x for x in names('astropy-legacy')))
            self.assertFalse(any('numpy-1.18.' in x for x in names('astropy')))
        with patch.dict('os.environ',{},clear=True):
            self.assertFalse(any('3.7.10' in x for x in names('sympy')))

    def test_ambiguous_edits_rejected(self):
        from source_retry import parse_response
        views=[('a.py',0,1,['x = 1\n']),('b.py',0,1,['y = 2\n'])]
        self.assertIsNone(parse_response('1 1\ny = 3',views))
        self.assertIsNone(parse_response('0 1 2\nx = 3',views))
        self.assertEqual(parse_response('1 1 1\n```python\ny = 3\n```',views),(1,'EDIT 1 1\ny = 3'))

    def test_named_operand_outranks_unrelated_overloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for typ in ('Angle','Duration'):
                (p/(typ+'.py')).write_text(f'class {typ}:\n    def __add__(self, x): return x\n')
            ranked=shortlist(p,'Duration addition is inconsistent\n>>> t + x')
            self.assertEqual(ranked[0][1],'Duration.py')
