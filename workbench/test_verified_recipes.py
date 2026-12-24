import unittest
from unittest.mock import Mock
from phase_router import Router
import numpy as np


class VerifiedRecipes(unittest.TestCase):
    def router(self, rows):
        encoder=Mock()
        encoder.encode.return_value=np.array([[1.,0.]])
        catalog={('edit','a'):[('a',1)],('edit','b'):[('b',1)],('edit','both'):[('a',.5),('b',.5)]}
        r=Router(encoder,'checkpoint',catalog)
        for i,row in enumerate(rows):
            for recipe,ok in zip(['base','a','b','both'],row):
                r.record('edit','brief',str(i),recipe,ok=="1",10)
        return r

    def test_stack_must_beat_both(self):
        router=self.router(['0101','0011','0001'])
        self.assertEqual(router.choose_verified('edit','test')[0],'both')
        self.assertEqual(router.choose_verified('edit','test',['both'])[0],'a')
        self.assertEqual(router.choose_verified('other','test')[0],'base')
        self.assertEqual(self.router(['0101']*3).choose_verified('edit','test')[0],'a')

    def test_incomplete_or_failed(self):
        for rows in (['0001']*2,['000']*3,['0000']*4):
            self.assertEqual(self.router(rows).choose_verified('edit','test')[0],'base')
