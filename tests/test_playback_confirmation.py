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
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import playback_confirmation as pc  # noqa: E402
import registry as registry_mod  # noqa: E402
import reply_obligations as ro  # noqa: E402
import voice_adapter as va  # noqa: E402
from ssot import loader  # noqa: E402

DATE = "2026-12-27"
RUNNING_AS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
ROOT_SKIP_REASON = "root ignores folder permissions"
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
        config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
        config["paths"]["answers_dir"] = str(self.answers)
        config_path = self.tmp / loader.LOCAL_CONFIG_NAME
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
            [sys.executable, str(ROOT / "flow/playback_confirmation.py"),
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


class AuditRegressionTests(DeliveryTestBase):
    """Each test reproduces a defect found by the independent audit."""

    def confirm_by_text(self):
        [item] = self.ledger.owed(DATE)
        self.ledger.confirm(
            item["obligation_id"], channel="text", evidence_id="m1",
            text_sha256=item["text_sha256"],
        )

    def lose(self, *receipt_ids):
        """Drop recorded replies, as a crash right after a save would."""
        for name in ("receipts.json", "obligations.json", "outbox.json"):
            data = self.store._read_map(name)
            for rid in receipt_ids:
                data.pop(rid if name == "receipts.json" else ro.obligation_id_for(rid))
            self.store._save_map(name, data)

    def commit_ids(self):
        return sorted(
            r for r in self.store._read_map("receipts.json") if r.startswith("commit:")
        )

    def assert_never_spoken_again(self, hold, release):
        for name, settle in {
            "satisfied": self.confirm_by_text,
            "replaced": lambda: self.log("pain_tolerate"),
        }.items():
            with self.subTest(name):
                self.setUp()
                self.runner("--next")
                delivery = self.delivery()
                hold(delivery)
                settle()
                spoken = [
                    c["text"] for event in release
                    for c in delivery.handle_event(event)["commands"]
                    if c["type"] in ("start_generation", "play")
                ]
                self.assertNotIn(self.wording["pain_tolerate"], spoken)
                following = delivery.present()
                if name == "satisfied":
                    self.assertEqual(following["status"], "nothing_owed")
                else:
                    self.assertFalse(following["satisfied"])

    def test_prompt_held_by_route_is_not_spoken_once_settled(self):
        def hold(delivery):
            delivery.handle_event({"type": "set_route", "enabled": False})
            delivery.present()

        self.assert_never_spoken_again(hold, [{"type": "set_route", "enabled": True}])

    def test_prompt_interrupted_by_noise_is_not_replayed_once_settled(self):
        def hold(delivery):
            delivery.present()
            delivery.handle_event(NOISE)

        self.assert_never_spoken_again(hold, [SILENCE])

    def test_prompt_queued_during_speech_is_not_spoken_once_settled(self):
        def hold(delivery):
            delivery.handle_event(SPEECH)
            delivery.present()

        self.assert_never_spoken_again(hold, [SILENCE])

    def test_settled_prompt_is_not_requeued_by_cancel(self):
        self.assert_never_spoken_again(
            lambda d: d.present(), [{"type": "cancel", "requeue": True}]
        )

    def test_saved_answer_with_no_recorded_reply_is_owed(self):
        self.log("pain_tolerate")
        self.lose(*self.commit_ids())
        owed = json.loads(self.cli("owed").stdout)
        self.assertFalse(owed["satisfied"])
        self.assertEqual(owed["owed"][0]["text"], self.wording["pain_complaints"])
        self.lose(*self.commit_ids())
        self.assertEqual(
            self.delivery().present()["commands"][0]["text"],
            self.wording["pain_complaints"],
        )

    def test_late_recovery_does_not_reopen_a_satisfied_question(self):
        self.log("pain_tolerate")
        lost = self.commit_ids()
        self.runner("--next")
        self.confirm_by_text()
        self.lose(*lost)
        self.assertEqual(self.ledger.owed(DATE), [])
        self.assertEqual(self.commit_ids(), lost)

    def test_unreadable_answers_file_still_refuses_cleanly(self):
        (self.answers / f"answers-{DATE}.md").write_bytes(b"\xff\xfe bad")
        proc = self.runner("--next", "--slot", "x", ok=False)
        self.assertIn("REFUSED", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        kinds = [o["reply_kind"] for o in self.store.snapshot()["obligations"]]
        self.assertEqual(kinds, ["refusal"])
        owed = self.cli("owed")
        self.assertEqual(owed.returncode, 1)
        self.assertNotIn("Traceback", owed.stderr)

    def test_any_spelling_of_voice_is_refused_without_playback(self):
        self.runner("--next")
        [item] = self.ledger.owed(DATE)
        for channel in ("voice", "Voice", "voice ", " VOICE"):
            with self.subTest(channel):
                proc = self.cli(
                    "confirm", "--obligation-id", item["obligation_id"],
                    "--channel", channel, "--message-id", "m1",
                    "--text-sha256", item["text_sha256"],
                )
                self.assertEqual(proc.returncode, 1)
        self.assertEqual(len(self.owed_ids()), 1)

    def test_injected_adapters_never_share_generation_ids(self):
        self.runner("--next")
        ids = []
        for _ in range(2):
            delivery = self.delivery(adapter=va.VoiceAdapter(registry=self.registry))
            ids.append(self.play(delivery, delivery.present()["commands"]))
        self.finish(delivery, ids[0])
        self.assertEqual(len(self.owed_ids()), 1)

    def test_state_written_before_ordering_existed(self):
        self.log("pain_tolerate")
        self.runner("--log", "vision_week", ok=False)
        self.runner("--next")
        for name in ("receipts.json", "obligations.json"):
            records = self.store._read_map(name)
            ranked = sorted(records.values(), key=lambda r: r["sequence"])
            for index, record in enumerate(ranked):
                record.pop("sequence")
                record.pop("position", None)
                stamp = "recorded_at" if name == "receipts.json" else "created_at"
                record[stamp] = f"2026-12-27T10:00:0{index}Z"
                if record["reply_kind"] == "refusal":
                    record["date"] = None
            self.store._save_map(name, records)
        [item] = self.ledger.owed(DATE)
        self.assertEqual(item["receipt_id"], ranked[-1]["receipt_id"])
        self.assertEqual(self.ledger.owed("2026-12-28"), [])

    def test_recovered_commit_does_not_drop_an_owed_refusal(self):
        self.log("pain_tolerate")
        self.runner("--log", "vision_week", ok=False)
        self.lose(*self.commit_ids())
        refusal, following = self.ledger.owed(DATE)
        self.assertEqual(refusal["reply_kind"], "refusal")
        self.assertEqual(following["text"], self.wording["pain_complaints"])

    def test_waiting_status_is_stable_while_no_channel_exists(self):
        self.runner("--next")
        delivery = self.delivery()
        delivery.handle_event({"type": "set_route", "enabled": False})
        for _ in range(3):
            self.assertEqual(delivery.present()["status"], "waiting_for_channel")


    def test_crash_between_state_writes_keeps_the_turn_owed(self):
        """Kill after each possible state write; the turn must stay owed."""
        for missing in (
            ("obligations.json", "outbox.json"),
            ("outbox.json",),
        ):
            for mode in ("next", "log"):
                with self.subTest(missing=missing, mode=mode):
                    self.setUp()
                    if mode == "log":
                        self.runner("--next")
                        self.confirm_by_text()
                    before = {n: self.store._read_map(n) for n in missing}
                    if mode == "log":
                        self.log("pain_tolerate")
                    else:
                        self.runner("--next")
                    for name, data in before.items():
                        self.store._save_map(name, data)
                    [item] = self.ledger.owed(DATE)
                    key = "pain_complaints" if mode == "log" else "pain_tolerate"
                    self.assertEqual(item["text"], self.wording[key])

    def test_heading_inside_an_answer_does_not_hide_later_turns(self):
        self.log("pain_tolerate", "one\n### a heading I dictated\ntwo")
        self.runner("--skip", "pain_complaints")
        self.confirm_by_text()
        self.runner("--next")
        self.assertEqual(self.ledger.owed(DATE)[0]["text"], self.wording["pain_behavior"])

    def test_reply_built_before_a_commit_does_not_outrank_it(self):
        payload = json.loads(self.runner("--next").stdout)
        position = self.store.answers_position(DATE)
        self.log("pain_tolerate")
        self.store.record_turn(
            date=DATE, mode="next", payload=payload, position=position
        )
        self.assertEqual(self.ledger.owed(DATE)[0]["text"], self.wording["pain_complaints"])

    def test_unreadable_answers_never_block_barge_in_or_look_satisfied(self):
        self.runner("--next")
        delivery = self.delivery()
        self.play(delivery, delivery.present()["commands"])
        (self.answers / f"answers-{DATE}.md").write_bytes(b"\xff\xfe bad")
        out = delivery.handle_event(SPEECH)
        self.assertIn("cancel_playback", [c["type"] for c in out["commands"]])
        self.assertFalse(out["ok"])
        self.assertFalse(out["satisfied"])
        self.assertEqual(out["problem"].count("Fix:"), 1)
        shown = delivery.present()
        self.assertEqual(shown["status"], "cannot_read_state")
        self.assertFalse(shown["satisfied"])

    def break_state(self):
        """Yield each way the saved state can fail, with its repair."""
        state = self.store.state_dir
        self.store._save_map(ro.CONFIRMATIONS_FILE, {})
        [oid] = self.owed_ids()
        for name in ("receipts.json", "obligations.json", ro.CONFIRMATIONS_FILE):
            path = state / name
            wrong_shape = json.dumps({oid: {}}).encode()
            for bad in (b"{bad", b"\xff\xfe", b'{"x": 1}', wrong_shape):
                def damage(path=path, bad=bad):
                    good = path.read_bytes() if path.exists() else b"{}"
                    path.write_bytes(bad)
                    return lambda: path.write_bytes(good)
                yield f"{name} {bad!r}", damage

        def lock_out():
            state.chmod(0o500)
            return lambda: state.chmod(0o700)
        yield "read-only folder", lock_out

    def state_failures(self, read_only):
        """Yield only the read-only folder or only the other state failures."""
        for failure, damage in self.break_state():
            if (failure == "read-only folder") == read_only:
                yield failure, damage

    def assert_state_failure_keeps_owed_turn(self, read_only):
        moments = {
            "speech": (SPEECH, "cancel_playback"),
            "cancel": ({"type": "cancel"}, "cancel_playback"),
            "route off": ({"type": "set_route", "enabled": False}, "route_disabled"),
            "finished": (None, None),
            "present": ("present", "start_generation"),
        }
        self.runner("--next")
        for moment, (event, command) in moments.items():
            for failure, damage in self.state_failures(read_only):
                with self.subTest(moment=moment, failure=failure):
                    self.store._save_map(ro.CONFIRMATIONS_FILE, {})
                    delivery = self.delivery()
                    gid = None
                    if event != "present":
                        gid = self.play(delivery, delivery.present()["commands"])
                    repair = damage()
                    try:
                        if event == "present":
                            out = delivery.present()
                        elif event is None:
                            out = self.finish(delivery, gid)
                        else:
                            out = delivery.handle_event(event)
                            self.assertIn(command, [c["type"] for c in out["commands"]])
                        self.assertFalse(out["satisfied"])
                        self.assertFalse(out["ok"])
                        self.assertEqual(out["problem"].count("Fix:"), 1)
                    finally:
                        repair()
                    if out["confirmed"]:
                        # Audio finished and its proof was saved, even though
                        # receipts.json could not be read at that moment.
                        self.assertEqual(moment, "finished")
                        self.assertIn("receipts.json", failure)
                        self.assertEqual(self.owed_ids(), [])
                        continue
                    self.assertEqual(len(self.owed_ids()), 1)
                    # Whatever failed, the person hears the question again.
                    heard = list(out["commands"])
                    if event == SPEECH:
                        delivery.handle_event(SILENCE)
                    if moment == "route off":
                        heard = delivery.handle_event(
                            {"type": "set_route", "enabled": True}
                        )["commands"]
                    starts = [c for c in heard if c["type"] == "start_generation"]
                    if not starts:
                        starts = [
                            c for c in delivery.resume()["commands"]
                            if c["type"] == "start_generation"
                        ]
                    self.assertEqual(starts[0]["text"], self.wording["pain_tolerate"])
                    done = self.finish(delivery, self.play(delivery, starts))
                    self.assertTrue(done["satisfied"])
                    self.assertTrue(done["ok"])

    def test_state_failure_never_loses_a_command_or_the_owed_turn(self):
        self.assert_state_failure_keeps_owed_turn(read_only=False)

    @unittest.skipIf(RUNNING_AS_ROOT, ROOT_SKIP_REASON)
    def test_state_failure_in_a_read_only_folder_never_loses_a_command_or_the_owed_turn(self):
        self.assert_state_failure_keeps_owed_turn(read_only=True)

    def assert_noise_replay_survives_a_state_failure(self, read_only):
        self.runner("--next")
        for failure, damage in self.state_failures(read_only):
            with self.subTest(failure):
                self.store._save_map(ro.CONFIRMATIONS_FILE, {})
                delivery = self.delivery()
                self.play(delivery, delivery.present()["commands"])
                delivery.handle_event(NOISE)
                repair = damage()
                try:
                    out = delivery.handle_event(SILENCE)
                finally:
                    repair()
                self.assertTrue(
                    self.finish(delivery, self.play(delivery, out["commands"]))[
                        "satisfied"
                    ]
                )

    def test_noise_replay_survives_a_state_failure(self):
        self.assert_noise_replay_survives_a_state_failure(read_only=False)

    @unittest.skipIf(RUNNING_AS_ROOT, ROOT_SKIP_REASON)
    def test_noise_replay_survives_a_read_only_folder_failure(self):
        self.assert_noise_replay_survives_a_state_failure(read_only=True)

    @unittest.skipIf(RUNNING_AS_ROOT, ROOT_SKIP_REASON)
    def test_fallback_is_not_sent_when_it_could_not_be_confirmed(self):
        self.runner("--next")
        sent = []
        delivery = self.delivery(fallback=good_fallback(sent))
        self.store.state_dir.chmod(0o500)
        try:
            out = delivery.handle_event({"type": "set_route", "enabled": False})
        finally:
            self.store.state_dir.chmod(0o700)
        self.assertEqual((sent, out["satisfied"]), ([], False))
        self.assertTrue(delivery.present()["satisfied"])
        self.assertEqual(len(sent), 1)

    def test_following_the_printed_fix_never_loses_the_turn(self):
        """Damage a file, remove it as told, reconcile: the turn is still owed."""
        for name in ("receipts.json", "obligations.json", ro.CONFIRMATIONS_FILE):
            with self.subTest(name):
                self.setUp()
                self.log("pain_tolerate")
                self.runner("--next")
                delivery = self.delivery()
                delivery.present()
                [before] = self.owed_ids()
                path = self.store.state_dir / name
                path.write_bytes(b"{bad")
                self.assertIn("remove", delivery.present()["problem"])
                path.unlink()
                subprocess.run(
                    [sys.executable, str(ROOT / "flow/reply_obligations.py"),
                     "reconcile", "--answers-dir", str(self.answers)],
                    env=self.env, check=True, capture_output=True,
                )
                self.assertEqual(self.owed_ids(), [before])
                # Order still works for what is recorded after the repair.
                self.runner("--log", "vision_week", ok=False)
                self.assertEqual(len(self.owed_ids()), 2)
                self.runner("--next")
                self.assertEqual(len(self.owed_ids()), 1)
                self.confirm_by_text()
                self.assertEqual(self.owed_ids(), [])

    def test_damaged_reply_or_config_never_blocks_barge_in(self):
        def edit_obligation(change):
            records = self.store._read_map("obligations.json")
            for record in records.values():
                change(record)
            self.store._save_map("obligations.json", records)

        def lose_reply_and_config():
            self.log("pain_tolerate")
            self.lose(*self.commit_ids())
            broken = self.tmp / "broken-config.json"
            broken.write_text("{bad")
            previous = os.environ.get("GET_WHAT_YOU_WANT_CONFIG")
            os.environ["GET_WHAT_YOU_WANT_CONFIG"] = str(broken)

            def restore():
                if previous is None:
                    os.environ.pop("GET_WHAT_YOU_WANT_CONFIG", None)
                else:
                    os.environ["GET_WHAT_YOU_WANT_CONFIG"] = previous
            self.addCleanup(restore)

        for name, damage in {
            "empty envelope": lambda: edit_obligation(
                lambda o: o["reply"].update(turn_envelope={})
            ),
            "no date": lambda: edit_obligation(lambda o: o.pop("date")),
            "unreadable config": lose_reply_and_config,
        }.items():
            with self.subTest(name):
                self.setUp()
                self.runner("--next")
                delivery = self.delivery()
                self.play(delivery, delivery.present()["commands"])
                damage()
                out = delivery.handle_event(SPEECH)
                self.assertIn("cancel_playback", [c["type"] for c in out["commands"]])
                self.assertFalse(out["satisfied"])
                self.assertEqual(out["problem"].count("Fix:"), 1)

    def test_problem_does_not_leak_into_a_later_call(self):
        self.runner("--next")
        delivery = self.delivery()
        self.play(delivery, delivery.present()["commands"])
        path = self.store.state_dir / "receipts.json"
        good = path.read_bytes()
        path.write_bytes(b"{bad")
        with self.assertRaises(va.VoiceAdapterError):
            delivery.handle_event({"type": "audio_frame", "speech": "yes"})
        path.write_bytes(good)
        self.assertTrue(delivery.handle_event({"type": "heartbeat"})["ok"])

    def test_impossible_dates_are_refused(self):
        for date in ("2026-13-99", "2026-1-2", "20261227", "", None):
            with self.subTest(date):
                with self.assertRaises(pc.ConfirmationError):
                    self.ledger.owed(date)
                with self.assertRaises(pc.ConfirmationError):
                    pc.TurnDelivery(self.store, date=date)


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
                        "cancel": {"type": "cancel", "requeue": rng.random() < 0.5},  # ssot-ok: a different ratio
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
