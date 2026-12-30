"""Acceptance tests for COA-1412 delivery and response watchdogs.

Every answer here is synthetic and lives in a fresh temporary directory under a
fake HOME; tests never read live answers. Time is a fake clock. They prove:
  - a silent, speaking, or paused person and an unavailable channel each get
    the right prompt, hold, or stop message, within the attempt limits;
  - timers and limits survive a restart because they come from the journal;
  - watchdogs never change an answers file or the current question.
"""
import json
import random
import subprocess
import sys
import unittest
from datetime import datetime, timezone
from unittest import mock

from tests.test_playback_confirmation import (
    DATE, NOISE, ROOT, SILENCE, SPEECH, DeliveryTestBase, good_fallback,
)

import playback_confirmation as pc  # noqa: E402
import reply_obligations as ro  # noqa: E402
import watchdog as wd  # noqa: E402

FAST = wd.Policy(delivery_wait=60, delivery_retries=2, response_wait=300, response_retries=2)  # ssot-ok: test policy
ROUTE_OFF = {"type": "set_route", "enabled": False}
ROUTE_ON = {"type": "set_route", "enabled": True}


class WatchdogTestBase(DeliveryTestBase):
    def setUp(self):
        super().setUp()
        self.now = datetime(2030, 1, 1, tzinfo=timezone.utc).timestamp()
        patcher = mock.patch.object(
            ro, "utc_now",
            lambda: datetime.fromtimestamp(int(self.now), timezone.utc).isoformat(),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def ask(self):
        """Start the first question, stamped with the fake clock."""
        self.runner("--next")
        self.stamp()

    def stamp(self):
        """Give state written by the runner process the fake time."""
        for name, field in (("receipts.json", "recorded_at"), ("obligations.json", "created_at")):
            records = self.store._read_map(name)
            for record in records.values():
                if not record[field].startswith("2030"):
                    record[field] = ro.utc_now()
            self.store._save_map(name, records)

    def dog(self, *, live=True, fallback=None, policy=FAST):
        delivery = self.delivery(fallback=fallback) if live else None
        return wd.Watchdog(
            self.store, date=DATE, delivery=delivery, policy=policy, clock=lambda: self.now
        )

    def hear(self, dog, commands):
        """Generate and finish the prompt that was started."""
        gid = next(c["generation_id"] for c in commands if c["type"] == "start_generation")
        dog.handle_event({"type": "generation_complete", "generation_id": gid})
        return dog.handle_event({"type": "playback_finished", "generation_id": gid})

    def after(self, dog, seconds):
        self.now += seconds
        return dog.tick()

    def spoken(self, result):
        return [c["text"] for c in result["commands"] if c["type"] == "start_generation"]

    def answers_state(self):
        return {p.name: p.read_bytes() for p in self.answers.glob("answers-*.md")}


class SilentUserTests(WatchdogTestBase):
    def test_silence_re_asks_the_exact_question_then_pauses(self):
        self.ask()
        dog = self.dog()
        self.hear(dog, dog.present()["commands"])
        self.assertEqual(self.after(dog, 299)["status"], "waiting")
        for _ in range(FAST.response_retries):
            result = self.after(dog, 301)
            self.assertEqual(result["status"], "reprompted")
            self.assertEqual(self.spoken(result), [self.wording["pain_tolerate"]])
            self.hear(dog, result["commands"])
        result = self.after(dog, 301)
        self.assertEqual(result["status"], "paused")
        self.assertEqual(result["notice"]["kind"], "paused_no_response")
        for _ in range(5):
            result = self.after(dog, 9999)
            self.assertEqual((result["status"], result["commands"]), ("paused", []))
        self.assertEqual(self.answers_state(), {})

    def test_undelivered_prompt_is_retried_then_escalated(self):
        self.ask()
        dog = self.dog()
        dog.present()  # generation starts and nothing ever comes back
        for _ in range(FAST.delivery_retries):
            result = self.after(dog, 61)
            self.assertEqual(result["status"], "redelivered")
            self.assertEqual(self.spoken(result), [self.wording["pain_tolerate"]])
        result = self.after(dog, 61)
        self.assertEqual(result["status"], "escalated")
        self.assertEqual(result["notice"]["kind"], "escalated")
        self.assertEqual(len(self.owed_ids()), 1)

    def test_audio_that_just_started_is_not_cut_off(self):
        self.ask()
        dog = self.dog()
        gid = dog.present()["commands"][0]["generation_id"]
        self.now += 50
        dog.handle_event({"type": "generation_complete", "generation_id": gid})
        self.assertEqual(self.after(dog, 50)["status"], "waiting")
        self.assertEqual(self.after(dog, 11)["status"], "redelivered")

    def test_question_owed_after_a_crash_is_delivered_without_present(self):
        self.ask()
        self.assertEqual(
            self.spoken(self.after(self.dog(), 61)), [self.wording["pain_tolerate"]]
        )

    def test_new_answer_resets_timers_and_limits(self):
        self.ask()
        dog = self.dog()
        self.hear(dog, dog.present()["commands"])
        for _ in range(FAST.response_retries):
            self.hear(dog, self.after(dog, 301)["commands"])
        self.after(dog, 301)
        self.log("pain_tolerate")
        self.stamp()
        shown = dog.present()
        self.assertEqual(self.spoken(shown), [self.wording["pain_complaints"]])
        self.hear(dog, shown["commands"])
        result = self.after(dog, 301)
        self.assertEqual((result["status"], result["attempts"]), ("reprompted", 0))
        self.assertEqual(self.spoken(result), [self.wording["pain_complaints"]])

    def test_finished_day_needs_no_answer(self):
        for phase in self.registry["phases"]:
            for question in phase["questions"]:
                self.runner("--skip", question["key"])
        self.stamp()
        dog = self.dog()
        self.hear(dog, dog.present()["commands"])
        self.assertEqual(self.after(dog, 99999)["status"], "closed")
        # Asked to resume, it still answers rather than going quiet.
        self.assertEqual(len(self.spoken(dog.resume())), 1)

    def test_no_turn_yet(self):
        dog = self.dog()
        self.assertEqual(dog.tick()["status"], "nothing_to_watch")
        refused = dog.pause()
        self.assertFalse(refused["ok"])
        self.assertEqual(refused["problem"].count("Fix:"), 1)

    def test_undeliverable_refusal_never_blocks_the_question(self):
        self.ask()
        self.runner("--log", "vision_week", ok=False)
        self.stamp()
        dog = self.dog()
        self.hear(dog, dog.present()["commands"])
        statuses = []
        for _ in range(12):
            result = self.after(dog, 301)
            statuses.append(result["status"])
            if self.spoken(result):
                self.hear(dog, result["commands"])
        self.assertEqual(statuses.count("reprompted"), FAST.response_retries)
        self.assertEqual(statuses[-1], "paused")
        self.assertEqual([i["reply_kind"] for i in self.ledger.owed(DATE)], ["refusal"])


class SpeakingUserTests(WatchdogTestBase):
    def test_never_prompts_over_speech_and_restarts_after_it(self):
        self.ask()
        dog = self.dog()
        self.hear(dog, dog.present()["commands"])
        self.now += 290
        dog.handle_event(SPEECH)
        self.assertEqual(self.after(dog, 5000)["status"], "user_speaking")
        dog.handle_event(SILENCE)
        self.assertEqual(self.after(dog, 299)["status"], "waiting")
        self.assertEqual(self.after(dog, 2)["status"], "reprompted")

    def test_interrupted_question_comes_back_when_no_answer_follows(self):
        self.ask()
        dog = self.dog()
        gid = dog.present()["commands"][0]["generation_id"]
        dog.handle_event({"type": "generation_complete", "generation_id": gid})
        dog.handle_event(SPEECH)
        dog.handle_event(SILENCE)
        self.assertEqual(self.after(dog, 30)["status"], "waiting")
        self.assertEqual(
            self.spoken(self.after(dog, 31)), [self.wording["pain_tolerate"]]
        )

    def test_noise_does_not_restart_the_timer(self):
        self.ask()
        dog = self.dog()
        self.hear(dog, dog.present()["commands"])
        self.now += 290
        dog.handle_event(NOISE)
        dog.handle_event(SILENCE)
        self.assertEqual(self.after(dog, 11)["status"], "reprompted")

    def test_background_speech_cannot_extend_the_limit(self):
        self.ask()
        dog = self.dog()
        self.hear(dog, dog.present()["commands"])
        asked = 0
        for _ in range(20):
            dog.handle_event(SPEECH)
            dog.handle_event(SILENCE)
            result = self.after(dog, 301)
            asked += result["status"] == "reprompted"
            if self.spoken(result):
                self.hear(dog, result["commands"])
        self.assertEqual(asked, FAST.response_retries)


class PausedUserTests(WatchdogTestBase):
    def test_a_stop_said_to_the_router_keeps_the_timer_quiet(self):
        import crisis
        import meta_router
        self.ask()
        dog = self.dog()
        self.hear(dog, dog.present()["commands"])
        router = meta_router.MetaRouter(self.answers, date=DATE)
        for hold in (lambda: router.route("Can we stop for a minute."),
                     lambda: crisis.hold(self.answers, DATE)):
            hold()
            result = self.after(dog, 9999)
            self.assertEqual((result["status"], self.spoken(result)), ("waiting", []))
            router.route("resume")
        self.assertEqual(self.after(dog, 1)["status"], "reprompted")

    def test_pause_holds_everything_and_resume_asks_again(self):
        self.ask()
        for heard in (True, False):
            with self.subTest(heard=heard):
                dog = self.dog()
                commands = dog.present()["commands"]
                if heard and commands:
                    self.hear(dog, commands)
                paused = dog.pause()
                self.assertEqual(paused["notice"]["kind"], "paused_by_user")
                for event in (ROUTE_OFF, ROUTE_ON, NOISE, SILENCE, SPEECH, SILENCE):
                    self.assertEqual(self.spoken(dog.handle_event(event)), [])
                result = self.after(dog, 10**6)
                self.assertEqual((result["status"], result["commands"]), ("paused", []))
                back = dog.resume()
                self.assertEqual(self.spoken(back), [self.wording["pain_tolerate"]])
                running = dog.status()
                self.assertEqual((running["status"], running["attempts"]), ("waiting", 0))
                self.assertIsNone(running["notice"])
                if heard:
                    self.hear(dog, back["commands"])
                    dog.resume()

    def test_pause_stops_audio_and_every_pause_gets_a_reply(self):
        self.ask()
        dog = self.dog()
        gid = dog.present()["commands"][0]["generation_id"]
        dog.handle_event({"type": "generation_complete", "generation_id": gid})
        first = dog.pause()
        self.assertEqual([c["type"] for c in first["commands"]], ["cancel_playback"])
        dog.confirm_notice(first["notice"]["notice_id"], "m1", first["notice"]["text_sha256"])
        self.assertIsNone(dog.status()["notice"])
        self.assertIsNotNone(dog.pause()["notice"])

    def test_paused_route_change_sends_nothing_by_text(self):
        self.ask()
        sent = []
        dog = self.dog(fallback=good_fallback(sent))
        dog.present()
        dog.pause()
        dog.handle_event(ROUTE_OFF)
        self.assertEqual([m["reply_kind"] for m in sent], ["notice"])

    def test_answering_ends_the_pause(self):
        self.ask()
        dog = self.dog()
        dog.present()
        dog.pause()
        self.log("pain_tolerate")
        self.stamp()
        self.assertEqual(
            self.spoken(dog.present()), [self.wording["pain_complaints"]]
        )

    def test_messages_say_the_place_is_saved(self):
        for text in wd.COPY.values():
            self.assertIn(wd.SAFE, text)
            self.assertIn("say resume", text.lower())


class UnavailableChannelTests(WatchdogTestBase):
    def test_no_channel_escalates_then_recovers_when_voice_returns(self):
        self.ask()
        dog = self.dog()
        dog.handle_event(ROUTE_OFF)
        dog.present()
        seen = [self.after(dog, 61)["status"] for _ in range(4)]
        self.assertEqual(seen, ["redelivered", "redelivered", "escalated", "escalated"])
        back = dog.handle_event(ROUTE_ON)
        self.assertEqual(self.spoken(back), [self.wording["pain_tolerate"]])
        self.assertTrue(self.hear(dog, back["commands"])["delivery"]["satisfied"])
        self.assertEqual(dog.status()["status"], "waiting")

    def test_voice_returning_gives_fresh_retries(self):
        self.ask()
        dog = self.dog()
        dog.handle_event(ROUTE_OFF)
        self.after(dog, 61)
        self.assertEqual(self.after(dog, 61)["attempts"], 2)
        dog.handle_event(ROUTE_ON)
        self.assertEqual(self.after(dog, 61)["status"], "redelivered")

    def test_silent_speaker_falls_back_to_text(self):
        self.ask()
        sent = []
        dog = self.dog(fallback=good_fallback(sent))
        dog.present()
        result = self.after(dog, 61)
        self.assertEqual([m["text"] for m in sent], [self.wording["pain_tolerate"]])
        self.assertEqual(self.spoken(result), [])
        self.assertEqual(self.owed_ids(), [])

    def test_failing_fallback_is_bounded(self):
        self.ask()
        calls = []

        def broken(request):
            calls.append(request["reply_kind"])
            raise OSError("synthetic network failure")

        dog = self.dog(fallback=broken)
        dog.handle_event(ROUTE_OFF)
        for _ in range(50):
            self.after(dog, 61)
        # 50 minutes of failures: tries thin out instead of stopping.
        self.assertLessEqual(calls.count("notice"), 6)
        self.assertLessEqual(calls.count("prompt"), FAST.delivery_retries + 1)
        self.assertIsNotNone(dog.status()["notice"])

    def test_stop_message_counts_only_with_proof(self):
        self.ask()
        dog = self.dog()
        notice = dog.pause()["notice"]
        for args in (("m1", "0" * 64), ("", notice["text_sha256"]), (None, notice["text_sha256"])):
            with self.assertRaises(wd.WatchdogError):
                dog.confirm_notice(notice["notice_id"], *args)
        self.assertIsNotNone(dog.status()["notice"])


class AuditRegressionTests(WatchdogTestBase):
    """Each test reproduces a defect found by the independent audit."""

    def bad_date_command(self):
        """A mistyped date is refused with no date, so it applies to any day."""
        proc = subprocess.run(
            [sys.executable, str(ROOT / "flow_runner.py"), "--date", "2026-13-40", "--next"],
            env=self.env, capture_output=True, text=True,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.stamp()

    def test_re_prompt_speaks_after_the_journal_is_lost(self):
        self.ask()
        for lost in (False, True):
            with self.subTest(lost=lost):
                dog = self.dog()
                self.hear(dog, dog.resume()["commands"])
                self.hear(dog, self.after(dog, 301)["commands"])
                if lost:
                    dog.journal.path.unlink()
                self.assertEqual(
                    self.spoken(self.after(dog, 301)), [self.wording["pain_tolerate"]]
                )

    def test_undated_refusal_does_not_silence_two_days(self):
        self.ask()
        other = "2026-12-28"
        subprocess.run(
            [sys.executable, str(ROOT / "flow_runner.py"), "--date", other, "--next"],
            env=self.env, check=True, capture_output=True,
        )
        self.bad_date_command()
        for date in (DATE, other):
            delivery = pc.TurnDelivery(self.store, date=date)
            dog = wd.Watchdog(self.store, date=date, delivery=delivery,
                              policy=FAST, clock=lambda: self.now)
            self.hear(dog, dog.present()["commands"])
            asked = []
            for _ in range(8):
                result = self.after(dog, 301)
                if result["status"] == "reprompted":
                    asked += self.spoken(result)
                    self.hear(dog, result["commands"])
            self.assertEqual(asked, [self.wording["pain_tolerate"]] * FAST.response_retries)

    def test_refused_command_does_not_end_a_pause_but_is_answered(self):
        self.ask()
        sent = []
        for fallback in (None, good_fallback(sent)):
            dog = self.dog(fallback=fallback)
            dog.present()
            dog.pause()
            self.bad_date_command()
            shown = dog.present()
            self.assertEqual((shown["status"], self.spoken(shown)), ("paused", []))
            if fallback:
                self.assertEqual(sent[-1]["reply_kind"], "refusal")
                self.assertEqual(shown["send"], [])
            else:
                self.assertIn("Fix:", shown["send"][0]["text"])
            result = self.after(dog, 61)
            self.assertEqual((result["status"], result["commands"]), ("paused", []))

    def test_stop_message_is_limited_and_claimed_once(self):
        self.ask()
        dogs = [self.dog(live=False) for _ in range(4)]
        given = [dogs[0].pause()["notice"]]
        for _ in range(12):
            self.now += 61
            given += [dog.tick()["notice"] for dog in dogs]
        self.assertEqual(sum(n is not None for n in given), FAST.delivery_retries + 1)
        self.assertIsNotNone(dogs[0].status()["notice"])

    def test_route_change_starts_nothing_while_the_journal_is_unusable(self):
        self.ask()
        dog = self.dog()
        dog.present()
        dog.pause()
        good = dog.journal.path.read_bytes()
        dog.journal.path.write_bytes(b"{bad\n")
        result = dog.handle_event(ROUTE_ON)
        self.assertEqual(self.spoken(result), [])
        self.assertFalse(result["ok"])
        dog.journal.path.write_bytes(good)
        self.assertEqual(dog.tick()["status"], "paused")
        self.assertEqual(self.spoken(dog.resume()), [self.wording["pain_tolerate"]])

    def test_re_prompt_after_silence_is_spoken_even_with_a_fallback(self):
        self.ask()
        sent = []
        dog = self.dog(fallback=good_fallback(sent))
        self.hear(dog, dog.present()["commands"])
        self.assertEqual(
            self.spoken(self.after(dog, 301)), [self.wording["pain_tolerate"]]
        )
        self.assertEqual(sent, [])

    def test_resume_with_only_a_refusal_repeats_it_then_says_what_to_do(self):
        self.bad_date_command()
        dog = self.dog(live=False)
        for _ in range(FAST.delivery_retries):
            self.after(dog, 61)
        self.assertEqual(self.after(dog, 61)["status"], "escalated")
        [refusal] = dog.resume()["send"]
        self.ledger.confirm(
            refusal["obligation_id"], channel="text", evidence_id="m1",
            text_sha256=refusal["text_sha256"],
        )
        for result in (self.dog().resume(), self.dog().pause()):
            self.assertFalse(result["ok"])
            self.assertEqual(result["problem"].count("Fix:"), 1)


    def test_long_outage_still_ends_with_the_stop_message(self):
        self.ask()
        working, sent = [False], []

        def channel(request):
            if not working[0]:
                raise OSError("synthetic outage")
            return good_fallback(sent)(request)

        dog = self.dog(fallback=channel)
        dog.handle_event(ROUTE_OFF)
        for _ in range(300):  # ssot-ok: loop count
            self.after(dog, 61)
        self.assertEqual(sent, [])
        working[0] = True
        for _ in range(120):  # ssot-ok: loop count
            self.after(dog, 61)
        self.assertEqual([m["text"] for m in sent], [wd.COPY["escalated"]])
        self.assertIsNone(dog.status()["notice"])

    def test_tick_answers_a_refusal_while_stopped(self):
        self.ask()
        for stop in ("pause", "escalate"):
            for live in (False, True):
                with self.subTest(stop=stop, live=live):
                    dog = self.dog(live=live)
                    dog.resume()
                    if stop == "pause":
                        dog.pause()
                    else:
                        for _ in range(3):
                            self.after(dog, 61)
                    self.bad_date_command()
                    seen = [self.after(dog, 61) for _ in range(10)]
                    self.assertEqual(len({r["status"] for r in seen}), 1)
                    texts = [item["text"] for r in seen for item in r["send"]]
                    self.assertEqual(len(texts), FAST.delivery_retries + 1)
                    self.assertTrue(all("Fix:" in text for text in texts))

    def test_waiting_prompt_never_starts_during_another_hosts_pause(self):
        def queued_by_route(dog):
            dog.handle_event(ROUTE_OFF)
            dog.present()
            return [ROUTE_ON]

        def queued_by_speech(dog):
            dog.handle_event(SPEECH)
            dog.present()
            return [SILENCE]

        def cut_off_by_noise(dog):
            dog.present()
            dog.handle_event(NOISE)
            return [SILENCE]

        def generating(dog):
            gid = dog.present()["commands"][0]["generation_id"]
            return [{"type": "generation_complete", "generation_id": gid}]

        for wait in (queued_by_route, queued_by_speech, cut_off_by_noise, generating):
            with self.subTest(wait.__name__):
                self.setUp()
                self.ask()
                dog = self.dog()
                events = wait(dog)
                self.dog(live=False).pause()
                for event in events:
                    types = {c["type"] for c in dog.handle_event(event)["commands"]}
                    self.assertFalse(types & {"start_generation", "play"}, types)
                self.assertEqual(
                    self.spoken(dog.resume()), [self.wording["pain_tolerate"]]
                )

    def test_voice_failure_during_another_hosts_pause_sends_nothing(self):
        for kind in ("generation_failed", "playback_failed"):
            for stop in ("pause", "damage"):
                with self.subTest(kind=kind, stop=stop):
                    self.setUp()
                    self.ask()
                    sent = []
                    dog = self.dog(fallback=good_fallback(sent))
                    gid = dog.present()["commands"][0]["generation_id"]
                    if kind == "playback_failed":
                        dog.handle_event({"type": "generation_complete", "generation_id": gid})
                    good = dog.journal.path.read_bytes()
                    if stop == "pause":
                        self.dog(live=False).pause()
                    else:
                        dog.journal.path.write_bytes(b"{bad\n")
                    dog.handle_event({"type": kind, "generation_id": gid})
                    self.assertEqual(sent, [])
                    if stop == "damage":
                        dog.journal.path.write_bytes(good)
                        self.after(dog, 61)
                        self.assertEqual(
                            [m["text"] for m in sent], [self.wording["pain_tolerate"]]
                        )

    def test_refusal_still_arrives_after_an_outage(self):
        """Refused before or during a stop; the channel comes back much later."""
        for refused_first in (True, False):
            with self.subTest(refused_first=refused_first):
                self.setUp()
                self.ask()
                working, sent = [False], []

                def channel(request, working=working, sent=sent):
                    if not working[0]:
                        raise OSError("synthetic outage")
                    return good_fallback(sent)(request)

                dog = self.dog(fallback=channel)
                self.hear(dog, dog.present()["commands"])
                if refused_first:
                    self.bad_date_command()
                    for _ in range(FAST.delivery_retries + 1):
                        self.after(dog, 61)
                dog.pause()
                if not refused_first:
                    self.bad_date_command()
                for _ in range(200):
                    self.after(dog, 61)
                working[0] = True
                for _ in range(120):  # ssot-ok: loop count
                    self.after(dog, 61)
                self.assertEqual(
                    sorted(m["reply_kind"] for m in sent), ["notice", "refusal"]
                )

    def test_channel_with_unusable_proof_stays_within_the_limit(self):
        proofs = (
            None, True, {"confirmed": False},
            {"confirmed": True, "message_id": "m1", "text_sha256": "0" * 64},
            {"confirmed": True, "message_id": None},
        )
        for proof in proofs:
            with self.subTest(proof):
                self.setUp()
                self.ask()
                sent = []
                dog = self.dog(
                    fallback=lambda r, sent=sent, proof=proof: (sent.append(r["reply_kind"]), proof)[1]
                )
                self.hear(dog, dog.present()["commands"])
                dog.pause()
                self.bad_date_command()
                for _ in range(100):
                    self.now += 61
                    dog.tick()
                limit = FAST.delivery_retries + 1
                self.assertEqual(
                    (sent.count("notice"), sent.count("refusal")), (limit, limit)
                )

    def test_queued_prompt_waits_while_the_journal_is_unusable(self):
        self.ask()
        dog = self.dog()
        dog.handle_event(ROUTE_OFF)
        dog.present()
        good = dog.journal.path.read_bytes()
        dog.journal.path.write_bytes(b"{bad\n")
        self.assertEqual(self.spoken(dog.handle_event(ROUTE_ON)), [])
        dog.journal.path.write_bytes(good)
        self.assertEqual(
            self.spoken(self.after(dog, 61)), [self.wording["pain_tolerate"]]
        )


class JournalTests(WatchdogTestBase):
    def test_restart_keeps_timers_limits_and_pause(self):
        """A new process at every step behaves exactly like one long process."""
        def run(restart):
            self.setUp()
            self.ask()
            dog = self.dog()
            self.hear(dog, dog.present()["commands"])
            seen = []
            for step in range(30):
                if restart:
                    dog = self.dog()
                result = self.after(dog, 50)
                seen.append((result["status"], result["attempts"], result["due_in"]))
                if self.spoken(result):
                    self.hear(dog, result["commands"])
                if step == 24:
                    dog.resume()
            return seen

        self.assertEqual(run(restart=False), run(restart=True))

    def test_line_cut_off_by_a_crash_is_ignored_and_repaired(self):
        self.ask()
        dog = self.dog(live=False)
        self.after(dog, 61)
        path = dog.journal.path
        whole = path.read_bytes()
        path.write_bytes(whole + b'{"event": "redeli')
        self.assertEqual(dog.status()["attempts"], 1)
        self.after(dog, 61)
        self.assertTrue(path.read_bytes().startswith(whole))
        self.assertEqual(dog.status()["attempts"], 2)

    def test_unusable_journal_never_nags_or_blocks_voice(self):
        self.ask()
        dog = self.dog()
        gid = dog.present()["commands"][0]["generation_id"]
        dog.handle_event({"type": "generation_complete", "generation_id": gid})
        path = dog.journal.path
        good = path.read_bytes()
        for bad in (b"{bad\n", b"\xff\xfe\n", b"[]\n", b'{"event": 1}\n'):
            with self.subTest(bad):
                path.write_bytes(bad)
                for _ in range(3):
                    result = self.after(dog, 61)
                    self.assertEqual(result["status"], "cannot_read_state")
                    self.assertEqual(result["commands"], [])
                    self.assertEqual(result["problem"].count("Fix:"), 1)
                path.write_bytes(good)
        path.write_bytes(b"{bad\n")
        result = dog.handle_event(SPEECH)
        self.assertIn("cancel_playback", [c["type"] for c in result["commands"]])
        self.assertFalse(result["ok"])

    def test_clock_moving_back_never_stops_a_timer(self):
        self.ask()
        dog = self.dog()
        self.hear(dog, dog.present()["commands"])
        self.now -= 10**6
        self.assertEqual(dog.tick()["status"], "waiting")
        self.assertEqual(self.after(dog, 301)["status"], "reprompted")

    def test_two_hosts_act_once(self):
        self.ask()
        first, second = self.dog(live=False), self.dog(live=False)
        self.now += 61
        self.assertEqual(
            [first.tick()["status"], second.tick()["status"]], ["redelivered", "waiting"]
        )

    def test_journal_holds_no_question_or_answer_text(self):
        self.log("pain_tolerate", "SYNTHETIC-SECRET-WORDS")
        self.stamp()
        dog = self.dog()
        self.hear(dog, dog.present()["commands"])
        self.after(dog, 301)
        dog.pause()
        journal = dog.journal.path.read_text()
        for text in ("SYNTHETIC-SECRET-WORDS", *self.wording.values()):
            self.assertNotIn(text, journal)

    def test_invalid_policy_is_refused(self):
        for bad in ({"delivery_wait": 0}, {"response_wait": float("nan")},
                    {"delivery_retries": -1}, {"response_retries": 1.5}):
            with self.subTest(bad), self.assertRaises(wd.WatchdogError):
                wd.Policy(**bad)


class NoAnswerStateTests(WatchdogTestBase):
    def test_random_sessions_never_touch_answers_or_position(self):
        """The runner's own view is the judge, before and after."""
        self.log("pain_tolerate")
        self.stamp()
        files = self.answers_state()
        position = json.loads(self.runner("--status").stdout)["next"]
        self.stamp()
        for seed in range(40):
            rng = random.Random(seed)
            for path in self.store.state_dir.glob("operations-*.jsonl"):
                path.unlink()
            self.store._save_map(ro.CONFIRMATIONS_FILE, {})
            flaky = lambda r, rng=rng: good_fallback([])(r) if rng.random() < 0.3 else None  # noqa: E731
            dog = self.dog(fallback=flaky)
            for _ in range(30):
                act = rng.choice(["tick"] * 5 + ["hear", "pause", "resume", "present",
                                 "restart", SPEECH, NOISE, SILENCE, ROUTE_OFF, ROUTE_ON])
                self.now += rng.choice([1, 61, 301])
                if act == "restart":
                    dog = self.dog(fallback=flaky)
                    continue
                if act == "hear":
                    prompt = dog.delivery.adapter.snapshot()
                    active = prompt["prompts"].get(prompt["active_prompt_id"] or "")
                    if active and active["status"] == "generating":
                        self.hear(dog, [{"type": "start_generation",
                                         "generation_id": active["generation_id"]}])
                    continue
                result = dog.handle_event(act) if isinstance(act, dict) else getattr(dog, act)()
                self.assertTrue(result["ok"], (seed, act, result["problem"]))
                for text in self.spoken(result):
                    self.assertEqual(text, self.wording["pain_complaints"])
        self.assertEqual(self.answers_state(), files)
        self.assertEqual(json.loads(self.runner("--status").stdout)["next"], position)


class CommandLineTests(WatchdogTestBase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "flow/watchdog.py"), "--answers-dir",
             str(self.answers), "--date", DATE, *args],
            env=self.env, capture_output=True, text=True,
        )

    def test_text_host_flow(self):
        self.runner("--next")
        self.assertEqual(json.loads(self.run_cli("status").stdout)["status"], "waiting")
        due = json.loads(self.run_cli("tick", "--delivery-wait", "0.001").stdout)
        self.assertEqual(due["send"][0]["text"], self.wording["pain_tolerate"])
        self.assertEqual(
            json.loads(self.run_cli("pause").stdout)["notice"]["kind"], "paused_by_user"
        )
        self.assertEqual(json.loads(self.run_cli("tick").stdout)["status"], "paused")
        notice = json.loads(self.run_cli("status").stdout)["notice"]
        proof = ("confirm-notice", "--notice-id", notice["notice_id"],
                 "--text-sha256", notice["text_sha256"])
        self.assertEqual(self.run_cli(*proof).returncode, 1)
        confirmed = json.loads(self.run_cli(*proof, "--message-id", "m1").stdout)
        self.assertIsNone(confirmed["notice"])
        back = json.loads(self.run_cli("resume").stdout)
        self.assertEqual(back["send"][0]["text"], self.wording["pain_tolerate"])

    def test_refusals_name_one_fix(self):
        for args in (("pause",), ("status", "--date", "2026-13-99"),
                     ("tick", "--response-wait", "0")):
            with self.subTest(args):
                proc = self.run_cli(*args)
                self.assertEqual(proc.returncode, 1)
                self.assertEqual(proc.stderr.count("Fix:"), 1)
                self.assertNotIn("Traceback", proc.stderr)


# The shared base class carries no tests of its own; keep it out of discovery.
del DeliveryTestBase

if __name__ == "__main__":
    unittest.main()
