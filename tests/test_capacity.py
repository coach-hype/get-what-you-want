"""Tests for capacity mode and the longer voice wait (COA-1424)."""
import json
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import capacity  # noqa: E402
import playback_confirmation as pc  # noqa: E402
import reply_obligations as ro  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402
from tests.test_store import StoreCase  # noqa: E402


class CapacityCase(StoreCase):
    def setUp(self):
        super().setUp()
        self.tz = ZoneInfo(self.config["timezone"])
        self.now = datetime.now(self.tz).replace(
            hour=12, minute=0, second=0, microsecond=0)
        self.today = self.now.date().isoformat()

    def mode_cfg(self):
        return self.config["capacity"]


class OfferTests(CapacityCase):
    def test_each_allowed_step_gives_the_ssot_offer(self):
        cfg = self.mode_cfg()
        cutoff = cfg["confidence_cutoff"]
        for step in cfg["step_down"]:
            capacity.set_mode(
                self.answers, step["from_mode"], "yes", "test", now=self.now)
            self.assertEqual(
                capacity.current(self.answers, now=self.now),
                step["from_mode"])
            result = capacity.offer(
                self.answers, step["state"], cutoff, now=self.now)
            self.assertIsNotNone(result, step)
            self.assertEqual(result["mode"], step["to_mode"])
            expected = cfg["offers"][f"{step['state']}.{step['to_mode']}"]
            self.assertEqual(result["offer"], expected)

    def test_no_offer_below_cutoff_for_other_states_or_low_modes(self):
        cfg = self.mode_cfg()
        cutoff = cfg["confidence_cutoff"]
        high = min(1.0, cutoff + 0.1)
        step_states = [step["state"] for step in cfg["step_down"]]
        self.assertIsNone(capacity.offer(
            self.answers, step_states[0], cutoff - 0.01, now=self.now))
        other = next(
            state["state_id"]
            for state in self.config["playbook"]["states"]
            if state["state_id"] not in step_states)
        self.assertIsNone(capacity.offer(
            self.answers, other, high, now=self.now))
        capacity.set_mode(
            self.answers, "MINIMUM", "yes", capacity.DEFAULT_REASON,
            now=self.now)
        for state in step_states:
            self.assertIsNone(capacity.offer(
                self.answers, state, high, now=self.now))
        capacity.set_mode(
            self.answers, cfg["owner_only_mode"], "yes", cfg["owner_reason"],
            now=self.now)
        for state in step_states:
            self.assertIsNone(capacity.offer(
                self.answers, state, high, now=self.now))

    def test_unknown_state_is_refused_with_valid_ids(self):
        ids = [state["state_id"] for state in self.config["playbook"]["states"]]
        with self.assertRaises(capacity.CapacityError) as caught:
            capacity.offer(self.answers, "not_a_state_xyz", 1.0, now=self.now)
        text = str(caught.exception)
        self.assertIn("Fix:", text)
        for state_id in ids:
            self.assertIn(state_id, text)


class ModeTests(CapacityCase):
    def test_set_refuses_without_yes_and_rest_needs_the_owner_reason(self):
        cfg = self.mode_cfg()
        with self.assertRaises(capacity.CapacityError) as caught:
            capacity.set_mode(
                self.answers, "LIGHT", "no", capacity.DEFAULT_REASON,
                now=self.now)
        self.assertIn("Fix:", str(caught.exception))
        with self.assertRaises(capacity.CapacityError) as caught:
            capacity.set_mode(
                self.answers, cfg["owner_only_mode"], "yes",
                capacity.DEFAULT_REASON, now=self.now)
        self.assertIn("Fix:", str(caught.exception))
        capacity.set_mode(
            self.answers, cfg["owner_only_mode"], "yes", cfg["owner_reason"],
            now=self.now)
        self.assertEqual(
            capacity.current(self.answers, now=self.now),
            cfg["owner_only_mode"])

    def test_next_day_is_default_and_start_of_day_writes_it(self):
        cfg = self.mode_cfg()
        day2 = self.now + timedelta(days=1)
        capacity.set_mode(
            self.answers, "LIGHT", "yes", capacity.DEFAULT_REASON, now=self.now)
        self.assertEqual(capacity.current(self.answers, now=self.now), "LIGHT")
        self.assertEqual(
            capacity.current(self.answers, now=day2), cfg["default_mode"])
        self.assertTrue(capacity.start_of_day(self.answers, now=day2))
        self.assertEqual(
            capacity.current(self.answers, now=day2), cfg["default_mode"])
        with store.connect(self.answers) as conn:
            row = conn.execute(
                "SELECT mode, trigger_reason FROM capacity_state WHERE id = 1"
            ).fetchone()
        self.assertEqual(row["mode"], cfg["default_mode"])
        self.assertEqual(row["trigger_reason"], capacity.NEW_DAY_REASON)
        self.assertFalse(capacity.start_of_day(self.answers, now=day2))

    def test_current_on_a_fresh_folder_creates_no_file(self):
        path = store.database_path(self.answers)
        self.assertFalse(path.exists())
        self.assertEqual(
            capacity.current(self.answers, now=self.now),
            self.mode_cfg()["default_mode"])
        self.assertFalse(path.exists())
        self.assertFalse(capacity.start_of_day(self.answers, now=self.now))
        self.assertFalse(path.exists())

    def test_changed_cutoff_and_offer_text_change_the_result(self):
        cfg = self.mode_cfg()
        step = cfg["step_down"][0]
        key = f"{step['state']}.{step['to_mode']}"
        old_cutoff = cfg["confidence_cutoff"]
        new_cutoff = min(0.99, old_cutoff + 0.1)
        cfg["confidence_cutoff"] = new_cutoff
        cfg["offers"][key] = "A shorter test offer for today."
        self.save_config()
        loader.clear_cache()
        self.assertIsNone(capacity.offer(
            self.answers, step["state"], old_cutoff, now=self.now))
        result = capacity.offer(
            self.answers, step["state"], new_cutoff, now=self.now)
        self.assertEqual(result["offer"], "A shorter test offer for today.")
        self.assertEqual(result["mode"], step["to_mode"])


class DownstreamTests(CapacityCase):
    def test_voice_turn_end_does_not_depend_on_capacity_mode(self):
        proc = self.run_tool(
            "flow_runner.py", "--date", self.today, "--next", "--phase",
            "daytime")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        obligation_store = ro.ObligationStore(self.answers)
        full = pc.TurnDelivery(obligation_store, date=self.today)
        full.present()
        capacity.set_mode(
            self.answers, "LIGHT", "yes", capacity.DEFAULT_REASON, now=self.now)
        light = pc.TurnDelivery(obligation_store, date=self.today)
        light.present()
        self.assertFalse(hasattr(full.adapter, "endpoint_silence_ms"))
        self.assertFalse(hasattr(light.adapter, "endpoint_silence_ms"))
        self.assertEqual(full.adapter.min_speech_ms, light.adapter.min_speech_ms)

    def test_six_daytime_questions_are_same_in_every_mode(self):
        cfg = self.mode_cfg()
        registry = loader.load_registry()
        daytime = next(
            phase.questions for phase in registry.phases
            if phase.phase == "daytime")
        expected = [question.question for question in daytime]
        modes = ["FULL", "LIGHT", "MINIMUM", cfg["owner_only_mode"]]
        answers_path = self.answers / f"answers-{self.today}.md"
        for mode in modes:
            reason = (cfg["owner_reason"] if mode == cfg["owner_only_mode"]
                      else capacity.DEFAULT_REASON)
            capacity.set_mode(
                self.answers, mode, "yes", reason, now=self.now)
            seen = []
            for index, question in enumerate(daytime):
                lines = [f"# Answers {self.today}\n"]
                for previous in daytime[:index]:
                    lines.append(
                        f"\n### {previous.id} {previous.key} — skipped "
                        "(no answer)\n")
                answers_path.write_text("".join(lines), encoding="utf-8")
                proc = self.run_tool(
                    "flow_runner.py", "--date", self.today, "--next",
                    "--phase", "daytime")
                self.assertEqual(proc.returncode, 0, proc.stderr)
                payload = json.loads(proc.stdout)
                seen.append(payload["next_question"])
                self.assertEqual(
                    payload["turn_envelope"]["next_action"]["question"],
                    expected[index])
            self.assertEqual(seen, expected, mode)
        self.assertEqual(
            capacity.current(self.answers, now=self.now),
            cfg["owner_only_mode"])


if __name__ == "__main__":
    unittest.main()
