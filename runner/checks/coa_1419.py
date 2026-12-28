"""COA-1419: the wait fits the turn, and a shorter wait is refused.

What this is: the acceptance check for COA-1419, the wait fits the turn.
Why it exists: a shorter wait would cut the person off.
Benefits: the worker that builds a ticket cannot edit its own exam.
How to use it: the runner runs it; its command is in runner/settings.json.
One next step: read runner/README.md.
"""
import unittest

from common import Case, loader
import registry
import voice_adapter as va


class Waits(Case):
    """Expected waits are worked out here from the SSOT."""

    def test_table(self):
        """Every kind of turn, on a full day and on a low one."""
        rules = loader.load_config().endpointing
        adapter = va.VoiceAdapter(registry=registry.load_registry())
        factor = {"check_in": 1, "repair": 1, "assent": rules.assent_multiplier,
                  "reflection": rules.reflection_multiplier}
        for kind, times in factor.items():
            for mode in ("FULL", "LIGHT", "MINIMUM"):
                for extra in (False, True):
                    want = rules.base_ms * times
                    if mode != "FULL":
                        want *= rules.low_capacity_multiplier
                    want += rules.dysfluency_extension_ms if extra else 0
                    want = min(max(round(want), rules.min_ms), rules.max_ms)
                    self.assertEqual(
                        adapter.endpoint_threshold_ms(kind, mode, extra), want,
                        (kind, mode, extra))
            self.assertEqual(adapter.endpoint_threshold_ms(kind, "REST"), rules.max_ms)

    def test_shorter_host_value_is_refused(self):
        """A host may lengthen the wait, never shorten it."""
        reg, base = registry.load_registry(), loader.load_config().endpointing.base_ms
        with self.assertRaises(va.VoiceAdapterError):
            va.VoiceAdapter(registry=reg, endpoint_silence_ms=base - 1)
        va.VoiceAdapter(registry=reg, endpoint_silence_ms=base + 1)


if __name__ == "__main__":
    unittest.main()
