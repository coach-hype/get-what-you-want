"""What this is: proof the answers folder and the program's own files are private after a save."""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import private_files  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402

DATE = "2026-12-27"


def mode(path):
    return stat.S_IMODE(Path(path).stat().st_mode)


class PrivateFilesTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.answers = self.tmp / "answers"
        self.answers.mkdir()
        self.answers.chmod(0o755)
        config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
        config["timezone"] = "Europe/London"
        config["timezone_label"] = "GMT"
        config["paths"]["answers_dir"] = str(self.answers)
        self.config_file = self.tmp / loader.LOCAL_CONFIG_NAME
        self.config_file.write_text(json.dumps(config), encoding="utf-8")
        env = mock.patch.dict(os.environ, {
            loader.CONFIG_ENV: str(self.config_file),
            "HOME": str(self.tmp / "fake-home"),
            "GET_WHAT_YOU_WANT_ANSWERS_DIR": str(self.answers),
        })
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(private_files.OBLIGATIONS_ENV, None)

    def run_runner(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "flow_runner.py"), *args],
                              capture_output=True, text=True, env=dict(os.environ))

    def save_answer(self, text):
        path = self.tmp / "answer.txt"
        path.write_text(text, encoding="utf-8")
        return self.run_runner("--date", DATE, "--log", "pain_tolerate",
                               "--answer-file", str(path))

    def test_saving_an_answer_locks_the_folder_and_program_files(self):
        stranger = self.answers / "my-notes.txt"
        stranger.write_text("my own notes", encoding="utf-8")
        stranger.chmod(0o644)
        done = self.save_answer("made up answer about my kitchen")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(mode(self.answers), 0o700)
        self.assertEqual(mode(self.answers / f"answers-{DATE}.md"), 0o600)
        databases = list(self.answers.glob("store.db*"))
        self.assertTrue(databases)
        for path in databases:
            self.assertEqual(mode(path), 0o600, path.name)
        obligations = self.answers / ".reply-obligations"
        self.assertTrue(obligations.is_dir())
        self.assertEqual(mode(obligations), 0o700)
        for path in obligations.rglob("*"):
            self.assertFalse(path.is_symlink())
            self.assertEqual(mode(path), 0o700 if path.is_dir() else 0o600, path)
        self.assertEqual(mode(stranger), 0o644)
        self.assertEqual(stranger.read_text(encoding="utf-8"), "my own notes")

    def test_helper_locks_own_files_and_leaves_outside_obligations_alone(self):
        stranger = self.answers / "stranger.bin"
        stranger.write_bytes(b"keep me")
        stranger.chmod(0o644)
        (self.answers / f"answers-{DATE}.md").write_text("made up", encoding="utf-8")
        (self.answers / "store.db-wal").write_text("made up", encoding="utf-8")
        space = self.answers / "space"
        (space / "nested").mkdir(parents=True)
        (space / "inbox.json").write_text("[]", encoding="utf-8")
        (space / "nested" / "offer.json").write_text("{}", encoding="utf-8")
        outside = self.tmp / "outside-state"
        outside.mkdir()
        (outside / "obligations.json").write_text("{}", encoding="utf-8")
        outside.chmod(0o755)
        (outside / "obligations.json").chmod(0o644)
        os.environ[private_files.OBLIGATIONS_ENV] = str(outside)
        private_files.lock(self.answers)
        self.assertEqual(mode(self.answers), 0o700)
        for name in (f"answers-{DATE}.md", "store.db-wal"):
            self.assertEqual(mode(self.answers / name), 0o600, name)
        self.assertEqual(mode(space), 0o700)
        self.assertEqual(mode(space / "nested"), 0o700)
        self.assertEqual(mode(space / "inbox.json"), 0o600)
        self.assertEqual(mode(space / "nested" / "offer.json"), 0o600)
        self.assertEqual(mode(stranger), 0o644)
        self.assertEqual(mode(outside), 0o755)
        self.assertEqual(mode(outside / "obligations.json"), 0o644)

    def test_helper_locks_the_real_folder_when_answers_is_a_link(self):
        real = self.tmp / "real-answers"
        real.mkdir()
        real.chmod(0o755)
        answer = real / f"answers-{DATE}.md"
        answer.write_text("# made up\n", encoding="utf-8")
        answer.chmod(0o644)
        linked = self.tmp / "linked-answers"
        linked.symlink_to(real, target_is_directory=True)
        private_files.lock(linked)
        self.assertEqual(mode(real), 0o700)
        self.assertEqual(mode(answer), 0o600)

    def test_helper_never_follows_a_link_out_of_the_folder(self):
        outside_dir = self.tmp / "outside"
        outside_dir.mkdir()
        outside_file = outside_dir / "secret.txt"
        outside_file.write_text("not part of the answers", encoding="utf-8")
        outside_dir.chmod(0o755)
        outside_file.chmod(0o644)
        (self.answers / f"answers-{DATE}.md").symlink_to(outside_file)
        obligations = self.answers / ".reply-obligations"
        obligations.mkdir()
        (obligations / "linked.json").symlink_to(outside_file)
        (obligations / "state.json").write_text("{}", encoding="utf-8")
        space = self.answers / "space"
        space.mkdir()
        (space / "linked-out").symlink_to(outside_dir, target_is_directory=True)
        private_files.lock(self.answers)
        self.assertEqual(mode(self.answers), 0o700)
        self.assertEqual(mode(outside_dir), 0o755)
        self.assertEqual(mode(outside_file), 0o644)
        self.assertEqual(mode(obligations), 0o700)
        self.assertEqual(mode(obligations / "state.json"), 0o600)

    def test_helper_does_not_raise_when_a_mode_cannot_be_set(self):
        with mock.patch.object(private_files.os, "chmod", side_effect=PermissionError("no")):
            private_files.lock(self.answers)

    def test_store_and_space_saves_lock_their_files(self):
        path = self.answers / f"answers-{DATE}.md"
        path.write_text(f"# Answers {DATE}\n", encoding="utf-8")
        store.index_answers_file(self.answers, path)
        self.assertEqual(mode(self.answers), 0o700)
        self.assertEqual(mode(self.answers / "store.db"), 0o600)

        inbox = self.tmp / "in.txt"
        inbox.write_text("made up typed answer", encoding="utf-8")
        done = subprocess.run(
            [sys.executable, str(ROOT / "space" / "sync.py"), "add", "--date", DATE,
             "--key", "pain_tolerate", "--answer-file", str(inbox)],
            capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(mode(self.answers), 0o700)
        self.assertEqual(mode(self.answers / "space"), 0o700)
        self.assertEqual(mode(self.answers / "space" / "inbox.json"), 0o600)


if __name__ == "__main__":
    unittest.main()
