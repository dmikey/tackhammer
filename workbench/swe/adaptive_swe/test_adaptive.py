import tempfile
import unittest
from pathlib import Path
from adaptive_swe.operators import variants,structural,proposals,render
from adaptive_swe.routing import Memory


class TestAdaptive(unittest.TestCase):
    def test_scoped_identifier(self):
        for v in ['s','value','items']:
            source=f'{v} = None\nif not {v}:\n    print(0)\nelif item in {v}:\n    pass\n'
            self.assertFalse(list(variants('Collection.remove returns empty value for items',source)))
    def test_absent_and_empty(self):
        source='self.entries = None\nif not self.entries:\n    pass\nelif key in self.entries:\n    pass\n'
        candidate,=variants('The empty entries list is ignored',source)
        self.assertIn('is None',candidate[2])
    def test_unanchored_transform(self):
        self.assertFalse(list(variants('out.replace(x, y)','out.replace(x, y)\n')))
    def test_buffer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'format.py').write_text('out[index] = data\nout.replace(x, y)\n')
            option,=proposals(root,'format.py drops edits to out.replace(x, y)')
            self.assertIn('+out[:] = out.replace(x, y)',render(root,option))
    def test_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            m=Memory(Path(tmp))
            m.remember('guard','old','patch','failed')
            m.remember('guard','old','patch','failed')
            m=Memory(Path(tmp))
            self.assertEqual(m.lookup('guard'),[('old','failed')])
            self.assertTrue(m.rejected('patch'))
            self.assertFalse(m.rejected('next'))
    def test_count(self):
        source="""class Report:
    def total(self):
        counts = Counter()
        return sum(counts.values()), dict(counts)
"""
        edit,=structural('Report.total zero records should yield {}',source)
        self.assertIn('if v}',edit[2])
        self.assertFalse(list(structural('Report.total needs a docstring',source)))

    def test_strict_comparison_only(self):
        source="""def __eq__(self, obj):
    try:
        obj = sympify(obj)
    except SympifyError:
        return False
"""
        problem="__eq__ parses an unknown repr"
        edit,=variants(problem,source)
        self.assertIn("sympify(obj, strict=True)",edit[2])
        self.assertFalse(list(variants(problem,source.replace('__eq__','parse'))))
        self.assertFalse(list(variants(problem,source.replace('SympifyError','KeyError'))))

    def test_sign_requires_matching_trace(self):
        statement='if S(term.args[0]).is_negative:'
        source=f'def _print_Sum(self, term):\n    {statement}\n        return True\n'
        self.assertFalse(list(variants('print Sum',source)))
        edit,=variants('print Sum\n'+statement,source)
        self.assertIn('term.as_coeff_mmul()',edit[2])

    def test_specific_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            memory=Memory(Path(tmp))
            for n in range(4):
                memory.remember('guard',str(n),'patch'+str(n),'failed')
            memory.remember('guard','3','new','verified')
            self.assertEqual(dict(memory.evidence('guard','3')),{'failed':1,'verified':1})
            self.assertFalse(memory.evidence('protocol','3'))

    def test_empty_serialization(self):
        source='if obj.note:\n    row.append(obj.note)\n'
        edit,=variants('empty note becomes None',source)
        self.assertIn('note is not None',edit[2])
        self.assertFalse(list(variants('empty note becomes None',source.replace('append(obj.note)','append(obj.id)'))))

    def test_feature_requires_explicit_evidence(self):
        source='db = connections[key]\nself.enabled = config.active\n'
        problem='self.enabled needs config.active and db.features.supported'
        edit,=variants(problem,source)
        self.assertIn('config.active and db.features.supported',edit[2])
        self.assertFalse(list(variants(problem.replace('config.active','another flag'),source)))

    def test_rejected_first_candidate_does_not_starve_next(self):
        from adaptive_swe.routing import Solver
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'example.py').write_text('answer = 0\n')
            solver=Solver.__new__(Solver)
            solver.memory=Memory(root)
            solver.infer=lambda parts,query: dict(choice='guard')
            options=[(1.,'example.py',0,'guard',f'answer = {n}\n','range',1.,1) for n in (1,2)]
            solver.memory.remember('guard','range',render(root,options[0]),'failed')
            patch,meta=solver(root,'Change the default','',options)
            self.assertIn('+answer = 2',patch)
            self.assertEqual(meta['attempts'][0]['history'],{'failed':1})

    def test_review_can_veto(self):
        from adaptive_swe.routing import Solver
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'example.py').write_text('result = False\n')
            solver=Solver.__new__(Solver)
            solver.memory=Memory(root)
            solver.infer=lambda parts,query: dict(choice='abstain',relative=[-10]*4+[0])
            option=(1.,'example.py',0,'guard','result = True\n','guard',1.,1)
            patch,meta=solver(root,'Check result','',[option])
            self.assertFalse(patch)
            self.assertEqual(len(meta['trace']),3)
