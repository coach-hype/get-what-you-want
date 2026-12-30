"""What the simulated ADHD dry run found, kept fixed."""
import json
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import meta_router  # noqa: E402
import micro_sequence  # noqa: E402
import unschedule  # noqa: E402
from ssot import loader  # noqa: E402
from tests import test_repair_amend, test_unschedule  # noqa: E402

DAY = "2026-12-27"


class RouterTests(unittest.TestCase):
    """Process talk is caught; real answers that share its words are not."""

    def test_process_talk(self):
        for text, route in {
            "Can we stop for a minute.": ("control", "pause"),
            "Too many prompts... stop asking me things.": ("control", "pause"),
            "skip that one": ("control", "skip"),
            "Uh... can you repeat that?": ("control", "repeat"),
            "Actually wait... Change that.": ("control", "change"),
            "Why do you need this?": ("meta", "explain"),
        }.items():
            with self.subTest(text):
                self.assertEqual(meta_router.classify(text)[:2], route)

    def test_real_answers_stay_answers(self):
        for text in (
            "I want to stop drinking every night",
            "I can't wait to see my sister",
            "I keep putting my life on pause",
            "I pass on every chance I get",
            "Stop asking my ex for money.",
            "I would change that whole year if I could",
        ):
            with self.subTest(text):
                self.assertEqual(meta_router.classify(text)[0], "answer")


class ShameTests(unittest.TestCase):
    """Shame leads to the playbook's own state, not to a task tip."""

    def test_shame_and_stuck(self):
        with tempfile.TemporaryDirectory() as tmp:
            shame = micro_sequence.evaluate(tmp, DAY, "pain_tolerate", text="I completely ruined this week")
            stuck = micro_sequence.evaluate(tmp, DAY, "pain_tolerate", text="I'm stuck")
        cue = loader.load_config().micro_sequence.playbook_cues[0]
        self.assertEqual(shame["state_id"], cue.state_id)
        self.assertNotIn("say", shame)
        self.assertEqual(stuck["trigger"], "verbal_cue")

    def test_every_cue_names_a_playbook_state(self):
        config = loader.load_config()
        states = {s.state_id for s in config.playbook.states}
        for cue in config.micro_sequence.playbook_cues:
            self.assertIn(cue.state_id, states)


class DayOffTests(test_unschedule.UnscheduleCase):
    """A day off speaks one line and asks nothing unless the person chooses."""

    def next(self, *extra):
        weekday = unschedule.WEEKDAY_NAMES.index(
            self.config["unschedule"]["example_season"]["day_off"])
        day = self.today + timedelta(days=(weekday - self.today.weekday()) % 7)
        proc = self.run_tool(
            "flow_runner.py", "--date", day.isoformat(), "--next", *extra)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_next_rests_then_yields_to_the_person(self):
        self.create_season()
        rest = self.next()
        self.assertEqual(rest["nudge"], "day_off")
        self.assertNotIn("next_question", rest)
        self.assertTrue(self.next("--choose-to-talk")["next_question"])


class ResetTests(test_unschedule.UnscheduleCase):
    """Only a finished season is called complete."""

    def reset_after(self, days):
        self.answer_questions()
        path = self.text_file(json.dumps(self.season_copy()))
        unschedule.save_season(self.answers, str(path), "yes", now=self.now)
        return unschedule.reset_season(
            self.answers, "yes", now=self.now + timedelta(days=days - 1))["say"]

    def test_early_and_full_length(self):
        window = self.config["onboarding"]["window_days"]
        self.assertIn(f"1 of {window} days", self.reset_after(1))
        self.assertNotIn("complete", self.reset_after(window - 1))
        self.assertIn("complete", self.reset_after(window))


class AmendTests(test_repair_amend.RepairTestBase):
    """A part of a finished answer is never reported changed when it is not."""

    def test_part_of_a_finished_answer_is_refused_unwritten(self):
        self.log("pain_tolerate", "made-up first answer")
        for slot, count in (("complaints", 3), ("unchanged", 1)):
            for number in range(count):
                self.partial("pain_complaints", slot, f"made-up {slot} {number}")
        self.runner("--log", "pain_complaints")
        before = self.answer_bytes()
        proc = self.cli(
            "amend", "--key", "pain_complaints", "--slot", "unchanged",
            "--answer-file", self.text("new.txt", "made-up new words"),
            "--said-file", self.text("said.txt", "made-up new words"),
            "--reason", "misheard", "--actor", "user", ok=False)
        self.assertIn("without --slot", proc.stderr)
        self.assertEqual(self.answer_bytes(), before)


class SpokenQuestionTests(unittest.TestCase):
    """Builder notes stay out of the words read aloud."""

    def test_night_questions_end_at_the_question(self):
        raw = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.REGISTRY_FILE)))
        blocks = json.dumps(raw)
        self.assertNotIn("confirms by voice", blocks)
        self.assertNotIn("(Fiore", blocks)


class OlderSettingsTests(unittest.TestCase):
    """A person's own settings file from before these fixes still loads."""

    def test_settings_without_the_new_fields_load(self):
        data = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
        for name, _ in meta_router.PATTERN_ROUTES:
            del data["router"][name]
        del data["unschedule"]["early_reset_line"]
        del data["micro_sequence"]["playbook_cues"]
        config = loader.parse_config(json.dumps(data))
        self.assertIsNone(config.router.pause_patterns)
        self.assertEqual(config.micro_sequence.playbook_cues, ())
