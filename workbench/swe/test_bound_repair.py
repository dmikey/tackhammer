import unittest
from unittest.mock import Mock
from contrast_retry import revise

class BoundRepair(unittest.TestCase):
    def repair(self,source,proposal):
        ask=Mock(side_effect=['Fault on line 2', 'EDIT 2 2\n'+source.splitlines()[1], proposal])
        return revise(source,'repair this','mod.py',1,2,str,ask)

    def test_preserve_binding_and_comment(self):
        src='def trim(tokens):\r\n    return tokens[:-1]  # keep this\r\n'
        self.assertEqual(self.repair(src,'ARG[1:]'),src.replace('[:-1]','[1:]'))
    def test_preserve_assignment(self):
        src='def f(x):\n    weight = len(x)\n    return weight\n'
        self.assertEqual(self.repair(src,'sum(ARG)'),src.replace('len','sum'))
    def test_reject_foreign_reference(self):
        self.assertIsNone(self.repair('def f(x):\n    return x\n','records[::-1]'))
    def test_reject_constant_or_injection(self):
        for p in ['1','ARG; print(ARG)','ARG # changed','ARG','ARG + missing','ARG := 1']:
            self.assertIsNone(self.repair('def f(x):\n    return x\n',p))
    def test_two_names_do_not_guess(self):
        self.assertIsNone(self.repair('def f(x,y):\n    return x+y\n','ARG[1:]'))
