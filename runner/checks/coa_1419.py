"""COA-1419: the open question holds and native host settings end a turn.

What this is: the acceptance check for COA-1419 after custom voice endpointing
was removed.
Why it exists: a custom pause value must not return, and silence frames must
not cut a person off.
Benefits: the worker that builds a ticket cannot edit its own exam.
How to use it: the runner runs it; its command is in runner/settings.json.
One next step: read runner/README.md.
"""
import unittest

from common import Case, loader
import registry
import voice_adapter as va


class NativeTurnEnd(Case):
    """No custom pause is computed or enforced; speech_stop ends the turn."""

    def test_no_custom_endpointing_config_or_api(self):
        """Endpointing config and wait APIs stay gone."""
        self.assertEqual(set(loader.load_config().model_dump()["endpointing"]), {"min_speech_ms"})
        adapter = va.VoiceAdapter(registry=registry.load_registry())
        self.assertFalse(hasattr(adapter, "endpoint_threshold_ms"))
        self.assertFalse(hasattr(adapter, "endpoint_silence_ms"))
        with self.assertRaises(TypeError):
            va.VoiceAdapter(
                registry=registry.load_registry(), endpoint_silence_ms=1000
            )

    def test_host_speech_stop_ends_turn(self):
        """Silence frames never close a turn; explicit speech_stop does."""
        reg = registry.load_registry()
        adapter = va.VoiceAdapter(registry=reg)
        envelope = va._synthetic_envelope(reg, "pain_tolerate")
        adapter.handle_event({"type": "turn", "envelope": envelope})
        adapter.handle_event(
            {"type": "speech_start", "duration_ms": adapter.min_speech_ms}
        )
        for _ in range(500):
            result = adapter.handle_event(
                {"type": "audio_frame", "speech": False, "duration_ms": 20}
            )
            self.assertEqual(result["commands"], [])
        stopped = adapter.handle_event({"type": "speech_stop"})
        self.assertEqual([c["type"] for c in stopped["commands"]], ["endpoint"])
        self.assertNotIn("endpoint_silence_ms", stopped["commands"][0])


if __name__ == "__main__":
    unittest.main()
