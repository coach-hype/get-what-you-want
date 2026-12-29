"""What this is: proof that check-ins follow the clock and an unfinished morning never blocks the day."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import due  # noqa: E402
import registry as registry_mod  # noqa: E402
from ssot import loader  # noqa: E402

DAY = "2026-12-20"
REGISTRY = registry_mod.load_registry(ROOT)
SHIPPED = loader.ssot_paths()[loader.CONFIG_FILE]
SCHEDULE = registry_mod.schedule_config(
    registry_mod.load_config(ROOT, SHIPPED)[0], REGISTRY)
PHASES = registry_mod.phases_with_schedule(REGISTRY, SCHEDULE)
KEYS = {p["phase"]: [q["key"] for q in p["questions"]] for p in PHASES}
TIMES = SCHEDULE["daytime_by_key"]


class RuleTests(unittest.TestCase):
    def open(self, clock, done=(), **schedule):
        now = datetime.fromisoformat(f"{DAY}T{clock}")
        return due.open_keys(PHASES, {**SCHEDULE, **schedule}, done, now)

    def test_slots(self):
        morning, night, evening = (KEYS[p][0] for p in (due.MORNING, due.NIGHT, due.EVENING))
        for clock, expected in {
            "06:00": [morning], "10:59": [morning], "11:00": ["day_1100"], "13:29": ["day_1100"],
            "13:30": ["day_1330"], "20:44": ["day_1930"], "20:45": [night],
            "21:00": ["day_2100", night, evening], "23:59": ["day_2100", night, evening],
        }.items():
            with self.subTest(clock):
                self.assertEqual(self.open(clock), expected)

    def test_answered_slot_is_quiet(self):
        self.assertEqual(self.open("14:00", {"day_1330"}), [])

    def test_a_set_morning_time_waits_for_that_time(self):
        self.assertEqual(self.open("07:00", morning_excavation="07:30"), [])
        self.assertEqual(self.open("07:30", morning_excavation="07:30"), [KEYS[due.MORNING][0]])


class RunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.env = {**os.environ, "GET_WHAT_YOU_WANT_ANSWERS_DIR": tmp.name,
                    "GET_WHAT_YOU_WANT_CONFIG": str(SHIPPED)}

    def call(self, *args, code=0):
        run = subprocess.run([sys.executable, str(ROOT / "flow_runner.py"), *args],
                             capture_output=True, text=True, env=self.env, cwd=ROOT)
        self.assertEqual(run.returncode, code, run.stderr)
        return json.loads(run.stdout) if code == 0 else run.stderr

    def at(self, clock, *args, code=0):
        return self.call("--date", DAY, "--now", clock, *args, code=code)

    def log(self, clock, key):
        path = self.dir / "a.txt"
        path.write_text(f"made up {key}")
        out = self.at(clock, "--log", key, "--answer-file", str(path))
        return out["turn_envelope"]["next_action"]

    def test_a_day_with_no_morning_answers_still_gets_every_check_in_once(self):
        asked = []
        for clock in [*TIMES.values(), SCHEDULE["night_before"]]:
            first, again = self.at(clock, "--due"), self.at(clock, "--due")
            self.assertEqual((first["nudge"], again["nudge"]), ("sent", "already_sent"))
            asked.append(first["next_key"])
        self.assertEqual(sorted(asked), sorted([*TIMES, KEYS[due.NIGHT][0]]))

    def test_an_answer_is_taken_and_the_morning_is_not_brought_up(self):
        self.at("13:30", "--due")
        self.assertEqual(self.log("13:31", "day_1330")["type"], "phase_complete")
        quiet = self.at("13:40", "--due")
        self.assertIsNone(quiet["nudge"])
        self.assertEqual(self.at("13:40", "--next")["next_key"], KEYS[due.MORNING][0])

    def test_a_late_answer_to_an_asked_check_in_is_taken(self):
        self.at("13:30", "--due")
        self.assertEqual(self.log("15:20", "day_1330")["key"], "day_1515")

    def test_a_check_in_nobody_asked_is_still_refused(self):
        path = self.dir / "a.txt"
        path.write_text("made up")
        self.assertIn("out of order", self.at("11:05", "--log", "day_1700", "--answer-file", str(path), code=1))

    def test_a_due_check_in_can_be_skipped(self):
        self.at("17:00", "--due")
        self.assertEqual(self.at("17:01", "--skip", "day_1700")["turn_envelope"]["next_action"]["type"],
                         "phase_complete")

    def test_night_plan_goes_on_question_by_question(self):
        self.at("20:45", "--due")
        first, second = KEYS[due.NIGHT][:2]
        self.assertEqual(self.at("20:46", "--skip", first)["turn_envelope"]["next_action"]["key"], second)
        self.assertEqual(self.at("20:47", "--due")["nudge"], "already_sent")

    def test_repeat_says_the_question_that_was_asked(self):
        self.at("13:30", "--due")
        words = self.dir / "u.txt"
        words.write_text("repeat")
        run = subprocess.run([sys.executable, str(ROOT / "flow/meta_router.py"), "route", "--date", DAY,
                              "--utterance-file", str(words)], capture_output=True, text=True, env=self.env)
        self.assertEqual(json.loads(run.stdout)["next_action"]["key"], "day_1330")

    def test_say_is_short_and_enough_for_the_whole_turn(self):
        run = [sys.executable, str(ROOT / "flow_runner.py"), "--date", DAY, "--say", "--now"]
        out = subprocess.run([*run, "13:30", "--due"], capture_output=True, text=True, env=self.env).stdout
        turn = json.loads(out)
        self.assertLess(len(out), 600)
        self.assertEqual((turn["kind"], turn["key"]), ("ask", "day_1330"))
        self.assertEqual(turn["say"], next(q["question"] for p in PHASES for q in p["questions"]
                                           if q["key"] == "day_1330"))
        words = self.dir / "a.txt"
        words.write_text("made up")
        flags = turn["next"].replace("FILE", str(words)).split()
        done = json.loads(subprocess.run([*run, "13:31", *flags], capture_output=True, text=True,
                                         env=self.env).stdout)
        self.assertEqual((done["saved"], done["kind"]), ("D1330 day_1330", "phase_complete"))
        self.assertEqual(self.at("13:32", "--due", "--say"), {"kind": "quiet", "say": None})

    def test_say_walks_a_question_with_parts(self):
        self.at("08:00", "--skip", "pain_tolerate")
        words = self.dir / "a.txt"
        words.write_text("made up")
        turn, steps = self.at("08:00", "--due", "--say"), []
        while turn.get("key") == "pain_complaints":
            steps.append(turn["kind"])
            turn = self.at("08:01", "--say", *turn["next"].replace("FILE", str(words)).split())
        self.assertEqual(steps, ["ask"] * 4 + ["log"])
        self.assertEqual((turn["kind"], turn["key"]), ("ask", "pain_behavior"))

    def test_the_clock_speaks_only_for_today(self):
        self.assertIn("is not today", self.call("--date", DAY, "--due", code=1))
        self.assertIn("nudge", self.call("--due"))

    def test_every_cron_line_uses_due(self):
        run = subprocess.run([sys.executable, str(ROOT / "scripts/install_scheduler.py")],
                             capture_output=True, text=True, env=self.env)
        spec = json.loads(run.stdout)["spec"]
        lines = [line for line in spec["crontab_block"].splitlines() if line[0].isdigit()]
        self.assertEqual(len(lines), len(TIMES) + 1)
        for line in lines:
            self.assertIn("--due", line)
            self.assertNotIn("%", line)  # cron reads a bare % as a new line
        for entry in spec["entries"]:
            self.assertIn("--due", entry["prompt"])


if __name__ == "__main__":
    unittest.main()
