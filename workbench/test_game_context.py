import sys
import unittest
from unittest.mock import Mock, patch

import design_lora
import engine
import game_artifact
import game_lora


class Words:
    def encode(self, text, *, add_special_tokens):
        assert not add_special_tokens
        return text.split()


class GameContext(unittest.TestCase):
    def setUp(self):
        self.tok = Words()
        self.suffix = game_lora.SUFFIX.split()

    def test_short_inputs_are_unchanged(self):
        for text in ("", "   ", "play a game", "x " * 72):
            expected = text.split() + (self.suffix if text.strip() else [])
            self.assertEqual(game_lora.inputs(self.tok, text), expected)
            self.assertEqual(game_lora.inputs(self.tok, text, ""), text.split())

    def test_long_brief_retains_middle_objective_and_late_action(self):
        text = ("Build an arcade game. " + "soft light. " * 60
                + "The player steers a kite. " + "lots of clouds. " * 40
                + "Goal: touch the flags. " + "gentle music. " * 70)
        ids = game_lora.inputs(self.tok, text)
        self.assertIn("arcade", ids)
        self.assertIn("kite.", ids)
        self.assertIn("flags.", ids)
        self.assertLessEqual(len(ids), 72 + len(self.suffix))
        self.assertEqual(ids[-len(self.suffix):], self.suffix)

    def test_long_single_sentence(self):
        text = "blue " * 90 + "where you guide a balloon " + "smooth " * 90 + "until sunrise"
        ids = game_lora.inputs(self.tok, text)
        self.assertIn("balloon", ids)
        self.assertIn("sunrise", ids)
        self.assertLessEqual(len(ids), 72 + len(self.suffix))

    def test_unstructured_prose_covers_start_middle_end(self):
        words = [str(i) for i in range(200)]
        ids = game_lora.inputs(self.tok, " ".join(words))
        self.assertEqual(ids, words[:24] + words[88:112] + words[-24:] + self.suffix)

    def test_edit_preserves_script_or_settings_and_reuses_plan(self):
        for prior in (None, {"genre": "runner", "speed": 8}):
            request = dict(_game_script="three", mode="Automatic", _brief="Make it brighter",
                           _new_game=False, _action_spec=prior, instruction="current script and edit")
            with patch.dict(sys.modules, run=Mock()), patch.object(engine, "resident", return_value=(
                    Mock(model_type="qwen3_5"), self.tok)), patch.object(game_lora, "select") as route, \
                    patch.object(design_lora, "select") as design, patch.object(engine, "activity"), \
                    patch.object(game_artifact, "generate", side_effect=lambda req, *args: req):
                edit = engine.local_chat(request)
                retry = engine.local_chat(dict(request, _retry=1))
                route.assert_not_called()
                design.assert_not_called()
                self.assertIs(edit["_action_spec"], prior)
                self.assertEqual(edit["instruction"], request["instruction"])
                self.assertIn("Preserve", edit["_guidance"])
                self.assertEqual(edit["_guidance"], retry["_guidance"])
