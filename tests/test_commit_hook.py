"""A commit that breaks a house rule is refused, in a real git repository."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class CommitHookTests(unittest.TestCase):
    """The installed hook runs, refuses bad pages and lets good ones through."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name).resolve() / "copy"
        self.env = {key: value for key, value in os.environ.items()
                    if not key.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        names = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT,
                               capture_output=True, text=True, check=True).stdout.splitlines()
        for name in names:
            if (ROOT / name).exists():
                (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, self.repo / name, follow_symlinks=False)
        self.git("init", "-q", "-b", "try")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.com")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")
        self.install()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env,
                              capture_output=True, text=True)

    def install(self):
        done = subprocess.run(["bash", "scripts/install_hook.sh"], cwd=self.repo,
                              env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout

    def commit(self, name, text):
        """Write one file, try to commit it, and return (landed, output)."""
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        before = self.git("rev-parse", "HEAD").stdout
        path.write_text(text, "utf-8")
        self.git("add", "-A")
        done = self.git("commit", "-m", "try")
        landed = self.git("rev-parse", "HEAD").stdout != before
        if not landed:
            self.git("rm", "-qf", "--cached", name)
            path.unlink()
        return landed, done.stdout + done.stderr

    def test_only_a_good_page_lands(self):
        good = (ROOT / "docs" / "arc42" / "one-front-door.md").read_text("utf-8")
        landed, said = self.commit("docs/notes/idea.md", good)
        self.assertFalse(landed)
        self.assertIn("not in a triADiC folder", said)
        landed, said = self.commit("skills/bare.md", "# No opening lines\n")
        self.assertFalse(landed)
        self.assertIn("skills/bare.md: missing", said)
        landed, said = self.commit("scripts/bare.py", "import sys\n")
        self.assertFalse(landed)
        self.assertIn("scripts/bare.py: header lacks", said)
        landed, said = self.commit("docs/arc42/new.md", good)
        self.assertFalse(landed)
        self.assertIn("out of date", said)
        landed, said = self.commit("skills/fine.md", good)
        self.assertTrue(landed, said)

    def test_installing_twice_keeps_one_hook(self):
        self.assertIn("Already on", self.install())


if __name__ == "__main__":
    unittest.main()
