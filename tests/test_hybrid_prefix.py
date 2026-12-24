"""CPU regression checks for the MLX hybrid prompt checkpoint contract."""
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from weakref import ref

from inference.hybrid_prefix import HybridPrefill, prefill_step
from inference.metal_next_prefix import ReuseStream


class Model:
    pass


class HybridTests(unittest.TestCase):
    def setUp(self):
        self.model = Model()
        self.stream = ReuseStream(1024)
        self.slot = self.stream.prefix
        self.prefix = tuple(range(100))
        self.checkpoint = (ref(self.model), "chat", self.prefix, [])
        modules = {"mlx_lm.models.cache": SimpleNamespace(make_prompt_cache=lambda _: [])}
        self.mocks = patch.dict(sys.modules, modules)
        self.mocks.start()
        self.addCleanup(self.mocks.stop)

    def test_miss_invalidates_and_leaves_one_input_token(self):
        for model, revision, ids in (
            (Model(), "chat", range(120)), (self.model, "other", range(120)),
            (self.model, "chat", range(100)), (self.model, "chat", range(90)),
            (self.model, "chat", [*range(99), 400, 401]),
        ):
            self.slot.hybrid = self.checkpoint
            state = HybridPrefill(model, ids, self.stream, revision, True)
            self.assertEqual(state.reused, 0)
            self.assertIsNone(self.slot.hybrid)

    def test_repeated_hit_published_only_on_commit(self):
        def snapshot(state, end):
            state.pending = self.checkpoint
        self.slot.hybrid = self.checkpoint
        with patch.object(HybridPrefill, 'snapshot', snapshot):
            for _ in range(3):
                state = HybridPrefill(self.model, range(120), self.stream, "chat", True)
                self.assertEqual(state.reused, 100)
                self.assertIsNone(self.slot.hybrid)
                state.commit()
                self.assertTrue(self.slot.warm_for(self.model, "chat"))
                self.assertFalse(self.slot.warm_for(self.model, "other"))
                self.assertFalse(self.slot.warm_for(Model(), "chat"))
            self.slot.clear()
            self.assertFalse(self.slot.warm_for(self.model, "chat"))

    def test_prefill_bounds(self):
        for n in (1, 17, 64, 97, 128, 260, 1025, 3000):
            self.assertTrue(1 <= prefill_step(n, False, False) <= min(n, 128))
            self.assertTrue(1 <= prefill_step(n, False, True) <= min(n, 96))
            self.assertTrue(1 <= prefill_step(n, True, False) <= min(n, 96))
        self.assertLessEqual(prefill_step(3000, True, True), 64)

    def test_long_prompt_uses_earlier_checkpoint_within_budget(self):
        class KV:
            step = 256
            offset = 0
            nbytes = 512
            keys = SimpleNamespace(shape=(1, 2, 256, 64))

        state = HybridPrefill(self.model, range(900), self.stream, "chat", True)
        state.cache = [KV(), SimpleNamespace(nbytes=400)]
        with patch.dict(sys.modules, {"mlx_lm.models.cache": SimpleNamespace(KVCache=KV)}):
            with patch.object(state, 'snapshot') as save:
                for done in range(state.step, 900, state.step):
                    state.progress(done, 900)
                save.assert_called_once_with((256 // state.step) * state.step)
                self.assertIsNone(self.slot.hybrid)

    def test_automatic_residency_is_scoped_and_expires(self):
        from pathlib import Path
        # local_chat also imports routing modules lazily during each request.
        self.enterContext(patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "workbench"), *sys.path]))
        import engine
        import turn_policy
        self.slot.hybrid = (ref(self.model), (None, "first"), self.prefix, [])
        def route(chat):
            return engine.local_chat(dict(mode="Automatic", session_id=chat,
                instruction="What model is this?", _fixture_hits=[]))["answer"]
        # Model residency and pressure are independent inputs. Exercise both
        # deterministically even when native model tests run at the same time.
        with patch.object(turn_policy, 'budget', return_value=turn_policy.Budget(False,False,4,3)) as budget, patch.multiple(engine, active_checkpoint=False, active_runtime=(self.model, None),
                            prompt_prefix=self.stream, small_streak=0, coding_path=lambda _: True):
            self.assertIn("4B", route("first"))
            self.assertIn("4B", route("first"))
            self.assertIn("0.8B", route("first"))
            engine.small_streak = 0
            self.assertIn("0.8B", route("other"))
            self.assertIn("0.8B", route(None))
            engine.small_streak = 0
            budget.return_value=turn_policy.Budget(True,False,2,1)
            self.assertIn("0.8B", route("first"))
            engine.small_streak = 0
            budget.return_value=turn_policy.Budget(False,False,4,3)
            self.assertIn("4B", route("first"))
