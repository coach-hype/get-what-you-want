"""Acceptance tests for COA-1405 baseline fixtures and metrics.

All fixtures and temporary answers are synthetic. These tests never read the
live answers directory; the isolation test points both HOME and the runner's
override env var at fake live directories containing a sentinel and proves
the baseline code never opens them.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

from baseline import measure  # noqa: E402

FIXTURES_DIR = ROOT / "baseline" / "fixtures"
EXPECTED_PATH = ROOT / "baseline" / "expected" / "baseline-metrics.json"


class BaselineMetricsTests(unittest.TestCase):
    def test_baseline_report_matches_committed_snapshot(self):
        paths = measure.resolve_fixtures([str(FIXTURES_DIR)])
        report = measure.build_report(paths)
        actual = measure.canonical_json(report)
        expected = EXPECTED_PATH.read_text(encoding="utf-8")
        self.assertEqual(actual, expected)
        self.assertEqual(report["aggregate"]["fixture_count"], 2)

    def test_baseline_metrics_reproducible_across_runs(self):
        paths = measure.resolve_fixtures([str(FIXTURES_DIR)])
        first = measure.canonical_json(measure.build_report(paths))
        second = measure.canonical_json(measure.build_report(paths))
        self.assertEqual(first, second)

    def test_metric_formulas_from_synthetic_fixture(self):
        fixture_text = """# Answers 2000-01-03

### M01 pain_tolerate — scheduled first thing ET, actual 07:45 ET
synthetic pain tolerate answer

#### partial M02 pain_complaints slot=complaints — actual 08:00 ET
synthetic complaint alpha

#### partial M02 pain_complaints slot=unchanged — actual 08:05 ET
synthetic unchanged detail

### M02 pain_complaints — scheduled first thing ET, actual 08:06 ET
synthetic assembled complaints answer

### D1100 day_1100 — scheduled 11:00 ET, actual 11:20 ET
synthetic late avoiding answer

#### nudge day_1330 — 13:30 ET

### D1330 day_1330 — scheduled 13:30 ET, actual 13:50 ET
synthetic nudged filmed answer

### D1515 day_1515 — skipped (no answer)
"""
        with tempfile.TemporaryDirectory() as td:
            fixture = Path(td) / "synthetic-metrics.md"
            fixture.write_text(fixture_text, encoding="utf-8")
            report = measure.build_report([fixture])
        metrics = report["fixtures"][0]["metrics"]
        turns = metrics["turns"]
        dead_air = metrics["dead_air"]

        self.assertEqual(turns["total_events"], 8)
        self.assertEqual(turns["partial_events"], 2)
        self.assertEqual(turns["log_events"], 4)
        self.assertEqual(turns["skip_events"], 1)
        self.assertEqual(turns["nudge_events"], 1)
        self.assertEqual(turns["answer_events"], 6)
        self.assertEqual(turns["touched_questions"], 5)
        self.assertEqual(turns["completed_questions"], 4)
        self.assertEqual(turns["skipped_only_questions"], 1)
        self.assertEqual(turns["skipped_only_question_keys"], ["day_1515"])
        self.assertEqual(turns["answer_turns_on_completed_questions"], 6)
        self.assertEqual(
            turns["answer_turns_mean_per_completed_question"], 1.5
        )
        self.assertEqual(turns["answer_turns_max_per_completed_question"], 3)
        self.assertEqual(turns["events_on_completed_questions"], 7)
        self.assertEqual(turns["events_mean_per_completed_question"], 1.75)
        self.assertEqual(turns["events_max_per_completed_question"], 3)

        self.assertEqual(dead_air["timed_questions_touched"], 3)
        self.assertEqual(dead_air["timed_questions_answered"], 2)
        self.assertEqual(dead_air["timed_questions_unanswered"], 1)
        self.assertEqual(
            dead_air["unanswered_timed_question_keys"], ["day_1515"]
        )
        self.assertEqual(dead_air["late_timed_answers"], 2)
        self.assertEqual(dead_air["on_time_timed_answers"], 0)
        self.assertEqual(dead_air["dead_air_minutes_total"], 40)
        self.assertEqual(dead_air["dead_air_minutes_mean"], 20.0)
        self.assertEqual(dead_air["dead_air_minutes_max"], 20)
        self.assertEqual(
            dead_air["dead_air_minutes_by_question"],
            {"day_1100": 20, "day_1330": 20, "day_1515": None},
        )
        self.assertEqual(dead_air["nudge_to_log_minutes_total"], 20)
        self.assertEqual(dead_air["nudge_to_log_minutes_mean"], 20.0)
        self.assertEqual(dead_air["nudge_to_log_minutes_max"], 20)
        self.assertEqual(
            dead_air["nudge_to_log_minutes_by_question"], {"day_1330": 20}
        )

    def test_current_flow_runner_output_is_parsed(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            answers_dir = tmp / "answers"
            answers_dir.mkdir()
            fake_home = tmp / "home"
            fake_home.mkdir()
            answer_file = tmp / "answer.txt"
            answer_file.write_text(
                "synthetic runner roundtrip answer", encoding="utf-8"
            )
            fragment_file = tmp / "fragment.txt"
            fragment_file.write_text(
                "synthetic runner roundtrip fragment", encoding="utf-8"
            )
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(answers_dir)
            runner = [sys.executable, str(ROOT / "flow_runner.py")]
            for args in (
                [
                    "--date", "2000-01-05", "--log", "pain_tolerate",
                    "--actual-et", "07:40", "--answer-file", str(answer_file),
                ],
                [
                    "--date", "2000-01-05", "--partial", "pain_complaints",
                    "--slot", "complaints", "--actual-et", "08:02",
                    "--answer-file", str(fragment_file),
                ],
            ):
                proc = subprocess.run(
                    runner + args, env=env, capture_output=True, text=True
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
            fixture = answers_dir / "answers-2000-01-05.md"
            report = measure.build_report([fixture])
            events = report["fixtures"][0]["events"]
        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["event_type"], "log")
        self.assertEqual(events[0]["question_key"], "pain_tolerate")
        self.assertEqual(events[0]["actual_et"], "07:40")
        self.assertEqual(events[1]["event_type"], "partial")
        self.assertEqual(events[1]["question_key"], "pain_complaints")
        self.assertEqual(events[1]["slot"], "complaints")
        self.assertEqual(events[1]["actual_et"], "08:02")

    def test_no_live_answer_file_is_read(self):
        sentinel = "SYNTHETIC_LIVE_SENTINEL_MUST_NEVER_BE_READ"
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            fake_home = tmp / "home"
            home_live = fake_home / "workspace" / "daily-questions"
            home_live.mkdir(parents=True)
            home_live_file = home_live / "answers-2000-01-04.md"
            home_live_file.write_text(
                "# Answers 2000-01-04\n\n"
                "### M01 pain_tolerate — scheduled first thing ET, actual 08:00 ET\n"
                f"{sentinel}\n",
                encoding="utf-8",
            )
            env_live = tmp / "env-live"
            env_live.mkdir()
            env_live_file = env_live / "answers-2000-01-04.md"
            env_live_file.write_text(
                "# Answers 2000-01-04\n\n"
                "### M01 pain_tolerate — scheduled first thing ET, actual 08:00 ET\n"
                f"{sentinel}\n",
                encoding="utf-8",
            )
            fixture = tmp / "synthetic-isolation.md"
            fixture.write_text(
                "# Answers 2000-01-06\n\n"
                "### M01 pain_tolerate — scheduled first thing ET, actual 07:35 ET\n"
                "synthetic isolation fixture answer\n",
                encoding="utf-8",
            )

            opened = []
            active = {"on": False}

            def audit_hook(event, args):
                if active["on"] and event == "open":
                    target = args[0]
                    if isinstance(target, (str, bytes, os.PathLike)):
                        opened.append(os.fsdecode(os.fspath(target)))

            sys.addaudithook(audit_hook)
            old_env = {
                key: os.environ.get(key)
                for key in ("HOME", "GET_WHAT_YOU_WANT_ANSWERS_DIR")
            }
            os.environ["HOME"] = str(fake_home)
            os.environ["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(env_live)
            active["on"] = True
            try:
                report = measure.build_report([fixture])
            finally:
                active["on"] = False
                for key, value in old_env.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value

            resolved_opened = {Path(path).resolve() for path in opened}
            self.assertIn(fixture.resolve(), resolved_opened)
            for live_file in (home_live_file, env_live_file):
                self.assertNotIn(live_file.resolve(), resolved_opened)
            payload = measure.canonical_json(report)
            self.assertNotIn(sentinel, payload)
            self.assertEqual(report["fixtures"][0]["date"], "2000-01-06")
            self.assertEqual(
                report["fixtures"][0]["metrics"]["turns"]["completed_questions"],
                1,
            )


if __name__ == "__main__":
    unittest.main()
