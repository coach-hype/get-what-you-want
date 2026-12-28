"""COA-1424: one block at a time, crisis first, a small skill, no pushing.

What this is: the acceptance check for COA-1424, the low-energy playbook and skill.
Why it exists: one block at a time, crisis first, no pushing.
Benefits: the worker that builds a ticket cannot edit its own exam.
How to use it: the runner runs it; its command is in runner/settings.json.
One next step: read runner/README.md.
"""
import hashlib
import unittest

from common import Case, ROOT

PLAYBOOK_BYTES = 30792
PLAYBOOK_SHA256 = "8a5e45bb8d90b8603fec435bd47e00bad5f19195ffdcdf030dc745f41d9dd774"


class Playbook(Case):
    """Playbook, capacity and skill size."""

    def test_text_is_word_for_word(self):
        """The reference ends with the owner's text, byte for byte."""
        data = (ROOT / "references" / "low-dopamine-playbook.md").read_bytes()
        self.assertEqual(hashlib.sha256(data[-PLAYBOOK_BYTES:]).hexdigest(),
                         PLAYBOOK_SHA256)

    def test_crisis_wins(self):
        """A crisis phrase returns the protocol and no offer."""
        book = self.config["playbook"]
        out = self.tool("flow/playbook.py", "block", "--state", "overwhelmed",
                        "--text-file", self.say(f"I {book['crisis_phrases'][0]}"))
        self.assertEqual(out["say"], book["crisis_protocol"])
        self.assertNotIn("interventions", out)

    def test_one_state_only(self):
        """The output of one state names no other state's block."""
        for state in self.config["playbook"]["states"]:
            out = self.tool("flow/playbook.py", "block", "--state", state["state_id"])
            self.assertEqual(out["state"]["state_id"], state["state_id"])
            self.assertNotIn("states", out)

    def test_mode_needs_a_yes(self):
        """The mode changes only with a yes; REST only when the person asks."""
        def mode(*words, code=0):
            return self.tool("flow/capacity.py", "--answers-dir", self.answers,
                             *words, code=code)
        self.assertIn("Fix:", mode("set", "--mode", "LIGHT", "--confirmed", "no", code=1))
        self.assertIn("Fix:", mode("set", "--mode", "REST", "--confirmed", "yes", code=1))
        mode("set", "--mode", "LIGHT", "--confirmed", "yes")
        self.assertIn("LIGHT", str(mode("current")))

    def test_skill_size(self):
        """The always-loaded files fit the budget."""
        skill = self.config["skill"]
        size = sum((ROOT / name).stat().st_size for name in skill["live_files"])
        self.assertLessEqual(size, skill["live_budget_bytes"])


if __name__ == "__main__":
    unittest.main()
