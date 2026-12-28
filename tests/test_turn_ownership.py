"""Acceptance tests for COA-1418 spoken echo repair and turn ownership.

They prove:
  - spoken text that drifts from an envelope is replaced by the exact
    registry wording in both start_generation and play commands;
  - matching text passes unchanged and None counts as a match;
  - every runner mode emits dialogue_state and turn_envelope.next_action
    carrying the exact registry question in the same payload.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import dialogue_state  # noqa: E402
import registry as registry_mod  # noqa: E402
import voice_adapter as va  # noqa: E402
from ssot import loader  # noqa: E402


def write_config(tmp, answers_dir):
    config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
    config["timezone"] = "Europe/London"
    config["timezone_label"] = "GMT"
    config["paths"]["answers_dir"] = str(answers_dir)
    path = Path(tmp) / loader.LOCAL_CONFIG_NAME
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return path


def runner_env(tmp, answers_dir, config_path):
    env = dict(os.environ)
    env["HOME"] = str(Path(tmp) / "fake-home")
    env["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(answers_dir)
    env["GET_WHAT_YOU_WANT_CONFIG"] = str(config_path)
    return env


def run_runner(env, *args):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "flow_runner.py"), *args],
        env=env, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


class EchoTests(unittest.TestCase):
    def setUp(self):
        self.registry = registry_mod.load_registry(ROOT)
        self.envelope = va._synthetic_envelope(self.registry, "pain_tolerate")
        self.exact = self.envelope["next_action"]["question"]
        self.drifted = "So, what bugs you?"

    def test_matching_text_passes_unchanged(self):
        echo = va.check_spoken_echo(self.envelope, self.exact)
        self.assertTrue(echo["ok"])
        self.assertEqual(echo["text"], self.exact)
        self.assertFalse(echo["repaired"])
        self.assertIsNone(echo["mismatch"])

    def test_none_counts_as_a_match(self):
        echo = va.check_spoken_echo(self.envelope, None)
        self.assertTrue(echo["ok"])
        self.assertEqual(echo["text"], self.exact)
        self.assertFalse(echo["repaired"])
        self.assertIsNone(echo["mismatch"])

    def test_reworded_question_is_repaired_with_mismatch_record(self):
        echo = va.check_spoken_echo(self.envelope, self.drifted)
        self.assertFalse(echo["ok"])
        self.assertEqual(echo["text"], self.exact)
        self.assertTrue(echo["repaired"])
        self.assertNotEqual(echo["mismatch"]["expected_sha256"],
                            echo["mismatch"]["spoken_sha256"])
        self.assertEqual(echo["mismatch"]["spoken_text"], self.drifted)

    def test_adapter_repairs_drifted_turn_and_generation_complete(self):
        adapter = va.VoiceAdapter(registry=self.registry)
        turn = adapter.handle_event({
            "type": "turn",
            "envelope": self.envelope,
            "spoken_text": self.drifted,
        })
        start = [c for c in turn["commands"]
                 if c["type"] == "start_generation"][0]
        self.assertEqual(start["text"], self.exact)
        self.assertTrue(start["repaired"])
        self.assertIsNotNone(start["mismatch"])
        for command in turn["commands"]:
            if "text" in command:
                self.assertNotEqual(command["text"], self.drifted)

        complete = adapter.handle_event({
            "type": "generation_complete",
            "generation_id": start["generation_id"],
            "spoken_text": self.drifted,
        })
        play = [c for c in complete["commands"] if c["type"] == "play"][0]
        self.assertEqual(play["text"], self.exact)
        self.assertTrue(play["repaired"])
        self.assertIsNotNone(play["mismatch"])
        for command in complete["commands"]:
            if "text" in command:
                self.assertNotEqual(command["text"], self.drifted)


class ContextTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self.answers_dir = self.tmp / "answers"
        self.answers_dir.mkdir()
        self.config_path = write_config(self.tmp, self.answers_dir)
        self.env = runner_env(self.tmp, self.answers_dir, self.config_path)
        self.registry = registry_mod.load_registry(ROOT)
        self.canonical = dialogue_state.canonical_question_map(self.registry)

    def tearDown(self):
        self._td.cleanup()

    def assert_turn_context(self, payload):
        self.assertIn("dialogue_state", payload)
        envelope = payload["turn_envelope"]
        action = envelope["next_action"]
        self.assertIn("type", action)
        if action["type"] in ("ask", "log"):
            info = self.canonical[action["key"]]
            self.assertEqual(action["id"], info["id"])
            self.assertEqual(action["key"], info["key"])
            self.assertEqual(action["question"], info["question"])

    def answer_file(self, name, text):
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_every_runner_mode_carries_next_action_context(self):
        ctx = self.assert_turn_context

        ctx(run_runner(self.env, "--date", "2026-12-27", "--next"))
        ctx(run_runner(self.env, "--date", "2026-12-27", "--status"))
        ctx(run_runner(self.env, "--date", "2026-12-27", "--nudge"))
        ctx(run_runner(
            self.env, "--date", "2026-12-27", "--log", "pain_tolerate",
            "--actual-at", "07:40",
            "--answer-file", str(self.answer_file("m01.txt", "synthetic answer")),
        ))
        partial = run_runner(
            self.env, "--date", "2026-12-27", "--partial", "pain_complaints",
            "--slot", "complaints", "--actual-at", "08:00",
            "--answer-file", str(self.answer_file("frag.txt", "synthetic slot")),
        )
        ctx(partial)
        then_current_key = partial["turn_envelope"]["next_action"]["key"]
        ctx(run_runner(
            self.env, "--date", "2026-12-27", "--skip", then_current_key,
        ))


if __name__ == "__main__":
    unittest.main()
