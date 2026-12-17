"""Run from policy_lab with the MLX environment. No model download needed."""
import unittest
from collections import Counter
import numpy as np
from compress_plan import factors
import plan_teacher
import plan_multistep
from train_plan import LABELS, question


class CompressionTests(unittest.TestCase):
    def test_rank_reduction(self):
        rng = np.random.default_rng(91)
        a, b = rng.normal(size=(43,8)), rng.normal(size=(8,27))
        for rank in (8,4,2):
            left, right, energy = factors(a,b,rank)
            self.assertEqual(left.shape,(43,rank))
            self.assertEqual(right.shape,(rank,27))
            optimal = np.linalg.svd(a@b,compute_uv=False)
            np.testing.assert_allclose(energy,optimal[:8]**2)
            self.assertAlmostEqual(np.linalg.norm(a@b-left@right)**2, sum(optimal[rank:]**2))

    def test_invalid_shapes(self):
        for size in (0,9):
            with self.assertRaises(ValueError):
                factors(np.zeros((32,8)),np.zeros((8,12)),size)
        with self.assertRaises(ValueError):
            factors(np.zeros((32,8)),np.zeros((7,12)),4)

    def test_separate_scenarios(self):
        seen=set()
        for generator in (plan_teacher.examples,plan_multistep.examples,
                          plan_teacher.validation,plan_multistep.validation,plan_teacher.test):
            samples=list(generator())
            counts=Counter(label for _,_,label in samples)
            self.assertEqual(set(counts),set(LABELS))
            self.assertEqual(len(set(counts.values())),1)
            for goal,proposal,_ in samples:
                key=question(goal,proposal)
                self.assertNotIn(key,seen)
                seen.add(key)


if __name__=='__main__':
    unittest.main()
