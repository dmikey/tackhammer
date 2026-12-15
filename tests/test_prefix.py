"""CPU-only guards for the compressed prefix prototype."""
import unittest
from inference.metal_next_prefix import PrefixCache, reuse_boundary


class Layer:
    def __init__(self, offset, nbytes=10):
        self.offset, self.nbytes = offset, nbytes

    def trim(self, count):
        self.offset -= count


class CacheRulesTest(unittest.TestCase):
    def test_same_prompt_leaves_suffix_for_logits(self):
        self.assertEqual(reuse_boundary(range(256), range(256)), 128)
        self.assertEqual(reuse_boundary(range(257), range(257)), 256)

    def test_only_complete_matching_chunks_reused(self):
        changed = [*range(191), 999, *range(192, 399)]
        self.assertEqual(reuse_boundary(range(400), changed), 128)
        self.assertEqual(reuse_boundary(range(128), range(400)), 128)

    def test_precision_or_revision_mismatch_discards(self):
        state = PrefixCache()
        state.retain(("base", "adapter-a", 0), range(256), [Layer(280)])
        self.assertEqual(state.take(("base", "adapter-b", 0), range(300)), (None, 0))
        self.assertIsNone(state.cache)

    def test_take_rolls_back_then_releases_ownership(self):
        state = PrefixCache()
        layers = [Layer(290), Layer(290)]
        state.retain("base", range(286), layers)
        cache, reused = state.take("base", range(320))
        self.assertIs(cache, layers)
        self.assertEqual(reused, 256)
        self.assertTrue(all(layer.offset == 256 for layer in layers))
        self.assertEqual(state.take("base", range(320)), (None, 0))

    def test_memory_budget_and_short_context(self):
        state = PrefixCache(retain_bytes=15)
        state.retain("base", range(300), [Layer(300), Layer(300)])
        self.assertIsNone(state.cache)
        state.retain("base", range(128), [Layer(128)])
        self.assertIsNone(state.cache)
        state.retain("base", range(256), [Layer(256)])
        self.assertIsNotNone(state.cache)


if __name__ == "__main__":
    unittest.main()
