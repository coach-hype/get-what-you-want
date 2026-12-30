"""What this is: proof that one command saves a working config.json from four made-up answers."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PERSONAL = ("paths", "person", "schedule", "space", "timezone", "timezone_label")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ssot import loader  # noqa: E402


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.site = self.tmp / "site"
        self.copy_site()
        self.answers = self.tmp / "made-up-answers"
        fake = self.tmp / "bin"
        fake.mkdir()
        (fake / "crontab").write_text("#!/bin/sh\nexit 0\n")
        (fake / "crontab").chmod(0o755)
        self.env = dict(os.environ, PATH="%s:%s" % (fake, os.environ["PATH"]))
        self.env.pop("GET_WHAT_YOU_WANT_CONFIG", None)
        self.env.pop("GET_WHAT_YOU_WANT_ANSWERS_DIR", None)

    def copy_site(self):
        for name in ("ssot", "flow", "scripts"):
            shutil.copytree(ROOT / name, self.site / name,
                            ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("flow_runner.py", "requirements.txt"):
            shutil.copy2(ROOT / name, self.site / name)

    def run_setup(self, typed, *args):
        return subprocess.run([sys.executable, str(self.site / "scripts" / "setup.py"), *args],
                              input=typed, capture_output=True, text=True, env=self.env)

    def make_offline_venv(self):
        """A .venv like a real one, whose pip installs nothing and whose packages are this run's own."""
        subprocess.run([sys._base_executable, "-m", "venv", "--without-pip",
                        str(self.site / ".venv")], check=True)
        python = self.site / ".venv" / "bin" / "python3"
        packages = Path(subprocess.run(
            [str(python), "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
            capture_output=True, text=True, check=True).stdout.strip())
        (packages / "pip").mkdir()
        (packages / "pip" / "__init__.py").write_text("")
        (packages / "pip" / "__main__.py").write_text("print('stand-in pip')\n")
        (packages / "borrowed.pth").write_text(
            "\n".join(path for path in sys.path if path.endswith("site-packages")) + "\n")
        return python

    def test_the_first_command_a_person_runs_goes_all_the_way(self):
        """No --skip-install, started by the computer's own Python, as the README says."""
        self.make_offline_venv()
        typed = "Sam\nEurope/London\nyes\n%s\n" % self.answers
        done = subprocess.run(
            [sys._base_executable, "-S", str(self.site / "scripts" / "setup.py")],
            input=typed, capture_output=True, text=True, env=self.env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("stand-in pip", done.stdout)
        self.assertIn("Saved config.json.", done.stdout)
        self.assertTrue((self.site / loader.LOCAL_CONFIG_NAME).is_file())

    def test_questions_and_saving_leave_nothing_to_fix(self):
        typed = "Sam\nEurope/London\nyes\n%s\n" % self.answers
        done = self.run_setup(typed, "--skip-install")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        config = json.loads((self.site / loader.LOCAL_CONFIG_NAME).read_text(encoding="utf-8"))
        self.assertEqual(sorted(config), sorted(PERSONAL))
        self.assertEqual(config["person"]["name"], "Sam")
        self.assertEqual(config["timezone"], "Europe/London")
        self.assertTrue(config["timezone_label"])
        self.assertEqual(config["paths"]["answers_dir"], str(self.answers))
        example = json.loads(loader.ssot_paths(ROOT)[loader.CONFIG_FILE].read_text(encoding="utf-8"))
        self.assertEqual(config["schedule"]["daytime_check_ins"],
                         example["schedule"]["daytime_check_ins"])
        doctor = subprocess.run(
            [sys.executable, str(self.site / "scripts" / "doctor.py"), "--json"],
            capture_output=True, text=True, env=self.env)
        report = json.loads(doctor.stdout)
        self.assertEqual([c for c in report["checks"] if c["state"] == "FIX"], [])

    def test_custom_check_in_times_are_saved(self):
        typed = "Sam\nEurope/London\nno\n09:00, 12:30, 14:00, 16:00, 18:30, 20:00\n%s\n" % self.answers
        done = self.run_setup(typed, "--skip-install")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        config = json.loads((self.site / loader.LOCAL_CONFIG_NAME).read_text(encoding="utf-8"))
        self.assertEqual(config["schedule"]["daytime_check_ins"],
                         ["09:00", "12:30", "14:00", "16:00", "18:30", "20:00"])
        self.assertEqual(config["schedule"]["evening_synthesis_after"], "20:00")

    def test_existing_config_is_left_alone(self):
        path = self.site / loader.LOCAL_CONFIG_NAME
        path.write_text("keep this as it was\n", encoding="utf-8")
        done = self.run_setup("", "--skip-install")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("already exists", done.stdout)
        self.assertEqual(path.read_text(encoding="utf-8"), "keep this as it was\n")
        self.assertFalse((self.site / ".venv").exists())

    def test_old_python_is_told_plainly(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import setup
        self.assertTrue(setup.python_is_old((3, 9, 18)))
        message = setup.old_python_message((3, 9, 18))
        self.assertIn("3.11", message)
        self.assertIn("Python", message)


if __name__ == "__main__":
    unittest.main()
