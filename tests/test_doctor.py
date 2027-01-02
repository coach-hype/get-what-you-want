"""What this is: proof that the doctor names the right fix, and that the pointer block never harms a person's file."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ssot import loader  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.answers = self.dir / "answers"
        self.answers.mkdir(mode=0o700)
        self.example = json.loads(loader.ssot_paths()[loader.CONFIG_FILE].read_text())
        self.wording = loader.load_config(loader.ssot_paths()[loader.CONFIG_FILE]).doctor
        self.settings = json.loads(json.dumps(self.example))
        self.settings["paths"]["answers_dir"] = str(self.answers)
        self.settings["person"]["name"] = "Sam"
        # An empty crontab, so a test never reads the real one.
        fake = self.dir / "bin"
        fake.mkdir()
        (fake / "crontab").write_text(f"#!/bin/sh\ncat '{self.dir}/crontab.txt' 2>/dev/null\n")
        (fake / "crontab").chmod(0o755)
        self.env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}",
                    loader.CONFIG_ENV: str(self.dir / "own.json")}
        self.env.pop("GET_WHAT_YOU_WANT_ANSWERS_DIR", None)

    def run_tool(self, name, *args):
        (self.dir / "own.json").write_text(json.dumps(self.settings))
        return subprocess.run([sys.executable, str(ROOT / name), *map(str, args)],
                              capture_output=True, text=True, env=self.env)


class DoctorTests(Case):
    def checks(self, *args):
        run = self.run_tool("scripts/doctor.py", "--json", *args)
        out = json.loads(run.stdout)
        self.assertEqual(run.returncode, 0 if out["ok"] else 1)
        return {item["name"]: item for item in out["checks"]}

    def jobs(self, change=lambda text: text):
        spec = json.loads(self.run_tool("scripts/install_scheduler.py").stdout)["spec"]
        path = self.dir / "jobs.txt"
        path.write_text(change("\n".join(f"{e['name']} at {e['time']}: {e['prompt']}"
                                         for e in spec["entries"] if e["cron"])))
        return path

    def test_a_good_setup_has_nothing_to_fix(self):
        found = self.checks("--jobs", self.jobs())
        self.assertEqual({n: c["state"] for n, c in found.items() if c["state"] != "OK"},
                         {"Delivery": "Later"})
        self.assertEqual(list(self.answers.iterdir()), [])

    def test_a_typed_name_equal_to_the_example_is_not_flagged(self):
        self.settings["person"]["name"] = self.example["person"]["name"]
        found = self.checks("--jobs", self.jobs())
        self.assertEqual(found[self.wording.labels.settings]["state"], "OK")
        self.assertNotIn("CHECK", {item["state"] for item in found.values()})
        (self.dir / "own.json").write_text(json.dumps(self.settings))
        report = subprocess.run([sys.executable, str(ROOT / "scripts" / "doctor.py"),
                                 "--jobs", str(self.jobs())],
                                capture_output=True, text=True, env=self.env)
        self.assertEqual(report.returncode, 0, report.stdout + report.stderr)
        self.assertNotIn("CHECK", report.stdout)
        self.assertEqual(report.stdout.strip().splitlines()[-1],
                         self.wording.lines.summary_nothing_broken)

    def test_a_missing_config_is_still_flagged(self):
        site = self.dir / "site"
        for name in ("ssot", "flow", "scripts"):
            shutil.copytree(ROOT / name, site / name,
                            ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("flow_runner.py", "requirements.txt"):
            shutil.copy2(ROOT / name, site / name)
        env = {key: value for key, value in self.env.items() if key != loader.CONFIG_ENV}
        run = subprocess.run([sys.executable, str(site / "scripts" / "doctor.py"), "--json"],
                             capture_output=True, text=True, env=env)
        report = json.loads(run.stdout)
        settings = next(item for item in report["checks"]
                        if item["name"] == self.wording.labels.settings)
        self.assertEqual(settings["state"], "FIX")

    def test_every_problem_names_a_fix(self):
        self.settings["timezone"] = "Nowhere/Land"
        self.assertEqual(self.checks()[self.wording.labels.settings]["state"], "FIX")
        self.settings["timezone"] = "Europe/London"
        self.settings["paths"]["answers_dir"] = "/dev/null/answers"
        found = self.checks()
        self.assertEqual(found[self.wording.labels.answers_folder]["state"], "FIX")
        for item in found.values():
            self.assertEqual(bool(item["fix"]), item["state"] in ("CHECK", "FIX"), item)
        self.settings["paths"]["answers_dir"] = str(self.answers)
        self.answers.chmod(0o755)
        found = self.checks()
        self.assertEqual(found[self.wording.labels.answers_folder]["state"], "CHECK")
        for item in found.values():
            self.assertEqual(bool(item["fix"]), item["state"] in ("CHECK", "FIX"), item)
        self.settings["endpointing"]["typo"] = 1
        self.assertEqual(self.checks()[self.wording.labels.settings]["state"], "FIX")

    def test_the_schedule_is_compared_with_the_real_one(self):
        for change, word in ((lambda t: "\n".join(t.splitlines()[1:]), "missing"),
                             (lambda t: t.replace("--due", "--nudge"), "old command")):
            found = self.checks("--jobs", self.jobs(change))["Schedule"]
            self.assertEqual(found["state"], "FIX")
            self.assertIn(word, found["found"])
        (self.dir / "crontab.txt").write_text("0 11 * * * python3 flow_runner.py --due\n")
        self.assertIn("both send", self.checks("--jobs", self.jobs())["Schedule"]["found"])

    def test_delivery_counts_from_the_first_check_in_that_ran(self):
        now = datetime.now(ZoneInfo(self.settings["timezone"]))
        first = self.settings["schedule"]["daytime_check_ins"][0]
        if now.strftime("%H:%M") < first:
            self.skipTest("no check-in time has come yet today")
        self.run_tool("flow_runner.py", "--date", now.date().isoformat(), "--now", first, "--due")
        found = self.checks()["Delivery"]
        self.assertIn(found["state"], ("CHECK", "FIX"))
        lines = loader.load_config(loader.ssot_paths()[loader.CONFIG_FILE]).doctor.lines
        template = lines.delivery_did_not_run if found["state"] == "FIX" else lines.delivery_unproven
        self.assertIn(template.split("} ", 1)[-1], found["found"])


class PackageTests(unittest.TestCase):
    def test_without_its_own_python_it_points_to_setup(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import doctor
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "requirements.txt").write_text("no-such-package==1.0\n")
            with mock.patch.object(doctor, "ROOT", Path(tmp)):
                self.assertIn("INSTALL.md", doctor.check_packages(sys.executable)["fix"])
                Path(tmp, ".venv").mkdir()
                self.assertIn("pip install", doctor.check_packages(sys.executable)["fix"])


class PointerBlockTests(Case):
    def test_the_file_comes_back_byte_for_byte(self):
        for raw in (b"", b"my rules\n", b"no last line", b"windows\r\nlines\r\n", "caf\u00e9\n\n".encode()):
            with self.subTest(raw):
                path = self.dir / "AGENTS.md"
                path.write_bytes(raw)
                for expected in ("added", "nothing_to_change"):
                    out = json.loads(self.run_tool("scripts/pointer_block.py", "add", path).stdout)
                    self.assertEqual(out["result"], expected)
                self.assertTrue(path.read_bytes().startswith(raw))
                self.assertIn(str(ROOT / "flow_runner.py"), path.read_text())
                path.write_bytes(path.read_bytes() + b"added later\n")
                self.run_tool("scripts/pointer_block.py", "remove", path)
                self.assertEqual(path.read_bytes(), raw + b"added later\n")

    def test_asking_for_a_check_in_gets_a_question_not_silence(self):
        """2027-01-02 dry run: after the first nudge, --due says quiet, so "check in" must use --next."""
        block = self.run_tool("scripts/pointer_block.py", "show").stdout
        asked = [line for line in block.splitlines() if '"check in"' in line]
        timed = [line for line in block.splitlines() if "scheduled check-in" in line]
        self.assertEqual(len(asked), 1, block)
        self.assertIn("--next --say", asked[0])
        self.assertNotIn("--due", asked[0])
        self.assertTrue(timed and "--due --say" in timed[0], block)

    def test_an_old_block_is_brought_up_to_date(self):
        path = self.dir / "AGENTS.md"
        path.write_text("mine\n")
        self.run_tool("scripts/pointer_block.py", "add", path)
        good = path.read_text()
        path.write_text(good.replace("word for word", "old words"))
        self.assertIn("updated", self.run_tool("scripts/pointer_block.py", "add", path).stdout)
        self.assertEqual(path.read_text(), good)

    def test_damaged_marks_and_missing_files_are_left_alone(self):
        path = self.dir / "AGENTS.md"
        for text in ("<!-- get-what-you-want:start -->\nmine",
                     "<!-- get-what-you-want:end -->\n<!-- get-what-you-want:start -->"):
            path.write_text(text)
            run = self.run_tool("scripts/pointer_block.py", "add", path)
            self.assertIn("REFUSED", run.stderr)
            self.assertEqual(path.read_text(), text)
        self.assertIn("REFUSED", self.run_tool("scripts/pointer_block.py", "add", self.dir / "none.md").stderr)
        self.assertFalse((self.dir / "none.md").exists())


if __name__ == "__main__":
    unittest.main()
