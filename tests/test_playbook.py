"""Tests for the low-dopamine playbook (COA-1424)."""
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import playbook  # noqa: E402
from ssot import loader  # noqa: E402
from tests.test_store import StoreCase  # noqa: E402

REFERENCE = ROOT / "references" / "low-dopamine-playbook.md"
PLAYBOOK_BODY_SHA256 = (
    "8a5e45bb8d90b8603fec435bd47e00bad5f19195ffdcdf030dc745f41d9dd774"
)


class PlaybookTests(StoreCase):
    def test_config_loads(self):
        config = loader.load_config()
        self.assertEqual(len(config.playbook.states), 7)
        self.assertTrue(config.playbook.interventions)

    def test_reference_ends_with_owner_text(self):
        data = REFERENCE.read_bytes()
        marker = b"\n---\n"
        self.assertIn(marker, data)
        after = data.split(marker, 1)[1]
        self.assertEqual(hashlib.sha256(after).hexdigest(), PLAYBOOK_BODY_SHA256)

    def test_each_state_shows_only_its_block(self):
        states = self.config["playbook"]["states"]
        for state in states:
            out = playbook.block(state["state_id"])
            self.assertEqual(out["kind"], "state")
            self.assertEqual(out["state"], state)
            self.assertNotIn("states", out)

    def test_low_mode_puts_rest_and_shrinking_first(self):
        book = self.config["playbook"]
        state_id = book["states"][0]["state_id"]
        first = book["low_capacity_first"]
        for mode in ("LIGHT", "MINIMUM"):
            out = playbook.block(state_id, mode=mode)
            shown = [item["id"] for item in out["interventions"]]
            self.assertEqual(shown[:len(first)], first)

    def test_overwhelm_gets_three_offers_and_the_rule_of_three(self):
        book = self.config["playbook"]
        state_id = book["offering"]["overwhelm_state"]
        out = playbook.block(state_id)
        self.assertEqual(out["offer_count"], book["offering"]["overwhelm_count"])
        self.assertEqual(out["rule_of_three"], book["offering"]["rule_of_three"])
        self.assertEqual(len(out["rule_of_three"]), out["offer_count"])

    def test_no_offer_contains_a_screen_only_phrase(self):
        book = self.config["playbook"]
        for state in book["states"]:
            out = playbook.block(state["state_id"])
            for intervention in out["interventions"]:
                for offer in intervention["example_spoken_offers"]:
                    for phrase in book["screen_only_phrases"]:
                        self.assertNotIn(phrase, offer)

    def test_crisis_phrases_return_only_the_crisis_text(self):
        book = self.config["playbook"]
        state_id = book["offering"]["overwhelm_state"]
        for phrase in book["crisis_phrases"][:3]:
            out = playbook.block(state_id, text=f"Sometimes {phrase}.")
            self.assertEqual(out["kind"], "crisis")
            self.assertEqual(out["say"], book["crisis_protocol"])
            self.assertNotIn("state", out)
            self.assertNotIn("interventions", out)
            self.assertNotIn("offer_count", out)

    def test_check_passes(self):
        proc = self.run_tool("flow/playbook.py", "check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertTrue(out["ok"])
        self.assertEqual(out["violations"], [])

    def test_banned_word_in_decline_fails_with_path_and_replacement(self):
        book = self.config["playbook"]
        group = book["banned_language"][0]
        phrase = group["phrases"][0]
        replacement = group["replacements"][0]
        book["decline_reply"] = f"{phrase} {book['decline_reply']}"
        self.save_config()
        proc = self.run_tool("flow/playbook.py", "check")
        self.assertEqual(proc.returncode, 1)
        output = proc.stdout + proc.stderr
        path = next(p for p in book["framework_spoken_paths"]
                    if p.split(".")[-1] == "decline_reply")
        self.assertIn(path, output)
        self.assertIn(phrase, output)
        self.assertIn(replacement, output)

    def test_changed_state_name_changes_output(self):
        book = self.config["playbook"]
        state = book["states"][0]
        state_id = state["state_id"]
        before = playbook.block(state_id)["state"]["state_name"]
        state["state_name"] = "Renamed Test State"
        self.save_config()
        loader.clear_cache()
        after = playbook.block(state_id)["state"]["state_name"]
        self.assertNotEqual(before, after)
        self.assertEqual(after, "Renamed Test State")

    def test_unknown_state_is_refused_with_valid_ids(self):
        ids = [state["state_id"] for state in self.config["playbook"]["states"]]
        with self.assertRaises(playbook.PlaybookError) as caught:
            playbook.block("not_a_real_state")
        text = str(caught.exception)
        for state_id in ids:
            self.assertIn(state_id, text)


if __name__ == "__main__":
    unittest.main()
