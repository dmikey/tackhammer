import ast
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import diagnosis_flow as d

class InputChoice(unittest.TestCase):
    def test_read_flags(self):
        source="""def ingest(
    resource,
    strict=False,
):
    with open(resource) as handle:
        return handle
"""
        original=ast.parse(source).body[0]
        req=SimpleNamespace(target=original)
        issue='Select text or binary mode, e.g. mode="b"'
        updated=d.reader_edit(source,issue,req)
        scope={}
        exec(updated,scope)
        with patch('builtins.open') as fn:
            for args,expected in [({},'r'),({'mode':'b'},'rb'),({'mode':'rt'},'r'),({'text':False},'rb')]:
                scope['ingest']('archive',True,**args)
                fn.assert_called_with('archive',expected)
            with self.assertRaises(ValueError):
                scope['ingest']('archive',mode='w')
            self.assertEqual(fn.call_count,4)
        self.assertIsNone(d.reader_edit(source,'set display mode',req))
        self.assertIsNone(d.reader_edit(source,issue,None))

    def test_zero_arguments(self):
        source="def fetch():\n    with open(resource) as f:return f.read()"
        self.assertIsNone(d.reader_edit(source,'binary and text mode',SimpleNamespace(target=ast.parse(source).body[0])))

    def test_ambiguous_reader(self):
        source="def x(\n    file,\n):\n    with open(file) as a, open(file) as b: pass\n"
        self.assertIsNone(d.reader_edit(source,'binary and text mode',SimpleNamespace(target=ast.parse(source).body[0])))

class Options(unittest.TestCase):
    def test_discovery_and_use(self):
        issue='blocked-users should accept a list'
        source="""from typing import Set
def parser(v):
    return {a.strip() for a in v.split(';') if a.strip()}

def blocked(v) -> Set[str]:
    if v is None:
        return 'guest'
    return v

fields = {'blocked-users': blocked}

def deny(settings,user):
    return user == settings.blocked_users
"""
        with TemporaryDirectory() as td:
            root=Path(td)
            (root/'settings.py').write_text(source)
            site=d.option_site(root,issue)
            self.assertEqual(site[0],'settings.py')
            updated=d.collection_edit(source,site[1],issue)
            scope={}
            exec(updated,scope)
            opts=SimpleNamespace(blocked_users=scope['blocked']('al;alex; ;bob'))
            self.assertTrue(scope['deny'](opts,'bob'))
            self.assertFalse(scope['deny'](opts,'bo'))
            self.assertEqual(scope['blocked'](None),{'guest'})
            self.assertFalse(scope['deny'](SimpleNamespace(blocked_users=None),'alice'))
            (root/'copy.py').write_text(source)
            self.assertIsNone(d.option_site(root,issue))
            self.assertIsNone(d.option_site(root,'change colors'))
