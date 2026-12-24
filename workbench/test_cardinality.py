import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import studio_agent as s

class SizeTest(unittest.TestCase):
    code='def verify(rows,width):\n    for row in rows:\n        if len(row) > width:\n            raise ValueError()\n        yield row\n'
    def test_candidates(self):
        for expr in ['len(row) > width','width < len(row)']:
            text=self.code.replace('len(row) > width',expr)
            self.assertEqual(s.cardinality_patch(text),text.replace(' > ',' != ').replace(' < ',' != '))
        for variant in ['len(other) > width','len(row) >= width','score(row) > width','len(row) > 3','0 < len(row) < width']:
            self.assertIsNone(s.cardinality_patch(self.code.replace('len(row) > width',variant)))
        self.assertIsNone(s.cardinality_patch(self.code.replace('raise ValueError()', 'continue')))
    def test_large_module(self):
        self.code="# metadata\n"*16000+self.code+"\n# end\n"
        self.test_isolation()
    def test_isolation(self):
        before={'module.py':self.code,'peer.py':'old=1'}
        files={'module.py':self.code.replace('yield row','yield tuple(row)'),'peer.py':'new=2'}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()/'project';root.mkdir()
            for n,v in before.items():(root/n).write_text(v)
            def trial(folder,row):
                self.assertEqual((folder/'peer.py').read_text(),'new=2')
                return (0,'') if '!=' in (folder/'module.py').read_text() else (1,'AssertionError')
            def run(goal='Repair verify to require exactly equal widths'):
                return s.smaller_verified_edit(root,root.parent,dict(goal=goal),before,files)
            with patch.object(s,'verify_candidate',side_effect=trial):
                self.assertEqual(run(),('module.py',self.code.replace(' > ',' != ')))
                self.assertIsNone(run('Repair verify to cap widths'))
            for result in [(0,''),(1,'timeout'),(1,'AssertionError')]:
                with patch.object(s,'verify_candidate',return_value=result):self.assertIsNone(run())
            for n,v in before.items():self.assertEqual((root/n).read_text(),v)
