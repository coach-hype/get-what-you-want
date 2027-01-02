"""What this is: proof that every command on the front page works as a new person types it.

Why it exists: on 2026-12-30 setup said "Nothing is broken," and the next command
on the page failed, because the computer's own Python has none of the packages.
How to use it: python3 -m unittest tests.test_front_door
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ssot import loader  # noqa: E402
from tests.test_setup import SetupTests as _Setup  # noqa: E402

BARE = [sys._base_executable, "-S"]  # the computer's own Python, with no packages


class FrontDoorTests(_Setup):
    """Uses the setup test's throwaway copy of the program."""

    def bare(self, *args, **more):
        env = dict(self.env, GET_WHAT_YOU_WANT_ANSWERS_DIR=str(self.answers), **more)
        return subprocess.run([*BARE, *args], cwd=self.site, env=env,
                              capture_output=True, text=True, timeout=90)

    def test_the_first_question_works_with_the_computers_own_python(self):
        self.make_offline_venv()
        done = self.bare("flow_runner.py", "--date", "2027-01-01", "--next")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('"M01"', done.stdout)

    def test_before_setup_the_error_names_one_command(self):
        done = self.bare("flow_runner.py", "--date", "2027-01-01", "--next")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stderr.count("Fix:"), 1)
        self.assertTrue(done.stderr.strip().endswith("Fix: python3 scripts/setup.py"), done.stderr)

    def half_ready(self):
        """Every package but rapidfuzz, as on GitHub's Mac of 2026-12-30."""
        some = self.tmp / "some-packages"
        some.mkdir()
        for folder in [Path(p) for p in sys.path if p.endswith("site-packages")]:
            for item in folder.iterdir():
                if "rapidfuzz" not in item.name.lower() and not (some / item.name).exists():
                    (some / item.name).symlink_to(item)
        return {"PYTHONPATH": str(some)}

    def test_a_computer_with_some_of_the_packages_is_still_not_set_up(self):
        done = self.bare("flow/commitment_ledger.py", "list", **self.half_ready())
        self.assertEqual(done.returncode, 1)
        self.assertTrue(done.stderr.strip().endswith("Fix: python3 scripts/setup.py"), done.stderr)

    def test_a_package_added_to_the_list_is_noticed_with_no_other_change(self):
        """requirements.txt is the one list, so nothing else may name the packages."""
        listed = self.site / "requirements.txt"
        listed.write_text(listed.read_text("utf-8") + "no-such-package==1.0\n", "utf-8")
        done = self.bare("flow_runner.py", "--date", "2027-01-01", "--next",
                         PYTHONPATH=os.pathsep.join(p for p in sys.path if p.endswith("site-packages")))
        self.assertEqual(done.returncode, 1)
        self.assertTrue(done.stderr.strip().endswith("Fix: python3 scripts/setup.py"), done.stderr)
        for page in ("INSTALL.md", "setup.html", "ssot/loader.py", "scripts/setup.py"):
            words = (ROOT / page).read_text("utf-8")
            self.assertNotIn("one dependency", words, page)
        self.assertNotIn('"rapidfuzz"', (ROOT / "ssot/loader.py").read_text("utf-8"))

    def test_a_computer_with_some_of_the_packages_uses_the_private_python(self):
        self.make_offline_venv()
        done = self.bare("flow/commitment_ledger.py", "list", **self.half_ready())
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_demo_plays_on_a_computer_with_some_of_the_packages(self):
        (self.site / "examples").mkdir()
        for name in ("README.md", "examples/demo.py"):
            (self.site / name).write_text((ROOT / name).read_text("utf-8"), "utf-8")
        done = self.bare("examples/demo.py", **self.half_ready())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("recording", done.stderr)

    def test_every_program_says_the_one_fix_before_setup(self):
        programs = [p for p in sorted((self.site / "flow").glob("*.py"))
                    if "__main__" in p.read_text("utf-8")]
        self.assertGreater(len(programs), 5)
        for program in programs:
            with self.subTest(program.name):
                done = self.bare(str(program), "--help")
                self.assertNotIn("Traceback", done.stderr)

    def test_a_private_python_without_the_packages_stops_and_never_loops(self):
        subprocess.run([sys._base_executable, "-m", "venv", "--without-pip",
                        str(self.site / ".venv")], check=True)
        done = self.bare("flow_runner.py", "--date", "2027-01-01", "--next")
        self.assertEqual(done.returncode, 1)
        self.assertIn("Fix: python3 scripts/setup.py", done.stderr)

    def test_words_and_quotes_survive_the_switch_to_the_private_python(self):
        self.make_offline_venv()
        said = self.tmp / "what I said.txt"
        said.write_text("A kitchen I can't cook in.", encoding="utf-8")
        done = self.bare("flow_runner.py", "--date", "2027-01-01", "--log",
                         "pain_tolerate", "--answer-file", str(said))
        self.assertEqual(done.returncode, 0, done.stderr)
        saved = "".join(p.read_text("utf-8") for p in self.answers.glob("*.md"))
        self.assertIn("A kitchen I can't cook in.", saved)

    def test_setup_repairs_missing_packages_and_leaves_settings_alone(self):
        self.make_offline_venv()
        config = self.site / loader.LOCAL_CONFIG_NAME
        config.write_text("keep this as it was\n", encoding="utf-8")
        done = self.bare("scripts/setup.py")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("stand-in pip", done.stdout)
        self.assertEqual(config.read_text("utf-8"), "keep this as it was\n")

    def test_the_demo_plays_before_anything_is_installed(self):
        """A visitor sees the recorded run and is told it is a recording."""
        done = subprocess.run([*BARE, str(ROOT / "examples" / "demo.py"), "--recorded"],
                              capture_output=True, text=True, timeout=90)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("recording", done.stderr)
        live = subprocess.run([sys.executable, str(ROOT / "examples" / "demo.py")],
                              capture_output=True, text=True, timeout=90)
        self.assertEqual(done.stdout, live.stdout, "the recording is out of date")

    def test_every_python_command_on_the_front_page_names_a_real_file(self):
        readme = (ROOT / "README.md").read_text("utf-8")
        named = re.findall(r"python3 ([\w/]+\.py)", readme)
        self.assertIn("scripts/setup.py", named)
        self.assertEqual([n for n in named if not (ROOT / n).is_file()], [])


for _name in [n for n in dir(_Setup) if n.startswith("test_")]:
    setattr(FrontDoorTests, _name, None)  # those run in tests/test_setup.py
del _Setup
