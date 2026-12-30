"""One clock: the whole program can be moved to another day."""
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import clock  # noqa: E402


class ClockTests(unittest.TestCase):
    """The setting moves time; a bad setting is refused; no second clock."""

    def test_the_setting_moves_the_time(self):
        with mock.patch.dict(os.environ, {clock.NOW_ENV: "2027-01-02T08:00:00-05:00"}):
            self.assertEqual(clock.now(timezone.utc).isoformat(), "2027-01-02T13:00:00+00:00")

    def test_a_time_without_an_offset_is_refused(self):
        for text in ("2027-01-02T08:00:00", "tomorrow"):
            with self.subTest(text), mock.patch.dict(os.environ, {clock.NOW_ENV: text}):
                with self.assertRaisesRegex(SystemExit, "Fix:"):
                    clock.now(timezone.utc)

    def test_no_other_file_reads_the_clock(self):
        files = [ROOT / "flow_runner.py", *(ROOT / "flow").glob("*.py")]
        second = [path.name for path in files if path.name != "clock.py"
                  and any(call in path.read_text("utf-8") for call in
                          ("datetime.now(", "date.today(", "utcnow(", "time.time("))]
        self.assertEqual(second, [], "Fix: call clock.now(tz) instead")

    def test_an_answer_is_filed_at_the_set_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            answer = Path(tmp) / "answer.txt"
            answer.write_text("A made-up answer.", "utf-8")
            env = dict(os.environ, GET_WHAT_YOU_WANT_ANSWERS_DIR=tmp,
                       **{clock.NOW_ENV: "2027-01-02T08:00:00-05:00"})
            done = subprocess.run(
                [sys.executable, str(ROOT / "flow_runner.py"), "--date", "2027-01-02",
                 "--log", "pain_tolerate", "--answer-file", str(answer)],
                env=env, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            saved = (Path(tmp) / "answers-2027-01-02.md").read_text("utf-8")
        self.assertIn("2027-01-02T08:00:00-05:00", saved)


if __name__ == "__main__":
    unittest.main()
