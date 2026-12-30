"""What this is: proof that exporting answers keeps every word in order and leaves the answers folder alone."""
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "my_answers.py"

DAY_ONE = "2026-12-26"
DAY_TWO = "2026-12-28"
DAY_ONE_WORDS = "First made-up answer: I want a quiet morning with coffee."
DAY_ONE_LATER = "Second made-up answer with\ntwo lines kept word for word."
DAY_TWO_WORDS = "Made-up answer from the later day about walking by the river."

DAY_ONE_FILE = f"""# Answers {DAY_ONE}

### M01 pain_tolerate — scheduled first thing ET, actual 07:45 ET
{DAY_ONE_WORDS}

### D1100 day_1100 — scheduled 11:00 ET, actual 11:05 ET
{DAY_ONE_LATER}
"""

DAY_TWO_FILE = f"""# Answers {DAY_TWO}

### M01 pain_tolerate — scheduled first thing ET, actual 07:50 ET
{DAY_TWO_WORDS}
"""


def mode(path):
    return stat.S_IMODE(Path(path).stat().st_mode)


def snapshot(folder):
    found = {}
    for path in sorted(Path(folder).rglob("*")):
        rel = path.relative_to(folder).as_posix()
        if path.is_dir():
            found[rel] = ("dir", mode(path))
        else:
            found[rel] = ("file", mode(path), path.read_bytes(), path.stat().st_mtime_ns)
    return found


class MyAnswersTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.answers = self.tmp / "answers"
        self.answers.mkdir()
        (self.answers / f"answers-{DAY_TWO}.md").write_text(DAY_TWO_FILE, encoding="utf-8")
        (self.answers / f"answers-{DAY_ONE}.md").write_text(DAY_ONE_FILE, encoding="utf-8")
        (self.answers / "notes.md").write_text("a stranger's note", encoding="utf-8")
        (self.answers / "store.db").write_bytes(b"not a real database")
        self.out = self.tmp / "exported.md"
        self.env = dict(os.environ, GET_WHAT_YOU_WANT_ANSWERS_DIR=str(self.answers))

    def run_export(self, to, env=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "export", "--to", str(to)],
            capture_output=True, text=True, env=env or self.env)

    def test_export_keeps_both_days_in_order_and_leaves_folder_alone(self):
        before = snapshot(self.answers)
        done = self.run_export(self.out)
        self.assertEqual(done.returncode, 0, done.stderr)
        text = self.out.read_text(encoding="utf-8")
        self.assertIn(DAY_ONE_WORDS, text)
        self.assertIn(DAY_ONE_LATER, text)
        self.assertIn(DAY_TWO_WORDS, text)
        self.assertLess(text.index(f"# Answers {DAY_ONE}"), text.index(f"# Answers {DAY_TWO}"))
        self.assertLess(text.index(DAY_ONE_WORDS), text.index(DAY_ONE_LATER))
        self.assertLess(text.index(DAY_ONE_LATER), text.index(DAY_TWO_WORDS))
        self.assertNotIn("a stranger's note", text)
        self.assertEqual(mode(self.out), 0o600)
        self.assertEqual(snapshot(self.answers), before)

    def test_no_answers_refuses_and_makes_no_file(self):
        empty = self.tmp / "empty-answers"
        empty.mkdir()
        env = dict(self.env, GET_WHAT_YOU_WANT_ANSWERS_DIR=str(empty))
        out = self.tmp / "empty-export.md"
        done = self.run_export(out, env)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("no answers to export", done.stderr)
        self.assertFalse(out.exists())
        self.assertEqual(list(empty.iterdir()), [])

    def test_existing_file_is_refused_and_left_as_it_was(self):
        self.out.write_text("keep this file as it was\n", encoding="utf-8")
        self.out.chmod(0o640)
        before = (self.out.read_bytes(), mode(self.out))
        done = self.run_export(self.out)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("already exists", done.stderr)
        self.assertEqual((self.out.read_bytes(), mode(self.out)), before)


if __name__ == "__main__":
    unittest.main()
