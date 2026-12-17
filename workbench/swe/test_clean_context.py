import ast
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from clean_context import compact
from contract_search import search
from trace_repair import retry


class TestClean(unittest.TestCase):
    def test_select(self):
        from clean_context import select_adapter
        self.assertEqual(select_adapter('Missing __radd__ implementation','main','op'),'op')
        self.assertEqual(select_adapter('Rate * Quantity changes units','main','op'),'op')
        self.assertEqual(select_adapter('Missing configuration','main','op'),'main')
        self.assertEqual(select_adapter('File lib/site/entry.py','main','op'),'main')

    def test_budget(self):
        text=compact('Issue: '+'a'*750+'\nAttempt: bad edit\nEvidence: missing key. Local rank score 0.824.')
        self.assertLessEqual(len(text),500)
        self.assertTrue(text.endswith('Evidence: missing key.'))
        self.assertNotIn('bad edit',text)
        self.assertEqual(compact(text),text)
        self.assertEqual(compact('Evidence: raw'),'Evidence: raw')

    def find(self,code,issue):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'logic.py'
            path.write_text(code)
            hits=search(path.parent,issue)
            for _,_,_,edit in hits:
                ast.parse(edit)
            return hits

    def test_nonword(self):
        code=r'''import re
def parse(items):
    marks = "|".join(re.escape(x) for x in items)
    pattern = rf"({marks})\b"
    return re.compile(pattern)
'''
        hit,=self.find(code,'--marks fails with punctuation')
        ns={}
        exec(hit[-1],ns)
        pattern=ns['parse'](['?!','FIX'])
        for good in ['?!','?!:','FIX ','FIX:']:
            self.assertTrue(pattern.match(good))
        for bad in ['FIXED','?!x']:
            self.assertFalse(pattern.match(bad))
        self.assertFalse(self.find(code,'--marks fails with unicode'))

    def test_collection_contract(self):
        code="""def tags_option(arg) -> Set[str]:
    if arg is None:
        return 'base'
    return arg
def other_option(arg):
    return {x.strip() for x in arg.split(',') if x.strip()}
def accepts(name, config):
    return name == config.tags
"""
        hit,=self.find(code,'tags accepts multiple values')
        ns={'Set':set}
        exec(hit[-1],ns)
        self.assertEqual(ns['tags_option']('abc, xy , '),{'abc','xy'})
        self.assertEqual(ns['tags_option'](None),{'base'})
        self.assertTrue(ns['accepts']('xy',type('Options',(),{'tags':{'xy'}})))
        self.assertFalse(self.find(code.replace('Set[str]','str'),'tags accepts multiple values'))

    def test_peer_contract(self):
        peers=''.join(f'class {name}:\n    def eval(cls, x):\n        if x is S.Infinity:\n            return S.Infinity\n' for name in ['Alpha','Beta'])
        src='class Gamma:\n    def eval(cls, x, y=None):\n        if x.is_Integer:\n            return 1\n'
        issue='Gamma limit should be infinity'
        self.assertFalse(self.find(src,issue))
        self.assertFalse(self.find(peers+src,'Gamma limit is unclear'))
        hit,=self.find(peers+src,issue)
        self.assertIn('and y is None',hit[-1])

    def test_polynomial_domain(self):
        peers=''.join(f'class {name}:\n    def eval(cls, x):\n        if x is S.Infinity:\n            return S.Infinity\n        raise ValueError\n' for name in ['Alpha','Beta'])
        src='class Gamma:\n    def eval(cls, x, y=None):\n        if x.is_Integer and x.is_nonnegative:\n            return int(x)\n'
        hit,=self.find(peers+src,'Gamma limit should be infinity')
        self.assertIn('if x.is_Number and not (x.is_Integer and x.is_nonnegative):',hit[-1])

    def test_router_veto_and_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'calc.py'
            code='def total():\n    return 5\n'
            path.write_text(code)
            hits=[(path,k,'Count mismatch',code.replace('5',n)) for k,n in [('guard','6'),('callee','7')]]
            with patch('absence_repair.candidates',return_value=hits),patch('feedback_repair.classify') as choose:
                for label in ('abstain','siblings'):
                    choose.return_value=label
                    self.assertFalse(retry(path.parent,path,code,'wrong count','irrelevant',None)[0])
                choose.return_value='callee'
                diff,meta=retry(path.parent,path,code,'wrong count','irrelevant',None)
                self.assertIn('+    return 7',diff)
                self.assertNotIn('irrelevant',meta['context'])
