import unittest
from repair_selector import margin_threshold


class Calibration(unittest.TestCase):
    def test_threshold_counts_all_tied_errors(self):
        top=[(.9,True)]*100
        self.assertEqual(margin_threshold(top+[(.5,True)]+[(.5,False)]*2),.9)
        self.assertIsNone(margin_threshold([(.6,True)]*99+[(.6,False)]*3))
        self.assertIsNone(margin_threshold([]))
