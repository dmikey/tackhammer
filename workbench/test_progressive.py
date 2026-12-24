from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import studio_agent as agent

class LocalRepair(TestCase):
    verifier="""Read-only check file specs/run.mjs:
import alpha from './a.js';
import beta from './b.js';
assert.equal(alpha(5), 3);
assert.equal(beta(7), 7);"""
    files={'specs/a.js':'function alpha(x) {\n return x + 2;\n}\n',
           'specs/b.js':'function beta(x) {\n return x + 1;\n}\n'}
    def failure(self,line):
        return 'AssertionError at /repo/specs/run.mjs:'+str(line)+':8'
    def test_unresolved(self):
        for line in (0,1,9):
            self.assertIsNone(agent.assertion_site(self.failure(line),self.verifier,self.files))
        self.assertIsNone(agent.assertion_site('SyntaxError /repo/specs/run.mjs:3:7',self.verifier,self.files))
        self.assertIsNone(agent.assertion_site(self.failure(3),self.verifier,{}))
    def test_comments(self):
        for text in ['// return v + 1;', '/*\n return a + b;\n*/', "return 'x + 1';", 'return '+chr(96)+'v + 1'+chr(96)+';']:
            self.assertEqual(list(agent.arithmetic_candidates(text)),[])
    def test_isolation(self):
        with TemporaryDirectory() as home:
            root=Path(home).resolve()/'src'
            (root/'specs').mkdir(parents=True)
            for name,text in self.files.items():(root/name).write_text(text)
            for green in (False,True):
                def check(trial,row):
                    self.assertNotEqual(trial,root)
                    if 'x - 2' not in (trial/'specs/a.js').read_text():return 1,self.failure(3)
                    if green and 'return x;' in (trial/'specs/b.js').read_text():return 0,''
                    return 1,self.failure(4)
                with patch.object(agent,'verify_candidate',side_effect=check) as verify:
                    edits=agent.progressive_edits(self.files,self.failure(3),self.verifier,root.parent,root,{})
                    self.assertEqual(set(edits),set(self.files) if green else set())
                    self.assertLessEqual(verify.call_count,6)
                for name,text in self.files.items():self.assertEqual((root/name).read_text(),text)
