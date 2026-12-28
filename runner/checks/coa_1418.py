"""COA-1418: drifted words are never spoken.

What this is: the acceptance check for COA-1418, spoken words match the question.
Why it exists: drifted words must never be spoken.
Benefits: the worker that builds a ticket cannot edit its own exam.
How to use it: the runner runs it; its command is in runner/settings.json.
One next step: read runner/README.md.
"""
import unittest

from common import Case
import registry
import voice_adapter as va


class Echo(Case):
    """The exact question wins over any other wording."""

    def test_drift_is_repaired_before_speech(self):
        """Both commands that carry speech hold the exact question."""
        reg = registry.load_registry()
        envelope = va._synthetic_envelope(reg, "pain_tolerate")
        exact = envelope["next_action"]["question"]
        adapter = va.VoiceAdapter(registry=reg)
        out = adapter.handle_event({"type": "turn", "envelope": envelope,
                                    "spoken_text": "So, what bugs you?"})
        first = [c for c in out["commands"] if c["type"] == "start_generation"][0]
        self.assertIn(exact, first["text"])
        self.assertTrue(first["repaired"])
        out = adapter.handle_event({
            "type": "generation_complete", "generation_id": first["generation_id"],
            "spoken_text": "Tell me what is wrong"})
        play = [c for c in out["commands"] if c["type"] == "play"][0]
        self.assertEqual(play["text"], first["text"])
        self.assertTrue(play["mismatch"])


if __name__ == "__main__":
    unittest.main()
