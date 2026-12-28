"""COA-1420: framework words are marked, and the session check is honest."""
import unittest

from common import Case


class Marks(Case):
    """The mark, the pause wording and the session check."""

    def test_mark_and_session_check(self):
        """One logged answer: marked turn, and every other question missing."""
        words = self.config["wording"]
        out = self.log_first("a made-up answer")
        self.assertEqual(out["turn_envelope"]["provenance"], words["provenance"])
        stderr = self.tool("conformance.py", "--answers-dir", self.answers,
                           "--date", self.today, code=1)
        self.assertNotIn("pain_tolerate", stderr)
        self.assertIn("pain_complaints", stderr)
        self.assertEqual(stderr.count("Fix:"), 1)

    def test_a_changed_mark_is_followed(self):
        """The mark comes from the SSOT."""
        self.config["wording"]["provenance"] = "changed-mark"
        out = self.tool("flow_runner.py", "--date", self.today, "--next")
        self.assertEqual(out["turn_envelope"]["provenance"], "changed-mark")


if __name__ == "__main__":
    unittest.main()
