"""Acceptance tests for COA-1411 playback confirmation and channel fallback.

Every answer here is synthetic and lives in a fresh temporary directory under a
fake HOME; tests never read live answers. They prove:
  - a turn is satisfied only by playback_finished for the audio that was
    playing, or by a fallback receipt for the exact text;
  - outbox delivery, generation, playback start, cancels, failures, and
    unconfirmed sends all leave the turn owed;
  - resuming after a cancel, interruption, route change, or restart brings back
    the same owed turn with the exact registry wording.
"""
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import playback_confirmation as pc  # noqa: E402
import registry as registry_mod  # noqa: E402
import reply_obligations as ro  # noqa: E402
import voice_adapter as va  # noqa: E402

DATE = "2026-12-27"
SPEECH = {"type": "speech_start", "duration_ms": 400}
NOISE = {"type": "speech_start", "duration_ms": 40}
SILENCE = {"type": "speech_stop"}


def good_fallback(sent):
    def send(request):
        sent.append(request)
        return {
            "confirmed": True,
            "message_id": f"msg-{len(sent)}",
            "text_sha256": request["text_sha256"],
            "channel": "text",
        }

    return send


class DeliveryTestBase(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)
        self.answers = self.tmp / "answers"
        self.answers.mkdir()
        self.registry = registry_mod.load_registry(ROOT)
        self.wording = {
            q["key"]: q["question"]
            for phase in self.registry["phases"]
            for q in phase["questions"]
        }
        self.store = ro.ObligationStore(self.answers)
        self.ledger = pc.ConfirmationLedger(self.store)
        config = json.loads((ROOT / "config.example.json").read_text())
        config["paths"]["answers_dir"] = str(self.answers)
        config_path = self.tmp / "config.json"
        config_path.write_text(json.dumps(config))
        self.env = dict(
            os.environ,
            HOME=str(self.tmp / "fake-home"),
            GET_WHAT_YOU_WANT_ANSWERS_DIR=str(self.answers),
            GET_WHAT_YOU_WANT_CONFIG=str(config_path),
        )
        self.env.pop(ro.STATE_DIR_ENV, None)

    def runner(self, *args, ok=True):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "flow_runner.py"), "--date", DATE, *args],
            env=self.env, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc

    def log(self, key, text="synthetic answer"):
        path = self.tmp / "answer.txt"
        path.write_text(text)
        self.runner("--log", key, "--answer-file", str(path))

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "playback_confirmation.py"),
             "--answers-dir", str(self.answers), "--date", DATE, *args],
            env=self.env, capture_output=True, text=True,
        )

    def delivery(self, **kwargs):
        return pc.TurnDelivery(self.store, date=DATE, **kwargs)

    def owed_ids(self):
        return [item["obligation_id"] for item in self.ledger.owed(DATE)]

    def play(self, delivery, commands):
        """Finish generation for the started prompt; return its id."""
        gid = next(
            c["generation_id"] for c in commands if c["type"] == "start_generation"
        )
        delivery.handle_event({"type": "generation_complete", "generation_id": gid})
        return gid

    def finish(self, delivery, gid):
        return delivery.handle_event(
            {"type": "playback_finished", "generation_id": gid}
        )


class PlaybackConfirmationTests(DeliveryTestBase):
    def test_only_playback_finished_satisfies_a_voice_turn(self):
        self.runner("--next")
        [oid] = self.owed_ids()
        # The outbox already says "delivered"; that is a handoff, not proof.
        self.assertEqual(self.store.snapshot()["outbox"][0]["status"], "delivered")
        delivery = self.delivery()
        shown = delivery.present()
        self.assertEqual(self.owed_ids(), [oid])
        gid = self.play(delivery, shown["commands"])
        self.assertEqual(self.owed_ids(), [oid])
        done = self.finish(delivery, gid)
        self.assertTrue(done["satisfied"])
        self.assertEqual(done["confirmed"]["channel"], "voice")
        self.assertEqual(self.store.snapshot()["satisfied_obligation_ids"], [oid])
        self.assertEqual(delivery.present()["status"], "nothing_owed")

    def test_save_is_followed_by_the_exact_next_question(self):
        self.log("pain_tolerate")
        shown = self.delivery().present()
        self.assertEqual(
            shown["commands"][0]["text"], self.wording["pain_complaints"]
        )

    def test_stale_or_wrong_playback_token_does_not_satisfy(self):
        self.runner("--next")
        delivery = self.delivery()
        gid = self.play(delivery, delivery.present()["commands"])
        self.finish(delivery, "gen-9999-1")
        self.assertEqual(len(self.owed_ids()), 1)
        delivery.handle_event({"type": "cancel"})
        self.finish(delivery, gid)
        self.assertEqual(len(self.owed_ids()), 1)

    def test_late_callback_from_a_previous_process_does_not_satisfy(self):
        self.runner("--next")
        first = self.delivery()
        old = self.play(first, first.present()["commands"])
        second = self.delivery()
        new = self.play(second, second.present()["commands"])
        self.assertNotEqual(old, new)
        self.finish(second, old)
        self.assertEqual(len(self.owed_ids()), 1)
        self.assertTrue(self.finish(second, new)["satisfied"])

    def test_ledger_refuses_voice_proof_without_playing_audio(self):
        self.runner("--next")
        [item] = self.ledger.owed(DATE)
        with self.assertRaises(pc.ConfirmationError):
            self.ledger.confirm(
                item["obligation_id"], channel="voice", evidence_id="made-up",
                text_sha256=item["text_sha256"],
            )
        self.assertEqual(self.owed_ids(), [item["obligation_id"]])

    def test_unrecorded_turn_events_are_refused(self):
        envelope = va._synthetic_envelope(self.registry, "pain_tolerate")
        with self.assertRaises(pc.ConfirmationError):
            self.delivery().handle_event({"type": "turn", "envelope": envelope})


class ResumeTests(DeliveryTestBase):
    def assert_resumes(self, disturb):
        self.runner("--next")
        [oid] = self.owed_ids()
        delivery = self.delivery()
        gid = self.play(delivery, delivery.present()["commands"])
        disturb(delivery)
        self.assertEqual(self.owed_ids(), [oid])
        again = delivery.resume()
        started = [
            c for c in again["commands"] if c["type"] == "start_generation"
        ]
        self.assertEqual(
            [c["text"] for c in started], [self.wording["pain_tolerate"]]
        )
        self.finish(delivery, gid)  # late callback for the cancelled audio
        self.assertEqual(self.owed_ids(), [oid])
        self.assertTrue(
            self.finish(delivery, self.play(delivery, again["commands"]))["satisfied"]
        )
        self.assertEqual(self.store.snapshot()["satisfied_obligation_ids"], [oid])

    def test_resume_after_cancel_preserves_owed_turn(self):
        self.assert_resumes(lambda d: d.handle_event({"type": "cancel"}))

    def test_resume_after_real_speech_preserves_owed_turn(self):
        def speak(delivery):
            delivery.handle_event(SPEECH)
            ended = delivery.handle_event(SILENCE)
            # The speech may be the answer, so nothing replays by itself.
            self.assertEqual([c["type"] for c in ended["commands"]], ["endpoint"])

        self.assert_resumes(speak)

    def test_noise_replays_the_same_turn_without_resume(self):
        self.runner("--next")
        delivery = self.delivery()
        self.play(delivery, delivery.present()["commands"])
        delivery.handle_event(NOISE)
        ended = delivery.handle_event(SILENCE)
        self.assertEqual(delivery.resume()["status"], "in_progress")
        self.assertTrue(
            self.finish(delivery, self.play(delivery, ended["commands"]))["satisfied"]
        )

    def test_route_off_then_on_brings_the_turn_back(self):
        self.runner("--next")
        delivery = self.delivery()
        self.play(delivery, delivery.present()["commands"])
        delivery.handle_event({"type": "set_route", "enabled": False})
        self.assertEqual(len(self.owed_ids()), 1)
        back = delivery.handle_event({"type": "set_route", "enabled": True})
        self.assertTrue(
            self.finish(delivery, self.play(delivery, back["commands"]))["satisfied"]
        )

    def test_restart_presents_the_same_owed_turn(self):
        self.runner("--next")
        before = self.owed_ids()
        first = self.delivery()
        self.play(first, first.present()["commands"])
        self.store = ro.ObligationStore(self.answers)
        self.ledger = pc.ConfirmationLedger(self.store)
        self.assertEqual(self.owed_ids(), before)
        self.assertEqual(
            self.delivery().present()["commands"][0]["text"],
            self.wording["pain_tolerate"],
        )

    def test_new_answer_replaces_the_interrupted_question(self):
        self.runner("--next")
        delivery = self.delivery()
        self.play(delivery, delivery.present()["commands"])
        delivery.handle_event(SPEECH)
        delivery.handle_event(SILENCE)
        self.log("pain_tolerate")
        shown = delivery.present()
        self.assertEqual(
            shown["commands"][0]["text"], self.wording["pain_complaints"]
        )

    def test_commit_recovered_late_never_outranks_the_current_question(self):
        self.log("pain_tolerate")
        self.runner("--skip", "pain_complaints")
        self.runner("--next")
        current = self.ledger.owed(DATE)[0]["text"]
        state = self.store._read_map("receipts.json")
        lost = next(r for r in state if r.startswith(f"commit:{DATE}:1:"))
        for name in ("receipts.json", "obligations.json", "outbox.json"):
            data = self.store._read_map(name)
            data.pop(lost if name == "receipts.json" else ro.obligation_id_for(lost))
            self.store._save_map(name, data)
        self.assertEqual(self.store.reconcile()["receipts_recovered"], 1)
        [item] = self.ledger.owed(DATE)
        self.assertEqual(item["text"], current)
        self.assertEqual(item["text"], self.wording["pain_behavior"])


class FallbackTests(DeliveryTestBase):
    def test_confirmed_fallback_satisfies_once_and_quiets_voice(self):
        self.runner("--next")
        sent = []
        delivery = self.delivery(fallback=good_fallback(sent))
        self.play(delivery, delivery.present()["commands"])
        off = delivery.handle_event({"type": "set_route", "enabled": False})
        self.assertTrue(off["satisfied"])
        self.assertEqual([m["text"] for m in sent], [self.wording["pain_tolerate"]])
        on = delivery.handle_event({"type": "set_route", "enabled": True})
        self.assertNotIn("start_generation", [c["type"] for c in on["commands"]])
        self.assertEqual(delivery.present()["status"], "nothing_owed")
        self.assertEqual(len(sent), 1)

    def test_held_voice_prompt_is_dropped_once_fallback_confirms(self):
        self.runner("--next")
        delivery = self.delivery()
        delivery.handle_event({"type": "set_route", "enabled": False})
        self.assertEqual(delivery.present()["status"], "waiting_for_channel")
        delivery.fallback = good_fallback([])
        self.assertTrue(delivery.present()["satisfied"])
        on = delivery.handle_event({"type": "set_route", "enabled": True})
        self.assertEqual([c["type"] for c in on["commands"]], ["route_enabled"])

    def test_unconfirmed_fallback_never_satisfies(self):
        self.runner("--next")

        def raises(_request):
            raise OSError("synthetic network failure")

        def reply(**changes):
            def send(request):
                receipt = {
                    "confirmed": True, "message_id": "m1",
                    "text_sha256": request["text_sha256"],
                }
                receipt.update(changes)
                return receipt
            return send

        channels = {
            "raises": raises,
            "returns none": lambda _r: None,
            "returns true": lambda _r: True,
            "not confirmed": reply(confirmed=False),
            "truthy not true": reply(confirmed="yes"),
            "no message id": reply(message_id=None),
            "blank message id": reply(message_id=" "),
            "wrong text": reply(text_sha256="0" * 64),
            "claims voice": reply(channel="voice"),
        }
        for name, channel in channels.items():
            with self.subTest(name):
                delivery = self.delivery(fallback=channel)
                off = delivery.handle_event({"type": "set_route", "enabled": False})
                self.assertFalse(off["fallback"][0]["confirmed"])
                self.assertFalse(off["satisfied"])
        self.assertEqual(self.store.snapshot()["satisfied_obligation_ids"], [])

    def test_voice_failure_falls_back_and_stale_failure_is_ignored(self):
        self.runner("--next")
        sent = []
        delivery = self.delivery(fallback=good_fallback(sent))
        gid = self.play(delivery, delivery.present()["commands"])
        stale = delivery.handle_event(
            {"type": "playback_failed", "generation_id": "old"}
        )
        self.assertEqual(stale["status"], "stale_failure_ignored")
        self.assertEqual(sent, [])
        failed = delivery.handle_event(
            {"type": "playback_failed", "generation_id": gid, "reason": "no speaker"}
        )
        self.assertTrue(failed["satisfied"])
        self.assertEqual(failed["fallback"][0]["confirmation"]["channel"], "text")

    def test_voice_failure_without_fallback_stays_owed_and_resumes(self):
        self.runner("--next")
        delivery = self.delivery()
        shown = delivery.present()
        gid = shown["commands"][0]["generation_id"]
        failed = delivery.handle_event(
            {"type": "generation_failed", "generation_id": gid}
        )
        self.assertFalse(failed["satisfied"])
        self.assertTrue(
            self.finish(delivery, self.play(delivery, delivery.resume()["commands"]))[
                "satisfied"
            ]
        )

    def test_refusal_does_not_erase_the_owed_question(self):
        self.runner("--next")
        self.runner("--log", "vision_week", ok=False)
        owed = self.ledger.owed(DATE)
        self.assertEqual([i["reply_kind"] for i in owed], ["refusal", "prompt"])
        sent = []
        delivery = self.delivery(fallback=good_fallback(sent))
        shown = delivery.present()
        self.assertEqual([m["text"] for m in sent], [owed[0]["text"]])
        self.assertEqual(sent[0]["text"].count("Fix:"), 1)
        self.assertEqual(
            shown["commands"][0]["text"], self.wording["pain_tolerate"]
        )

    def test_command_line_confirm_needs_exact_text_and_a_message_id(self):
        self.runner("--next")
        item = json.loads(self.cli("owed").stdout)["owed"][0]
        base = ["confirm", "--obligation-id", item["obligation_id"]]
        good = ["--channel", "text", "--message-id", "m1",
                "--text-sha256", item["text_sha256"]]
        bad = [
            ["--channel", "text", "--text-sha256", item["text_sha256"]],
            ["--channel", "text", "--message-id", "m1", "--text-sha256", "x"],
            ["--channel", "voice", *good[2:]],
        ]
        for args in bad:
            proc = self.cli(*base, *args)
            self.assertEqual(proc.returncode, 1)
            self.assertEqual(proc.stderr.count("Fix:"), 1)
        self.assertFalse(json.loads(self.cli("owed").stdout)["satisfied"])
        self.assertEqual(self.cli(*base, *good).returncode, 0)
        self.assertTrue(json.loads(self.cli(*base, *good).stdout)["duplicate"])
        self.assertTrue(json.loads(self.cli("owed").stdout)["satisfied"])


class NoSatisfiedWithoutConfirmationTests(DeliveryTestBase):
    def test_random_event_orders_never_satisfy_without_proof(self):
        """Judge satisfaction from an outside record of what really happened."""
        self.log("pain_tolerate")
        answers = self.answers / f"answers-{DATE}.md"
        original = answers.read_bytes()
        satisfied_runs = 0
        for seed in range(150):
            rng = random.Random(seed)
            self.store._save_map(ro.CONFIRMATIONS_FILE, {})
            proven = []

            def flaky(request):
                if rng.random() < 0.7:
                    return None
                proven.append("fallback")
                return good_fallback([])(request)

            delivery = self.delivery(fallback=flaky)
            started, audible = [], None
            for _ in range(25):
                kind = rng.choice(
                    ["present", "generated", "finished", "failed", "cancel",
                     "speech", "noise", "silence", "off", "on"]
                )
                gid = rng.choice(started) if started else "none"
                if kind == "present":
                    out = delivery.present()
                else:
                    event = {
                        "generated": {"type": "generation_complete", "generation_id": gid},
                        "finished": {"type": "playback_finished", "generation_id": gid},
                        "failed": {"type": "playback_failed", "generation_id": gid},
                        "cancel": {"type": "cancel", "requeue": rng.random() < 0.5},
                        "speech": SPEECH, "noise": NOISE, "silence": SILENCE,
                        "off": {"type": "set_route", "enabled": False},
                        "on": {"type": "set_route", "enabled": True},
                    }[kind]
                    if kind == "finished" and gid == audible:
                        proven.append("voice")
                        audible = None
                    out = delivery.handle_event(event)
                for command in out["commands"]:
                    if command["type"] == "start_generation":
                        started.append(command["generation_id"])
                    elif command["type"] == "play":
                        audible = command["generation_id"]
                    elif command["type"] == "cancel_playback":
                        audible = None
                self.assertEqual(out["satisfied"], bool(proven), (seed, kind))
            satisfied_runs += bool(proven)
        self.assertTrue(0 < satisfied_runs < 150, satisfied_runs)
        self.assertEqual(answers.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
