"""What this is: proof that a scheduled check-in runs from cron's bare environment, and that delivery is tracked."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ssot import loader  # noqa: E402

DAY = "2026-12-20"


class SchedulerDeliveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name) / "my 100% answers"
        self.dir.mkdir()
        settings = json.loads(loader.ssot_paths()[loader.CONFIG_FILE].read_text())
        settings["paths"]["answers_dir"] = str(self.dir)
        self.config = Path(tmp.name) / "own settings.json"
        self.config.write_text(json.dumps(settings))
        self.env = {**os.environ, loader.CONFIG_ENV: str(self.config),
                    "GET_WHAT_YOU_WANT_ANSWERS_DIR": str(self.dir)}

    def spec(self):
        run = subprocess.run([sys.executable, str(ROOT / "scripts/install_scheduler.py"),
                              "--config", str(self.config)],
                             capture_output=True, text=True, env=self.env)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)["spec"]

    def runner(self, *args, code=0):
        run = subprocess.run([sys.executable, str(ROOT / "flow_runner.py"), "--date", DAY, *args],
                             capture_output=True, text=True, env=self.env)
        self.assertEqual(run.returncode, code, run.stderr)
        return json.loads(run.stdout) if code == 0 else run.stderr

    def proof(self, clock):
        return {row["key"]: row for row in self.runner("--now", clock, "--proof")["check_ins"]}

    def test_a_generated_line_runs_in_an_empty_environment(self):
        line = next(x for x in self.spec()["crontab_block"].splitlines() if "day_1100" in x)
        command = line.split(" ", 5)[5]
        self.assertNotIn("%", command.replace(r"\%", ""))
        run = subprocess.run(["env", "-i", "/bin/sh", "-c", command.replace(r"\%", "%")],
                             capture_output=True, text=True, cwd="/")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("turn_envelope", json.loads(run.stdout))

    def test_the_folder_is_the_one_the_script_sits_in(self):
        spec = self.spec()
        self.assertEqual(spec["skill_dir"], str(ROOT))
        for entry in spec["entries"]:
            self.assertIn(str(ROOT / "flow_runner.py"), entry["prompt"])
            self.assertIn("--due --say", entry["prompt"])

    def test_three_facts_stay_separate(self):
        self.runner("--now", "11:00", "--due")
        self.runner("--now", "13:30", "--due")
        words = self.dir / "a.txt"
        words.write_text("made up")
        self.runner("--now", "13:31", "--log", "day_1330", "--answer-file", str(words))
        rows = self.proof("16:00")
        self.assertEqual({key: row["problem"] for key, row in rows.items()},
                         {"day_1100": "arrival_unproven", "day_1330": None, "day_1515": "did_not_run"})
        self.assertEqual((rows["day_1330"]["arrived"], rows["day_1330"]["answered"]), ("answered", True))
        self.runner("--arrived", "day_1100", "--message-id", "made-up-1")
        row = self.proof("16:00")["day_1100"]
        self.assertEqual((row["arrived"], row["answered"], row["problem"]), ("text", False, None))

    def test_arrival_needs_a_real_send(self):
        self.assertIn("REFUSED", self.runner("--arrived", "day_1100", "--message-id", "x", code=1))
        self.runner("--now", "11:00", "--due")
        self.assertIn("REFUSED", self.runner("--arrived", "day_1100", code=1))
        self.assertIn("REFUSED", self.runner(
            "--arrived", "day_1100", "--message-id", "x", "--channel", "Voice", code=1))
        self.assertIsNone(self.proof("12:00")["day_1100"]["arrived"])


if __name__ == "__main__":
    unittest.main()
