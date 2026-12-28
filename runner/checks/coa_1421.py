"""COA-1421: a logged commitment is filed once and closes only with proof.

What this is: the acceptance check for COA-1421, commitments.
Why it exists: a commitment is filed once and closes only with proof.
Benefits: the worker that builds a ticket cannot edit its own exam.
How to use it: the runner runs it; its command is in runner/settings.json.
One next step: read runner/README.md.
"""
import json
import unittest

from common import Case


class Ledger(Case):
    """The ledger through its commands."""

    def ledger(self, *words, code=0):
        """Run the ledger on this test's folder."""
        return self.tool("flow/commitment_ledger.py", "--answers-dir", self.answers,
                         *words, code=code)

    def test_file_dedupe_and_close(self):
        """Log, extract again, then try to close without and with a receipt."""
        marker = self.config["commitments"]["action_marker"]
        self.log_first(f"words\n{marker} call the dentist\n{marker} buy a lamp")
        again = self.ledger("extract", "--date", self.today, "--key", "pain_tolerate")
        self.assertEqual(again["added"], [])
        self.assertEqual(again["already_filed"], 2)
        proposed = self.ledger("propose", "--date", self.today, "--key",
                               "pain_tolerate", "--text", "water the plants")
        self.assertIn("water the plants", proposed["ask"])
        wrong = self.say("{}")
        item = self.ledger("assent", "--candidate-id", proposed["candidate"]["id"],
                           "--decision", "no")
        self.assertTrue(item["ok"])
        import store
        with store.connect(self.answers) as conn:
            rows = conn.execute("SELECT id, text, state FROM commitments").fetchall()
        self.assertEqual({row["text"] for row in rows},
                         {"call the dentist", "buy a lamp"})
        name = rows[0]["id"]
        self.assertIn("Fix:", self.ledger("close", "--item-id", name,
                                          "--receipt-file", wrong, code=1))
        good = self.say(json.dumps({"source": "owner", "confirmed_by": "Alex",
                                    "confirmed_at": "2026-12-27T12:00:00-05:00",
                                    "item_id": name}))
        self.ledger("close", "--item-id", name, "--receipt-file", good)


if __name__ == "__main__":
    unittest.main()
