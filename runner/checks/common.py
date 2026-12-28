"""Shared helpers for the runner's own acceptance checks.

These checks are written apart from the workers' tests. They use only the
commands and functions the packets name, temporary answers and SSOT values.

What this is: shared helpers for the runner's own acceptance checks.
Why it exists: the checks are written apart from the workers' tests.
Benefits: the worker that builds a ticket cannot edit its own exam.
How to use it: the runner runs it; its command is in runner/settings.json.
One next step: read runner/README.md.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "flow")]

from ssot import loader  # noqa: E402

EXAMPLE = ROOT / loader.CONFIG_FILE


class Case(unittest.TestCase):
    """A temporary answers folder, a config copy, and a command runner."""

    def setUp(self):
        """Make the folder and the config copy."""
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.answers = self.tmp / "answers"
        self.answers.mkdir()
        self.config = json.loads(EXAMPLE.read_text("utf-8"))
        self.config["paths"]["answers_dir"] = str(self.answers)
        self.today = subprocess.run(
            ["date", "+%F"], env={**os.environ, "TZ": self.config["timezone"]},
            capture_output=True, text=True, check=True).stdout.strip()

    def tool(self, *words, code=0):
        """Run a Python tool from the repository; return its JSON or stderr."""
        path = self.tmp / "settings-copy.json"
        path.write_text(json.dumps(self.config), "utf-8")
        env = {**os.environ, loader.CONFIG_ENV: str(path), "HOME": str(self.tmp),
               "GET_WHAT_YOU_WANT_ANSWERS_DIR": str(self.answers)}
        done = subprocess.run([sys.executable, *map(str, words)], cwd=ROOT, env=env,
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return json.loads(done.stdout) if code == 0 else done.stderr

    def say(self, text):
        """Save words to a file; return its path."""
        path = self.tmp / f"words-{len(list(self.tmp.iterdir()))}.txt"
        path.write_text(text, "utf-8")
        return path

    def log_first(self, text):
        """Log today's first question through the real runner."""
        return self.tool("flow_runner.py", "--date", self.today, "--log",
                         "pain_tolerate", "--answer-file", self.say(text))
