import unittest
from unittest.mock import patch
from studio_agent import local_contradictions, local_repair

class LocalEdits(unittest.TestCase):
    def test_flow(self):
        for code,old,new in [
            ("def take(line):\n if line[2:3]=='x':return line[:2],line[3:]",'[:2]','[:3]'),
            ("def clean(k):\n k=k.lower()\n return k in {'B','C'}",'lower','upper'),
            ("def chain(seed, stages):\n result=seed\n for transform in stages:result=transform(seed)\n return result",'transform(seed)','transform(result)'),
            ("def ok(row):\n ids,colors=sets()\n return row.id in ids or row.color in ids",'color in ids','color in colors')]:
            with self.subTest(code=code):
                fixed=code.replace(old,new)
                self.assertEqual(list(local_contradictions(code)),[fixed])
                self.assertFalse(list(local_contradictions(fixed)))
    def test_no_evidence(self):
        for code in ["def cut(s):return s[:1],s[4:]", "def valid(x):\n x=x.lower()\n return x in ['A','b']"]:
            self.assertFalse(list(local_contradictions(code)))
    def test_scope(self):
        files={'m.py':"def good(x):\n x=x.upper()\n return x in ['a','b']"}
        log=' assert good("A")\nAssertionError'
        self.assertIsNotNone(local_repair(files,files,log,'repair good'))
        self.assertIsNone(local_repair(files,files,log,'explain good'))
        self.assertIsNone(local_repair(files,files,log,'repair other'))
        self.assertIsNone(local_repair(files,files,'','repair good'))
    def test_large_file(self):
        from studio_agent import checked_chain
        from pathlib import Path
        import tempfile
        pad='# comment\n'*2000
        code=pad+"def valid(text):\n text=text.lower()\n return text in ['US','UK']\n"+pad
        files={'lang.py':code}
        with tempfile.TemporaryDirectory() as home, patch('studio_agent.verify_candidate',return_value=(0,'')) as check:
            home=Path(home).resolve();root=home/'src'
            root.mkdir()
            (root/'lang.py').write_text(code)
            out=checked_chain(files,files,' assert valid("uk")\nAssertionError','',home,root,{'goal':'fix valid'})
            self.assertEqual(out,{'lang.py':code.replace('lower','upper')})
            self.assertEqual((root/'lang.py').read_text(),code)
            check.return_value=(1,'still failing')
            self.assertEqual(checked_chain(files,files,' assert valid("uk")\nAssertionError','',home,root,{'goal':'fix valid'}),{})
