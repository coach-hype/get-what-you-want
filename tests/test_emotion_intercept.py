"""Tests for the deterministic emotion interceptor (COA-1451)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import micro_sequence  # noqa: E402
from ssot import loader  # noqa: E402

DAY = "2026-12-27"
KEY = "pain_tolerate"

# State order in ssot/config.example.json is highest precedence first.
DORSAL = 0
SHAME = 1
BRAIN_FOG = 2
OVERWHELM = 3


class InterceptCase(unittest.TestCase):
    """Shared helpers for the emotion interceptor tests."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = temp.name
        loader.clear_cache()
        self.config = loader.load_config()
        self.states = self.config.emotion_intercept.states

    def evaluate(self, text):
        return micro_sequence.evaluate(self.tmp, DAY, KEY, text=text)


class ConfigShapeTests(InterceptCase):
    def test_four_states_are_declared_in_precedence_order(self):
        self.assertEqual(len(self.states), 4)
        self.assertEqual([state.state_id for state in self.states], [
            "dorsal_shutdown",  # ssot-ok: expected state order
            "ashamed_after_lapse",  # ssot-ok: expected state order
            "brain_fog",  # ssot-ok: expected state order
            "overwhelm_paralysis",  # ssot-ok: expected state order
        ])

    def test_every_state_references_a_playbook_state(self):
        playbook_ids = {state.state_id for state in self.config.playbook.states}
        for state in self.states:
            with self.subTest(state=state.state_id):
                self.assertIn(state.playbook_state_id, playbook_ids)
                self.assertTrue(state.patterns)

    def test_older_own_config_gets_the_shipped_intercept(self):
        data = loader.spoken_view(json.loads(
            loader.read_ssot_bytes(loader.CONFIG_FILE)))
        del data["emotion_intercept"]
        own = Path(self.tmp) / "mine.json"
        own.write_text(json.dumps(data), encoding="utf-8")
        loaded = loader.load_config(own)
        self.assertEqual(loaded.emotion_intercept, self.config.emotion_intercept)


class CueTests(InterceptCase):
    """Every listed cue phrase resolves to its own intercepted state."""

    def assert_phrases(self, index, phrases):
        state = self.states[index]
        for text in phrases:
            with self.subTest(text=text):
                out = self.evaluate(text)
                self.assertEqual(out["state_id"], state.state_id)
                self.assertIn(out["trigger"], ("playbook_state", "verbal_cue"))

    def test_dorsal_shutdown_cues(self):
        self.assert_phrases(DORSAL, [
            "this is too much",
            "please stop asking",
            "I feel numb",
            "I am shutting down",
            "I am shut down",
        ])

    def test_acute_rsd_shame_cues(self):
        self.assert_phrases(SHAME, [
            "I blew it",
            "ruined everything",
            "I am a fraud",
            "fraud",
            "I completely ruined this week",
            "I failed again",
            "I'm a failure",
        ])

    def test_brain_fog_cues(self):
        self.assert_phrases(BRAIN_FOG, [
            "my brain won't move",
            "my brain just won't move",
            "my brain can't start",
            "I feel blank",
            "my head is cotton wool",
            "I'm running on empty",
            "I’m running on empty",
        ])

    def test_overwhelm_paralysis_cues(self):
        self.assert_phrases(OVERWHELM, [
            "I'm stuck",
            "I can't start",
            "I’m overwhelmed",
        ])

    def test_quiet_text_does_not_intercept(self):
        out = self.evaluate("All good here")
        self.assertIsNone(out["trigger"])
        self.assertNotIn("state_id", out)


class EverydayWordsTests(InterceptCase):
    """An ordinary sentence is an answer, never a feeling."""

    def test_everyday_sentences_do_not_intercept(self):
        for text in (
            "I ate too much at lunch", "I spent too much money", "it's too much salt",
            "I need to stop asking for permission", "my foot went numb",
            "we are shutting down the project", "I'm shutting down my laptop",
            "a fraud alert from the bank", "the band blew it", "the rain ruined everything",
            "I blew it up like a balloon", "I left the form blank", "a blank page",
            "the car is running on empty", "I bought cotton wool", "I'm not overwhelmed",
            "I was stuck in traffic", "I'm stuck in traffic", "the printer is stuck",
            "I can't start the car",
        ):
            with self.subTest(text=text):
                out = self.evaluate(text)
                self.assertNotIn("state_id", out)
                self.assertIsNone(out["trigger"])

    def test_shutdown_never_promises_silence(self):
        step = self.evaluate("please stop asking me")["next_step"]
        self.assertIn("Ask nothing else", step)
        self.assertIn("still comes", step)


class PolicyTests(InterceptCase):
    """Each state returns its configured capacity and response policy."""

    def test_dorsal_shutdown_is_rest_zero_demand_for_24h(self):
        state = self.states[DORSAL]
        out = self.evaluate("shutting down")
        self.assertEqual(out["state_id"], state.state_id)
        self.assertEqual(out["capacity_modes"], ["REST"])
        self.assertEqual(out["prompt_style"], "suppressed")
        self.assertEqual(out["suppress_prompts_hours"], 24)
        self.assertTrue(out["zero_debt"])
        self.assertTrue(out["optional_cyclic_sigh"])
        self.assertFalse(out["productivity_coaching"])
        self.assertEqual(out["trigger"], "playbook_state")
        self.assertNotIn("say", out)

    def test_brain_fog_is_light_or_minimum_single_sentence_prompts(self):
        state = self.states[BRAIN_FOG]
        out = self.evaluate("cotton wool")
        self.assertEqual(out["state_id"], state.state_id)
        self.assertEqual(out["capacity_modes"], ["LIGHT", "MINIMUM"])
        self.assertEqual(out["prompt_style"], "single_sentence")  # ssot-ok: expected policy
        self.assertEqual(out["suppress_prompts_hours"], 0)
        self.assertFalse(out["productivity_coaching"])
        self.assertEqual(out["trigger"], "playbook_state")
        self.assertNotIn("say", out)

    def test_acute_rsd_uses_vent_vault_and_clean_slate_without_coaching(self):
        state = self.states[SHAME]
        out = self.evaluate("I blew it")
        self.assertEqual(out["state_id"], state.state_id)
        self.assertTrue(out["vent_vault"])
        self.assertEqual(out["clean_slate_hours"], 24)
        self.assertFalse(out["productivity_coaching"])
        self.assertEqual(out["capacity_modes"], [])
        self.assertEqual(out["intervention_id"], state.intervention_id)
        self.assertEqual(out["trigger"], "playbook_state")
        self.assertNotIn("say", out)

    def test_overwhelm_is_micro_sequencing_with_2_minute_first_move(self):
        state = self.states[OVERWHELM]
        micro = self.config.micro_sequence
        out = self.evaluate("I'm stuck")
        self.assertEqual(out["state_id"], state.state_id)
        self.assertEqual(out["trigger"], "verbal_cue")
        self.assertEqual(out["first_move_minutes"], 2)
        self.assertEqual(out["intervention_id"], micro.intervention_id)
        self.assertEqual(out["prompt_style"], "micro_step")
        self.assertIn(micro.phase_lines.intercept, out["say"])
        self.assertIn(micro.phase_lines.shrink, out["say"])
        self.assertIn("2-minute", out["next_step"])


class PrecedenceTests(InterceptCase):
    """When cues collide, the earlier state in the SSOT wins."""

    def test_shutdown_beats_shame_brain_fog_and_overwhelm(self):
        out = self.evaluate(
            "I ruined everything, this is too much, my brain is cotton wool, "
            "and I'm stuck")
        self.assertEqual(out["state_id"], self.states[DORSAL].state_id)
        self.assertEqual(out["capacity_modes"], ["REST"])
        self.assertEqual(out["suppress_prompts_hours"], 24)

    def test_shame_beats_brain_fog_and_overwhelm(self):
        out = self.evaluate(
            "I blew it, I'm stuck, and my brain won't move")
        self.assertEqual(out["state_id"], self.states[SHAME].state_id)
        self.assertTrue(out["vent_vault"])
        self.assertFalse(out["productivity_coaching"])

    def test_brain_fog_beats_overwhelm(self):
        out = self.evaluate("I'm stuck and my brain just won't move")
        self.assertEqual(out["state_id"], self.states[BRAIN_FOG].state_id)
        self.assertEqual(out["capacity_modes"], ["LIGHT", "MINIMUM"])

    def test_shutdown_beats_the_legacy_verbal_cue_trigger(self):
        out = self.evaluate("too much and I'm stuck")
        self.assertEqual(out["state_id"], self.states[DORSAL].state_id)
        self.assertEqual(out["trigger"], "playbook_state")

    def test_crisis_phrase_still_wins_over_every_intercept(self):
        phrase = self.config.playbook.crisis_phrases[0]
        out = self.evaluate(f"I'm shutting down and {phrase}")
        self.assertEqual(out["kind"], "crisis")
        self.assertEqual(out["say"], self.config.playbook.crisis_protocol)
        self.assertNotIn("state_id", out)


class ShameNoRegressionTests(InterceptCase):
    """The existing shame cue keeps its state id, trigger, and silent shape."""

    def test_legacy_shame_phrase_keeps_its_playbook_result(self):
        cue = self.config.micro_sequence.playbook_cues[0]
        out = self.evaluate("I completely ruined this week")
        self.assertEqual(out["state_id"], cue.state_id)
        self.assertEqual(out["trigger"], "playbook_state")
        self.assertNotIn("say", out)
        self.assertIn(f"--state {cue.state_id}", out["next_step"])
        self.assertTrue(out["vent_vault"])
        self.assertEqual(out["clean_slate_hours"], 24)
        self.assertFalse(out["productivity_coaching"])

    def test_legacy_playbook_cues_still_validate(self):
        playbook_ids = {
            state.state_id for state in self.config.playbook.states}
        for cue in self.config.micro_sequence.playbook_cues:
            self.assertIn(cue.state_id, playbook_ids)


if __name__ == "__main__":
    unittest.main()