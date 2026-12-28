"""COA-1422: the three approved texts are public, word for word.

What this is: the acceptance check for COA-1422, the approved public texts.
Why it exists: they must be public word for word.
Benefits: the worker that builds a ticket cannot edit its own exam.
How to use it: the runner runs it; its command is in runner/settings.json.
One next step: read runner/README.md.
"""
import hashlib
import unittest

from common import ROOT, Case

APPROVED = {
    "technical_statement": "bed3fba83edde93c1be876220de432ef8916ee8fa63d2542add3a9efc0ac9d24",
    "plain_statement": "c65a1b1f5e361c5c68638a16e5b177ac97d9a65bb0b11c8f327409cbcf208174",
    "origin_hook": "4c478c06bfa89a4946fef82f6b2595849ddc9e78cf2d1aa4e9f1e0c4d103e426",
}


class Approved(Case):
    """Hashes of the texts the owner approved."""

    def test_word_for_word(self):
        """The SSOT holds the approved text and the README shows it."""
        readme = (ROOT / "README.md").read_text("utf-8")
        for name, digest in APPROVED.items():
            text = self.config["launch"][name]
            self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), digest, name)
            self.assertIn(text, readme, name)


if __name__ == "__main__":
    unittest.main()
