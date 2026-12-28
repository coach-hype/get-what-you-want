"""Acceptance tests for COA-1408 turn envelope and composer.

All temporary answers live in fresh synthetic temp directories under a fake
HOME; tests never read the live answers directory. They prove:
  - every turn outcome (next, status, log, partial, skip, nudge variants)
    carries an acknowledgement, progress, and exactly one next action;
  - emitted question wording is compared byte-for-byte against ssot/registry.json
    for all 30 questions and the composer fails closed on wording drift;
  - existing runner output fields remain present and unchanged;
  - the setup mirror embeds flow/dialogue_state.py byte-exact.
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


def registry_questions():
    registry = registry_mod.load_registry(ROOT)
    return registry, dialogue_state.canonical_question_map(registry)


class RegistryWordingTests(unittest.TestCase):
    def test_registry_wording_report_covers_all_30_exact_questions(self):
        registry, canonical = registry_questions()
        report = dialogue_state.registry_wording_report(registry)
        self.assertTrue(report["ok"])
        self.assertTrue(report["exact_registry_match"])
        self.assertEqual(report["question_count"], 30)
        self.assertEqual(set(report["bindings"]), set(canonical))
        for key, info in canonical.items():
            binding = report["bindings"][key]
            self.assertEqual(binding["id"], info["id"])
            self.assertEqual(binding["phase"], info["phase"])
            self.assertEqual(
                binding["question_sha256"],
                dialogue_state.question_sha256(registry, key),
            )

    def test_question_actions_use_exact_registry_wording_for_every_question(self):
        registry, canonical = registry_questions()
        for key, info in canonical.items():
            ask = dialogue_state.question_action(registry, key)
            log = dialogue_state.question_action(
                registry, key, action_type="log"
            )
            self.assertEqual(ask["question"], info["question"])
            self.assertEqual(log["question"], info["question"])
            self.assertEqual(ask["id"], info["id"])
            self.assertEqual(log["id"], info["id"])
            self.assertEqual(ask["type"], "ask")
            self.assertEqual(log["type"], "log")
            self.assertEqual(
                dialogue_state.verify_exact_question(
                    key, info["question"], registry
                ),
                info["question"],
            )

    def test_composer_fails_closed_on_question_wording_drift(self):
        registry, canonical = registry_questions()
        key = "pain_tolerate"
        expected = canonical[key]["question"]
        with self.assertRaises(dialogue_state.DialogueStateError):
            dialogue_state.verify_exact_question(
                key, expected.rstrip("?") + "??", registry
            )
        drifted = json.loads(json.dumps(registry))
        drifted["phases"][0]["questions"][0]["question"] = "invented wording"
        with self.assertRaises(dialogue_state.DialogueStateError):
            dialogue_state.build_dialogue_state(
                date="2026-12-27",
                timezone="Europe/London",
                questions_version=registry.get("version"),
                phases=registry["phases"],
                done={},
                next_info={
                    "next_id": "M01", "next_key": key,
                    "next_question": expected,
                    "phase": "morning_excavation",
                    "phase_label": "Morning excavation",
                    "scheduled": "first thing GMT",
                },
                registry=drifted,
            )
        state = dialogue_state.build_dialogue_state(
            date="2026-12-27",
            timezone="Europe/London",
            questions_version=registry.get("version"),
            phases=registry["phases"],
            done={},
            next_info={
                "next_id": "M01", "next_key": key,
                "next_question": expected,
                "phase": "morning_excavation",
                "phase_label": "Morning excavation",
                "scheduled": "first thing GMT",
            },
            registry=registry,
        )
        bad_action = dialogue_state.question_action(registry, key)
        bad_action["question"] = "invented wording"
        with self.assertRaises(dialogue_state.DialogueStateError):
            dialogue_state.compose_turn_envelope(
                turn="next",
                outcome="question_ready",
                dialogue_state=state,
                acknowledgement=dialogue_state.make_acknowledgement(
                    "question_presented", "Next question ready."
                ),
                next_action=bad_action,
                registry=registry,
            )


class TurnEnvelopeUnitTests(unittest.TestCase):
    def _state(self):
        registry, _ = registry_questions()
        return registry, dialogue_state.build_dialogue_state(
            date="2026-12-27",
            timezone="Europe/London",
            questions_version=registry.get("version"),
            phases=registry["phases"],
            done={},
            next_info={
                "next_id": "M01",
                "next_key": "pain_tolerate",
                "next_question": registry["phases"][0]["questions"][0]["question"],
                "phase": "morning_excavation",
                "phase_label": "Morning excavation",
                "scheduled": "first thing GMT",
            },
            counts=registry_mod.derive_counts(registry),
            registry=registry,
        )

    def test_envelope_requires_acknowledgement_progress_and_one_next_action(self):
        registry, state = self._state()
        envelope = dialogue_state.compose_turn_envelope(
            turn="next",
            outcome="question_ready",
            dialogue_state=state,
            acknowledgement=dialogue_state.make_acknowledgement(
                "question_presented", "Next question ready: M01 pain_tolerate."
            ),
            registry=registry,
        )
        self.assertTrue(
            dialogue_state.validate_turn_envelope(envelope, registry=registry)
        )
        self.assertEqual(envelope["progress"]["completed_questions"], 0)
        self.assertEqual(envelope["progress"]["remaining_questions"], 30)
        self.assertEqual(envelope["progress"]["total_questions"], 30)
        self.assertEqual(envelope["next_action"]["type"], "ask")
        self.assertEqual(envelope["next_action"]["key"], "pain_tolerate")
        self.assertEqual(envelope["dialogue_state"], state)

        for field in ("acknowledgement", "progress", "next_action"):
            broken = dict(envelope)
            broken.pop(field)
            with self.assertRaises(dialogue_state.DialogueStateError):
                dialogue_state.validate_turn_envelope(broken, registry=registry)

        broken_action = dict(envelope)
        broken_action["next_action"] = [envelope["next_action"]]
        with self.assertRaises(dialogue_state.DialogueStateError):
            dialogue_state.validate_turn_envelope(broken_action, registry=registry)

        broken_progress = dict(envelope)
        broken_progress["progress"] = dict(
            envelope["progress"], remaining_questions=29
        )
        with self.assertRaises(dialogue_state.DialogueStateError):
            dialogue_state.validate_turn_envelope(broken_progress, registry=registry)

    def test_phase_complete_state_yields_one_phase_complete_action(self):
        registry, _ = registry_questions()
        morning_keys = [
            q["key"] for q in registry["phases"][0]["questions"]
        ]
        done = {key: {"skipped": False} for key in morning_keys}
        state = dialogue_state.build_dialogue_state(
            date="2026-12-27",
            timezone="Europe/London",
            questions_version=registry.get("version"),
            phases=registry["phases"],
            done=done,
            next_info={"next_id": None, "next_key": None, "next_question": None},
            phase_scope="morning_excavation",
            registry=registry,
        )
        self.assertFalse(state["day_complete"])
        self.assertEqual(state["completed_questions"], 13)
        self.assertEqual(state["remaining_questions"], 17)
        action = dialogue_state.next_action_from_state(state, registry=registry)
        self.assertEqual(action["type"], "phase_complete")
        self.assertEqual(action["phase"], "morning_excavation")


class RunnerTurnOutcomeTests(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self.answers_dir = self.tmp / "answers"
        self.answers_dir.mkdir()
        self.config_path = write_config(self.tmp, self.answers_dir)
        self.env = runner_env(self.tmp, self.answers_dir, self.config_path)
        self.registry, self.canonical = registry_questions()

    def tearDown(self):
        self._td.cleanup()

    def assert_envelope_valid(self, payload, *, turn=None, outcome=None):
        self.assertIn("dialogue_state", payload)
        self.assertIn("turn_envelope", payload)
        envelope = payload["turn_envelope"]
        if turn is not None:
            self.assertEqual(envelope["turn"], turn)
        if outcome is not None:
            self.assertEqual(envelope["outcome"], outcome)
        self.assertTrue(
            dialogue_state.validate_turn_envelope(envelope, registry=self.registry)
        )
        self.assertIsInstance(envelope["next_action"], dict)
        self.assertNotIsInstance(envelope["next_action"], list)
        self.assertEqual(envelope["dialogue_state"], payload["dialogue_state"])
        action = envelope["next_action"]
        if action["type"] in ("ask", "log"):
            info = self.canonical[action["key"]]
            self.assertEqual(action["question"], info["question"])
            self.assertEqual(action["id"], info["id"])
        progress = envelope["progress"]
        state = payload["dialogue_state"]
        self.assertEqual(progress["completed_questions"], state["completed_questions"])
        self.assertEqual(progress["remaining_questions"], state["remaining_questions"])
        self.assertEqual(
            progress["completed_questions"] + progress["remaining_questions"],
            progress["total_questions"],
        )
        return envelope

    def test_next_and_status_carry_envelopes_and_legacy_fields(self):
        payload = run_runner(self.env, "--date", "2026-12-27", "--next")
        for field in (
            "date", "phase", "phase_label", "next_id", "next_key",
            "scheduled", "next_question",
        ):
            self.assertIn(field, payload)
        envelope = self.assert_envelope_valid(
            payload, turn="next", outcome="question_ready"
        )
        self.assertEqual(payload["next_key"], "pain_tolerate")
        self.assertEqual(
            envelope["next_action"]["question"],
            self.canonical["pain_tolerate"]["question"],
        )
        self.assertEqual(envelope["next_action"]["type"], "ask")
        self.assertEqual(envelope["acknowledgement"]["code"], "question_presented")
        self.assertFalse(envelope["progress"]["day_complete"])

        status = run_runner(self.env, "--date", "2026-12-27", "--status")
        for field in (
            "date", "timezone", "questions_version", "counts", "phases",
            "partials", "warnings", "next",
        ):
            self.assertIn(field, status)
        status_envelope = self.assert_envelope_valid(
            status, turn="status", outcome="status_reported"
        )
        self.assertEqual(
            status_envelope["next_action"]["question"],
            self.canonical["pain_tolerate"]["question"],
        )

    def test_log_outcome_acknowledges_reports_progress_and_asks_next(self):
        answer_file = self.tmp / "answer.txt"
        answer_file.write_text("  synthetic answer  \n", encoding="utf-8")
        receipt = run_runner(
            self.env, "--date", "2026-12-27", "--log", "pain_tolerate",
            "--actual-at", "07:40", "--answer-file", str(answer_file),
        )
        for field in (
            "logged", "phase", "date", "scheduled", "actual_et", "actual_at",
            "timezone", "file", "file_sha256", "answer_sha256", "slots",
            "next_in_phase", "warnings",
        ):
            self.assertIn(field, receipt)
        envelope = self.assert_envelope_valid(
            receipt, turn="log", outcome="answer_logged"
        )
        self.assertEqual(envelope["acknowledgement"]["code"], "answer_logged")
        self.assertEqual(envelope["progress"]["completed_questions"], 1)
        self.assertEqual(envelope["progress"]["answered_questions"], 1)
        self.assertEqual(envelope["progress"]["remaining_questions"], 29)
        self.assertEqual(envelope["next_action"]["type"], "ask")
        self.assertEqual(envelope["next_action"]["key"], "pain_complaints")
        self.assertEqual(
            envelope["next_action"]["question"],
            self.canonical["pain_complaints"]["question"],
        )
        self.assertEqual(
            envelope["next_action"]["question"],
            receipt["next_in_phase"]["next_question"],
        )

    def test_partial_outcomes_ask_remaining_then_log_complete_slots(self):
        first_answer = self.tmp / "m01.txt"
        first_answer.write_text("synthetic pain tolerate answer", encoding="utf-8")
        run_runner(
            self.env, "--date", "2026-12-27", "--log", "pain_tolerate",
            "--actual-at", "07:40", "--answer-file", str(first_answer),
        )
        fragments = [
            ("complaints", "synthetic complaint alpha"),
            ("complaints", "synthetic complaint beta"),
            ("complaints", "synthetic complaint gamma"),
            ("unchanged", "synthetic unchanged detail"),
        ]
        for idx, (slot, text) in enumerate(fragments):
            frag = self.tmp / f"frag-{idx}.txt"
            frag.write_text(text, encoding="utf-8")
            receipt = run_runner(
                self.env, "--date", "2026-12-27", "--partial", "pain_complaints",
                "--slot", slot, "--actual-at", f"08:0{idx}",
                "--answer-file", str(frag),
            )
            for field in (
                "partial_logged", "phase", "date", "actual_et", "actual_at",
                "timezone", "file", "file_sha256", "fragment_sha256",
                "slot_progress", "question_still_open", "warnings", "next_step",
            ):
                self.assertIn(field, receipt)
            envelope = self.assert_envelope_valid(
                receipt, turn="partial", outcome="partial_logged"
            )
            self.assertEqual(envelope["acknowledgement"]["code"], "partial_logged")
            self.assertEqual(envelope["progress"]["completed_questions"], 1)
            self.assertEqual(envelope["progress"]["remaining_questions"], 29)
            self.assertIn("slot_progress", envelope["progress"])
            self.assertEqual(envelope["next_action"]["key"], "pain_complaints")
            self.assertEqual(
                envelope["next_action"]["question"],
                self.canonical["pain_complaints"]["question"],
            )
            if idx < 3:
                self.assertEqual(envelope["next_action"]["type"], "ask")
                self.assertTrue(envelope["next_action"]["ask_for"])
                self.assertTrue(receipt["question_still_open"])
            else:
                self.assertEqual(envelope["next_action"]["type"], "log")
                self.assertEqual(
                    envelope["next_action"]["instruction"],
                    "--log pain_complaints to complete",
                )
                self.assertFalse(receipt["question_still_open"])

        receipt = run_runner(
            self.env, "--date", "2026-12-27", "--log", "pain_complaints",
            "--actual-at", "08:10",
        )
        envelope = self.assert_envelope_valid(
            receipt, turn="log", outcome="answer_logged"
        )
        self.assertEqual(envelope["progress"]["completed_questions"], 2)
        self.assertEqual(envelope["progress"]["remaining_questions"], 28)
        self.assertEqual(envelope["next_action"]["key"], "pain_behavior")
        self.assertEqual(
            envelope["next_action"]["question"],
            self.canonical["pain_behavior"]["question"],
        )

    def test_nudge_sent_already_sent_and_day_complete_outcomes(self):
        sent = run_runner(self.env, "--date", "2026-12-27", "--nudge")
        for field in ("nudge", "date", "next_id", "next_key", "actual_et",
                      "actual_at", "timezone", "next_question", "slot_progress"):
            self.assertIn(field, sent)
        envelope = self.assert_envelope_valid(
            sent, turn="nudge", outcome="nudge_sent"
        )
        self.assertEqual(envelope["next_action"]["type"], "ask")
        self.assertEqual(
            envelope["next_action"]["question"],
            self.canonical["pain_tolerate"]["question"],
        )
        again = run_runner(self.env, "--date", "2026-12-27", "--nudge")
        self.assertEqual(again["nudge"], "already_sent")
        again_envelope = self.assert_envelope_valid(
            again, turn="nudge", outcome="nudge_already_sent"
        )
        self.assertEqual(again_envelope["next_action"]["type"], "ask")
        self.assertEqual(again_envelope["next_action"]["key"], "pain_tolerate")

    def test_all_30_questions_emitted_exactly_through_skip_turns(self):
        ordered = [
            q for phase in self.registry["phases"] for q in phase["questions"]
        ]
        phase_by_key = {
            q["key"]: phase["phase"]
            for phase in self.registry["phases"]
            for q in phase["questions"]
        }
        first = run_runner(self.env, "--date", "2026-12-27", "--next")
        self.assertEqual(
            first["turn_envelope"]["next_action"]["question"],
            ordered[0]["question"],
        )
        for index, question in enumerate(ordered):
            receipt = run_runner(
                self.env, "--date", "2026-12-27", "--skip", question["key"]
            )
            self.assertIn("skipped", receipt)
            self.assertIn("next_in_phase", receipt)
            envelope = self.assert_envelope_valid(
                receipt, turn="skip", outcome="question_skipped"
            )
            self.assertEqual(
                envelope["progress"]["completed_questions"], index + 1
            )
            self.assertEqual(
                envelope["progress"]["skipped_questions"], index + 1
            )
            self.assertEqual(envelope["progress"]["answered_questions"], 0)
            if index + 1 < len(ordered):
                next_question = ordered[index + 1]
                self.assertEqual(envelope["next_action"]["type"], "ask")
                self.assertEqual(envelope["next_action"]["key"], next_question["key"])
                self.assertEqual(
                    envelope["next_action"]["question"], next_question["question"]
                )
                expected_in_phase = (
                    next_question["key"]
                    if phase_by_key[question["key"]]
                    == phase_by_key[next_question["key"]]
                    else None
                )
                self.assertEqual(
                    receipt["next_in_phase"]["next_key"], expected_in_phase
                )
            else:
                self.assertEqual(envelope["next_action"]["type"], "complete")
                self.assertTrue(envelope["progress"]["day_complete"])
                self.assertIsNone(receipt["next_in_phase"]["next_key"])

        after = run_runner(self.env, "--date", "2026-12-27", "--next")
        after_envelope = self.assert_envelope_valid(
            after, turn="next", outcome="day_complete"
        )
        self.assertEqual(after_envelope["next_action"]["type"], "complete")
        self.assertEqual(after_envelope["progress"]["completed_questions"], 30)
        self.assertEqual(after_envelope["progress"]["remaining_questions"], 0)
        status = run_runner(self.env, "--date", "2026-12-27", "--status")
        status_envelope = self.assert_envelope_valid(
            status, turn="status", outcome="status_reported"
        )
        self.assertEqual(status_envelope["next_action"]["type"], "complete")
        nudge = run_runner(self.env, "--date", "2026-12-27", "--nudge")
        nudge_envelope = self.assert_envelope_valid(
            nudge, turn="nudge", outcome="day_complete"
        )
        self.assertEqual(nudge["nudge"], None)
        self.assertEqual(nudge_envelope["next_action"]["type"], "complete")

    def test_phase_scoped_next_reports_one_phase_complete_action(self):
        registry, _ = registry_questions()
        for question in registry["phases"][0]["questions"]:
            run_runner(
                self.env, "--date", "2026-12-27", "--skip", question["key"]
            )
        payload = run_runner(
            self.env, "--date", "2026-12-27", "--next",
            "--phase", "morning_excavation",
        )
        self.assertIsNone(payload["next_key"])
        envelope = self.assert_envelope_valid(
            payload, turn="next", outcome="phase_complete"
        )
        self.assertEqual(envelope["next_action"]["type"], "phase_complete")
        self.assertEqual(envelope["next_action"]["phase"], "morning_excavation")
        self.assertFalse(envelope["progress"]["day_complete"])
        self.assertEqual(envelope["progress"]["completed_questions"], 13)
        self.assertEqual(envelope["progress"]["remaining_questions"], 17)


class SetupMirrorTests(unittest.TestCase):
    def test_setup_mirror_embeds_dialogue_state_byte_exact(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "mirror_setup.py"),
             "--check-only"],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"], report["verification"]["problems"])
        self.assertIn("flow/dialogue_state.py", report["verification"]["extracted"])


if __name__ == "__main__":
    unittest.main()
