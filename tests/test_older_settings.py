"""What this is: proof that an update keeps working with the config.json a person already has."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from ssot import loader

ROOT = Path(__file__).resolve().parents[1]


class OlderSettingsTests(unittest.TestCase):
    def load(self, own):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "own-settings.json"
            path.write_text(json.dumps(own))
            return loader.load_config(path)

    def shipped(self):
        return json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE))

    def test_the_example_each_version_ended_with_still_loads(self):
        """People copied the example of their version, so each one is a real config.json."""
        def git(*args):
            return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
        commits = git("log", "--format=%H", "--", loader.CONFIG_FILE).stdout.split()
        if not commits:
            self.skipTest("no git history in this copy")
        seen = set()
        for commit in commits:
            old = git("show", f"{commit}:{loader.CONFIG_FILE}")
            if old.returncode:
                continue
            own = json.loads(old.stdout)
            if own["bundle_version"] in seen:  # newest first, so this one was replaced
                continue
            seen.add(own["bundle_version"])
            with self.subTest(own["bundle_version"]):
                self.load(own)

    def test_own_values_win_and_new_ones_are_filled(self):
        own = self.shipped()
        own["endpointing"].update(base_ms=2200, min_speech_ms=301)
        own["bundle_version"] = "1.0.0"
        del own["router"]["leading_fillers"], own["commitments"], own["install"]["backup_dir"]
        config = self.load(own)
        self.assertEqual(config.endpointing.min_speech_ms, 301)
        self.assertTrue(config.router.leading_fillers and config.install.backup_dir)
        self.assertEqual(config.bundle_version, self.shipped()["bundle_version"])

    def test_a_typo_and_a_missing_personal_setting_still_refuse(self):
        typo, missing = self.shipped(), self.shipped()
        typo["endpointing"]["min_speach_ms"] = 299
        del missing["person"]["name"]
        for own in (typo, missing):
            with self.assertRaises(loader.SsotError):
                self.load(own)


if __name__ == "__main__":
    unittest.main()
