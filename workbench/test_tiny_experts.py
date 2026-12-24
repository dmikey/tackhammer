import unittest
from unittest.mock import patch
import tiny_experts as e
import numpy as np

class Experts(unittest.TestCase):
    def test_no_authority(self):
        with patch.object(e,'load',side_effect=AssertionError):
            for row in [dict(pending_tool=True),dict(attachments=['x']),dict(outcome='needs-work'),dict(observation=True)]:
                self.assertFalse(e.decide('Explain that.',[row]))
            self.assertFalse(e.decide('/something',[{}]))
            self.assertFalse(e.decide('why?',[]))

    def test_risk_abstains(self):
        w,bank,labels,r=e.load()
        for score in [0,1]:
            with patch.object(e,'load',return_value=(w,bank,labels,r)),patch.object(e,'compete',return_value=(np.array([1]),np.array([[1,1,score,0,0,0,0]]))),patch.object(e,'inputs',return_value=None):
                with patch.object(e,'load',return_value=(w,bank,labels,np.array([10,0,0,0,0,0,0]))):
                    self.assertEqual(e.decide('Make this friendlier.',[dict(user='Write a note')]),'')

    def test_retrieval_is_bounded(self):
        w,b,y,r=e.load()
        self.assertLess(sum(v.nbytes for v in (w,b,y,r)),200000)
        self.assertEqual(len(y),len(b))
        self.assertTrue(np.allclose(y.sum(axis=1),1))
        self.assertTrue(np.isfinite(e.compete(b[:6],(w,b,y))[1]).all())
