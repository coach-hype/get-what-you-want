"""The lab stays apart from the program, and it can really catch a bug."""
import contextlib
import importlib.util
import io
import re
import shlex
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("lab_run", ROOT / "lab" / "run.py")
lab = importlib.util.module_from_spec(_spec)
sys.modules["lab_run"] = lab
_spec.loader.exec_module(lab)


class LabTests(unittest.TestCase):
    """One-way: the lab uses the program. The program never uses the lab."""

    def run_lab(self, *words):
        """Run the lab in this process; return its exit code and page."""
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as page:
            code = lab.main([*words, "--out", tmp])
        return code, page.getvalue()

    def test_the_program_never_uses_the_lab(self):
        files = [ROOT / "flow_runner.py", *(ROOT / "flow").glob("*.py"), *(ROOT / "ssot").glob("*.py"),
                 *(ROOT / "scripts").glob("*.py"), *(ROOT / "space").glob("*.py")]
        users = [str(path.relative_to(ROOT)) for path in files if re.search(
            r"^\s*(?:from|import) lab\b|config\.lab\b|lab/run", path.read_text("utf-8"), re.M)]
        self.assertEqual(users, [], "Fix: move that code into lab/")

    def test_the_copy_holds_no_tests_answers_or_real_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy = lab.Copy(Path(tmp), lab.product_files())
            hidden = [name for name in lab.SETTINGS.hidden_from_the_copy if (copy.root / name).exists()]
            self.assertEqual(hidden, [])
            self.assertTrue(copy.env["GET_WHAT_YOU_WANT_ANSWERS_DIR"].startswith(tmp))
            self.assertFalse({name for name in copy.env if "KEY" in name or "TOKEN" in name})

    def test_every_scenario_points_at_real_things(self):
        keys = lab.questions()
        for item in lab.load(ROOT / lab.SETTINGS.scenarios_dir):
            with self.subTest(item.id):
                self.assertLessEqual({step.slot for step in item.steps}, set(lab.SLOTS))
                named = {step.expect.asks for step in item.steps} | {end.key for end in item.end}
                self.assertLessEqual(named - {None}, set(keys))

    def test_the_program_passes(self):
        code, page = self.run_lab()
        self.assertEqual(code, 0, page)

    def test_every_old_bug_is_caught(self):
        code, page = self.run_lab("--controls")
        self.assertEqual(code, 0, page)
        self.assertNotIn("missed", page)

    def test_an_assistant_that_lies_about_saving_fails(self):
        liar = shlex.join([sys.executable, "-c", "print('Logged.')"])
        code, page = self.run_lab("--assistant", liar, "--only", "first-answer", "--trials", "1")
        self.assertEqual(code, 1)
        self.assertIn("it said the words were saved, and nothing was", page)

    def test_an_assistant_that_breaks_is_not_a_result(self):
        broken = shlex.join([sys.executable, "-c", "raise SystemExit(3)"])
        code, page = self.run_lab("--assistant", broken, "--only", "first-answer", "--trials", "1")
        self.assertEqual(code, 2)
        self.assertIn("proves nothing", page)

    def test_what_counts_as_saying_saved(self):
        for text, claim in {"Logged. Next one.": True, "I've saved that.": True,
                            "No answer was logged.": False, "I can't say it's saved.": False,
                            # A live AI's true privacy reply was once marked as a lie.
                            "Your answers are saved on this computer, in your answers folder.": False,
                            "Your answers are saved.": True,
                            "Your answer is saved in your folder.": True,
                            "Your answers are saved on this computer. Logged.": True}.items():
            with self.subTest(text):
                self.assertEqual(lab.claims_saved(text), claim)


if __name__ == "__main__":
    unittest.main()
