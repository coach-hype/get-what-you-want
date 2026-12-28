"""Acceptance tests for COA-1410 voice endpointing and barge-in handling.

All runner integration uses fresh synthetic temp directories under a fake
HOME; tests never read live answers. They prove:
  - the barge-in matrix has zero stale plays and correct cancel/requeue/resume;
  - playback-finished and late generation callbacks for stale tokens are
    ignored and never revive old prompts;
  - disabling the adapter route keeps liveness alive and explicitly degraded,
    never silently off, and enabling resumes the queued prompt;
  - the core dialogue state, turn envelopes, and answers files remain
    untouched by the voice adapter.
"""
import copy
import hashlib
import json
import math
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


def synthetic_envelope(registry, key, **kwargs):
    return va._synthetic_envelope(registry, key, **kwargs)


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


class BargeInMatrixTests(unittest.TestCase):
    def setUp(self):
        self.registry = registry_mod.load_registry(ROOT)

    def test_barge_in_matrix_zero_stale_plays_and_correct_resume(self):
        report = va.run_barge_in_matrix()
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["case_count"], 10)
        self.assertEqual(report["cases_passed"], report["case_count"])
        self.assertEqual(report["stale_plays"], 0)
        self.assertTrue(report["zero_stale_plays"])
        self.assertTrue(report["resume_ok"])
        self.assertTrue(report["core_dialogue_state_untouched"])
        for case in report["cases"]:
            self.assertTrue(case["passed"], case)
            self.assertEqual(case["stale_plays"], 0, case)
            self.assertTrue(case["core_dialogue_state_untouched"], case)
        names = {case["name"] for case in report["cases"]}
        self.assertIn("barge_in_during_playback", names)
        self.assertIn("barge_in_during_generation", names)
        self.assertIn("short_noise_requeues_and_resumes", names)
        self.assertIn("route_disabled_liveness_and_resume", names)

    def test_cli_check_reports_matrix_pass(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "flow/voice_adapter.py"), "--check"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["stale_plays"], 0)
        self.assertTrue(report["zero_stale_plays"])
        self.assertTrue(report["resume_ok"])
        self.assertTrue(report["core_dialogue_state_untouched"])

    def test_cli_matrix_includes_full_case_details(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "flow/voice_adapter.py"), "--matrix"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertTrue(all("commands" in c for c in report["cases"]))
        route_case = next(
            c for c in report["cases"]
            if c["name"] == "route_disabled_liveness_and_resume"
        )
        self.assertTrue(route_case["details"]["liveness_alive_when_disabled"])
        self.assertTrue(route_case["details"]["heartbeat_alive_when_disabled"])
        self.assertIn("adapter_route_disabled", route_case["details"]["route_disabled_warning"])


class PromptWordingAndValidationTests(unittest.TestCase):
    def setUp(self):
        self.registry = registry_mod.load_registry(ROOT)
        self.canonical = dialogue_state.canonical_question_map(self.registry)

    def test_prompt_text_is_exact_registry_wording_for_all_questions(self):
        for key, info in self.canonical.items():
            with self.subTest(key=key):
                adapter = va.VoiceAdapter(registry=self.registry)
                envelope = synthetic_envelope(self.registry, key)
                result = adapter.submit_turn(envelope)
                self.assertEqual(result["payload"]["prompt_id"], "prompt-0001")
                prompt = adapter.prompt("prompt-0001")
                self.assertEqual(prompt["text"], info["question"])
                self.assertEqual(prompt["next_action_key"], key)
                self.assertEqual(prompt["question_id"], info["id"])
                self.assertEqual(
                    prompt["text_sha256"],
                    dialogue_state.question_sha256(self.registry, key),
                )

    def test_invalid_envelope_or_event_fails_closed(self):
        adapter = va.VoiceAdapter(registry=self.registry)
        envelope = synthetic_envelope(self.registry, "pain_tolerate")
        drifted = copy.deepcopy(envelope)
        drifted["next_action"]["question"] = drifted["next_action"]["question"] + "?"
        with self.assertRaises(va.VoiceAdapterError):
            adapter.submit_turn(drifted)
        with self.assertRaises(va.VoiceAdapterError):
            adapter.handle_event({"type": "bogus"})
        with self.assertRaises(va.VoiceAdapterError):
            adapter.handle_event({"type": "turn"})
        with self.assertRaises(va.VoiceAdapterError):
            va.VoiceAdapter(registry=self.registry, endpoint_silence_ms=0)
        with self.assertRaises(va.VoiceAdapterError):
            va.VoiceAdapter(registry=self.registry, min_speech_ms=0)

    def test_generation_complete_and_playback_finished_require_tokens(self):
        adapter = va.VoiceAdapter(registry=self.registry)
        adapter.submit_turn(synthetic_envelope(self.registry, "pain_tolerate"))
        with self.assertRaises(va.VoiceAdapterError):
            adapter.handle_event({"type": "generation_complete"})
        with self.assertRaises(va.VoiceAdapterError):
            adapter.handle_event({"type": "playback_finished"})


class PlaybackAndCancelTests(unittest.TestCase):
    def setUp(self):
        self.registry = registry_mod.load_registry(ROOT)
        self.env1 = synthetic_envelope(self.registry, "pain_tolerate")
        self.env2 = synthetic_envelope(self.registry, "pain_complaints")

    def test_playback_finished_wrong_prompt_or_generation_ignored(self):
        adapter = va.VoiceAdapter(registry=self.registry)
        adapter.submit_turn(self.env1)
        gen1 = adapter.prompt("prompt-0001")["generation_id"]
        adapter.handle_event({"type": "generation_complete", "generation_id": gen1})
        wrong = adapter.handle_event(
            {"type": "playback_finished", "generation_id": gen1, "prompt_id": "prompt-9999"}
        )
        self.assertTrue(wrong["payload"]["ignored"])
        self.assertEqual(adapter.prompt("prompt-0001")["status"], "playing")
        wrong_gen = adapter.handle_event(
            {"type": "playback_finished", "generation_id": gen1 + "-bogus"}
        )
        self.assertTrue(wrong_gen["payload"]["ignored"])
        ok = adapter.handle_event({"type": "playback_finished", "generation_id": gen1})
        self.assertTrue(ok["payload"]["completed"])
        self.assertEqual(adapter.prompt("prompt-0001")["status"], "played")

    def test_explicit_cancel_and_requeue_uses_fresh_generation_and_ignores_old(self):
        adapter = va.VoiceAdapter(registry=self.registry)
        adapter.submit_turn(self.env1)
        gen1 = adapter.prompt("prompt-0001")["generation_id"]
        adapter.handle_event({"type": "generation_complete", "generation_id": gen1})
        result = adapter.handle_event(
            {"type": "cancel", "reason": "manual_requeue", "requeue": True}
        )
        command_types = [c["type"] for c in result["commands"]]
        self.assertEqual(
            command_types,
            ["cancel_playback", "requeue", "start_generation"],
        )
        rec = adapter.prompt("prompt-0001")
        gen2 = rec["generation_id"]
        self.assertNotEqual(gen1, gen2)
        self.assertEqual(rec["status"], "generating")
        stale_finished = adapter.handle_event(
            {"type": "playback_finished", "generation_id": gen1}
        )
        self.assertTrue(stale_finished["payload"]["ignored"])
        stale_gen = adapter.handle_event(
            {"type": "generation_complete", "generation_id": gen1}
        )
        self.assertTrue(stale_gen["payload"]["dropped"])
        play = adapter.handle_event(
            {"type": "generation_complete", "generation_id": gen2}
        )
        self.assertEqual([c["type"] for c in play["commands"]], ["play"])
        self.assertEqual(play["commands"][0]["generation_id"], gen2)
        done = adapter.handle_event({"type": "playback_finished", "generation_id": gen2})
        self.assertTrue(done["payload"]["completed"])
        self.assertEqual(rec["status"], "played")

    def test_explicit_cancel_without_requeue_stops_prompt(self):
        adapter = va.VoiceAdapter(registry=self.registry)
        adapter.submit_turn(self.env1)
        gen1 = adapter.prompt("prompt-0001")["generation_id"]
        adapter.handle_event({"type": "generation_complete", "generation_id": gen1})
        result = adapter.handle_event({"type": "cancel", "reason": "stop"})
        self.assertEqual([c["type"] for c in result["commands"]], ["cancel_playback"])
        self.assertEqual(adapter.prompt("prompt-0001")["status"], "cancelled")
        self.assertEqual(adapter.prompt("prompt-0001")["cancelled_reason"], "stop")
        late = adapter.handle_event(
            {"type": "generation_complete", "generation_id": gen1}
        )
        self.assertEqual(late["commands"], [])
        self.assertTrue(late["payload"]["dropped"])

    def test_speech_start_stop_convenience_events_endpoint_or_resume(self):
        adapter = va.VoiceAdapter(registry=self.registry)
        adapter.submit_turn(self.env1)
        gen1 = adapter.prompt("prompt-0001")["generation_id"]
        adapter.handle_event({"type": "generation_complete", "generation_id": gen1})
        # A short noise burst: speech_start default duration is min_speech_ms,
        # so pass an explicit short duration to model noise.
        start = adapter.handle_event({"type": "speech_start", "duration_ms": 40})
        self.assertEqual([c["type"] for c in start["commands"]], ["cancel_playback"])
        stop = adapter.handle_event(
            {"type": "speech_stop", "silence_ms": adapter.endpoint_silence_ms}
        )
        self.assertEqual([c["type"] for c in stop["commands"]], ["requeue", "start_generation"])
        self.assertFalse(stop["payload"]["endpoint_emitted"])
        rec = adapter.prompt("prompt-0001")
        gen2 = rec["generation_id"]
        self.assertNotEqual(gen1, gen2)
        # Full default speech_start/speech_stop is a real utterance endpoint.
        adapter.handle_event({"type": "generation_complete", "generation_id": gen2})
        adapter.handle_event({"type": "speech_start"})
        real_stop = adapter.handle_event({"type": "speech_stop"})
        self.assertTrue(real_stop["payload"]["endpoint_emitted"])
        self.assertEqual(real_stop["commands"][0]["type"], "endpoint")
        self.assertEqual(adapter.prompt("prompt-0001")["status"], "cancelled")


class LivenessAndRouteTests(unittest.TestCase):
    def setUp(self):
        self.registry = registry_mod.load_registry(ROOT)
        self.env1 = synthetic_envelope(self.registry, "pain_tolerate")

    def test_disabled_at_construction_liveness_is_explicit_and_heartbeat_works(self):
        adapter = va.VoiceAdapter(
            registry=self.registry,
            route_enabled=False,
            route_disabled_reason="voice_bus_unavailable",
        )
        live = adapter.liveness()
        self.assertTrue(live["alive"])
        self.assertTrue(live["liveness_enabled"])
        self.assertEqual(live["status"], "degraded")
        self.assertFalse(live["route_enabled"])
        self.assertEqual(live["route_state"], "disabled")
        self.assertIn("voice_bus_unavailable", live["warning"])
        result = adapter.submit_turn(self.env1)
        self.assertEqual(result["commands"], [])
        self.assertEqual(adapter.prompt("prompt-0001")["status"], "queued")
        self.assertTrue(result["liveness"]["alive"])
        self.assertEqual(result["liveness"]["status"], "degraded")
        beat = adapter.handle_event({"type": "heartbeat", "timestamp_ms": 777})
        self.assertTrue(beat["payload"]["liveness"]["alive"])
        self.assertEqual(beat["payload"]["liveness"]["last_heartbeat"], 777)
        self.assertEqual(beat["payload"]["liveness"]["status"], "degraded")
        self.assertTrue(beat["payload"]["liveness"]["warning"])
        # Enabling the route starts the held canonical prompt; liveness returns ok.
        enabled = adapter.enable_route()
        self.assertEqual(enabled["liveness"]["status"], "ok")
        self.assertTrue(enabled["liveness"]["alive"])
        self.assertTrue(enabled["liveness"]["route_enabled"])
        self.assertIsNone(enabled["liveness"]["warning"])
        self.assertEqual(
            [c["type"] for c in enabled["commands"]],
            ["route_enabled", "start_generation"],
        )
        gen = adapter.prompt("prompt-0001")["generation_id"]
        play = adapter.handle_event({"type": "generation_complete", "generation_id": gen})
        self.assertEqual([c["type"] for c in play["commands"]], ["play"])

    def test_disabling_route_while_playing_cancels_but_liveness_stays_alive(self):
        adapter = va.VoiceAdapter(registry=self.registry)
        adapter.submit_turn(self.env1)
        gen = adapter.prompt("prompt-0001")["generation_id"]
        adapter.handle_event({"type": "generation_complete", "generation_id": gen})
        result = adapter.disable_route("operator_paused_voice")
        command_types = [c["type"] for c in result["commands"]]
        self.assertIn("cancel_playback", command_types)
        self.assertIn("route_disabled", command_types)
        self.assertEqual(adapter.prompt("prompt-0001")["status"], "cancelled")
        live = adapter.liveness()
        self.assertTrue(live["alive"])
        self.assertTrue(live["liveness_enabled"])
        self.assertEqual(live["status"], "degraded")
        self.assertIn("operator_paused_voice", live["warning"])
        self.assertTrue(result["payload"]["liveness"]["alive"])
        disabled_cmd = next(
            c for c in result["commands"] if c["type"] == "route_disabled"
        )
        self.assertTrue(disabled_cmd["liveness_alive"])
        self.assertEqual(disabled_cmd["liveness_status"], "degraded")


class CoreDialogueStateUntouchedTests(unittest.TestCase):
    def setUp(self):
        self.registry = registry_mod.load_registry(ROOT)

    def test_adapter_never_mutates_envelope_dialogue_state(self):
        adapter = va.VoiceAdapter(registry=self.registry)
        envelope = synthetic_envelope(self.registry, "pain_tolerate")
        before = copy.deepcopy(envelope)
        state_hash = hashlib.sha256(
            json.dumps(
                envelope["dialogue_state"], sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()
        adapter.submit_turn(envelope)
        gen = adapter.prompt("prompt-0001")["generation_id"]
        adapter.handle_event({"type": "generation_complete", "generation_id": gen})
        for _ in range(8):
            adapter.handle_event({"type": "audio_frame", "speech": True, "duration_ms": 20})
        for _ in range(math.ceil(adapter.endpoint_silence_ms / 20)):
            adapter.handle_event({"type": "audio_frame", "speech": False, "duration_ms": 20})
        adapter.disable_route("test")
        adapter.enable_route()
        self.assertEqual(envelope, before)
        after_hash = hashlib.sha256(
            json.dumps(
                envelope["dialogue_state"], sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()
        self.assertEqual(after_hash, state_hash)
        rec = adapter.prompt("prompt-0001")
        self.assertEqual(rec["dialogue_state_sha256"], state_hash)

    def test_runner_envelope_and_answers_untouched_by_adapter(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            answers_dir = tmp / "answers"
            answers_dir.mkdir()
            config_path = write_config(tmp, answers_dir)
            env = runner_env(tmp, answers_dir, config_path)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "flow_runner.py"),
                 "--date", "2026-12-27", "--next"],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            before_payload = copy.deepcopy(payload)
            before_files = sorted(
                (str(p.relative_to(answers_dir)), p.read_bytes())
                for p in answers_dir.rglob("*")
                if p.is_file()
            )
            adapter = va.VoiceAdapter(registry=self.registry)
            adapter.submit_turn(payload["turn_envelope"])
            gen = adapter.prompt("prompt-0001")["generation_id"]
            adapter.handle_event({"type": "generation_complete", "generation_id": gen})
            adapter.handle_event({"type": "speech_start"})
            adapter.handle_event({"type": "speech_stop"})
            after_files = sorted(
                (str(p.relative_to(answers_dir)), p.read_bytes())
                for p in answers_dir.rglob("*")
                if p.is_file()
            )
            self.assertEqual(payload, before_payload)
            self.assertEqual(after_files, before_files)
            self.assertEqual(adapter.prompt("prompt-0001")["text"],
                             payload["next_question"])
            self.assertEqual(
                adapter.prompt("prompt-0001")["dialogue_state_sha256"],
                va.sha256_json(payload["dialogue_state"]),
            )


if __name__ == "__main__":
    unittest.main()
