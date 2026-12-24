import unittest
from swe_agent import Workspace
class Protocol(unittest.TestCase):
    def submit(self,text,enable=True):
        checked=[]
        env=Workspace("example.py",'def f(count):\n    return count-2\n',checked.append,lambda _:None)
        env.recover=enable
        env.read(1)
        env.execute({'text':text})
        return checked

    def test_explicit_range_variants(self):
        for header in ['EDIT 2 2:', 'edit 2-2:', 'EDIT 2:2', 'EDIT 2..2', 'EDIT   2   2', 'EDIT 2, 2']:
            with self.subTest(header=header):
                self.assertEqual(self.submit(header+'\nreturn count+1'),['def f(count):\n    return count+1\n'])
    def test_reject_ambiguous(self):
        for header in ['EDIT 2 : 3', 'EDIT -1','EDIT 2 2 3','EDIT 2 2: explanation','please EDIT 2 2:', 'EDIT 0 0:', 'EDIT 2..1']:
            self.assertFalse(self.submit(header+'\nreturn count+1'))
        self.assertFalse(self.submit('EDIT 2..2\nreturn count+1',False))
