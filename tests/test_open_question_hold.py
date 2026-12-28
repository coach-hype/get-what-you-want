"""Acceptance tests for COA-1419 open-question hold and adaptive endpointing.

Every answer here is synthetic and lives in a fresh temporary directory under a
fake HOME; tests never read live answers. They prove:
  - the turn-end silence threshold comes from the SSOT endpointing rules and a
    host may lengthen it but never shorten it;
  - a pause under the computed threshold closes nothing, and an interrupted
    question comes back through resume and a watchdog tick;
  - meta, control and design talk leave the open question, its position and its
    remaining slots unchanged;
  - the owed reply names the exact open question and cannot be satisfied by a
    different question;
  - late additions use explicit key and slot, preserve original bytes and
    position, and land on the named slot.
"""
import copy
import json
import math
import os
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import get_args
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import playback_confirmation as pc  # noqa: E402
import registry as registry_mod  # noqa: E402
import repair_amend as ra  # noqa: E402
import reply_obligations as ro  # noqa: E402
import voice_adapter as va  # noqa: E402
import watchdog as wd  # noqa: E402
from ssot import loader  # noqa: E402
from ssot.models import TurnType  # noqa: E402
from tests.test_store import StoreCase, DAY  # noqa: E402

FAST = wd.Policy(
    delivery_wait=60,
    delivery_retries=2,
    response_wait=300,  # ssot-ok: test policy
    response_retries=2,
)


class HoldCase(StoreCase):
    """Temporary answers, config, registry, and command helpers."""

    def setUp(self):
        super().setUp()
        os.environ.pop(ro.STATE_DIR_ENV, None)
        self.registry = registry_mod.load_registry(ROOT)
        self.questions = {
            q["key"]: q
            for phase in self.registry["phases"]
            for q in phase["questions"]
        }
        self.wording = {
            key: q["question"] for key, q in self.questions.items()
        }
        self.store = ro.ObligationStore(self.answers)
        self.ledger = pc.ConfirmationLedger(self.store)

    def prep_file(self, name, content):
        path = self.tmp / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    def runner(self, *args, ok=True):
        proc = self.run_tool("flow_runner.py", "--date", DAY, *args)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc

    def repair_cli(self, *args, ok=True):
        proc = self.run_tool(
            "flow/repair_amend.py",
            "--answers-dir", str(self.answers),
            "--date", DAY,
            *args,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc

    def meta_cli(self, *args, ok=True):
        proc = self.run_tool(
            "flow/meta_router.py",
            "--answers-dir", str(self.answers),
            "--date", DAY,
            *args,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc

    def write_utterance(self, text):
        return self.prep_file(
            f"utterance-{len(list(self.tmp.iterdir()))}.txt", text
        )

    def route(self, utterance, *, execute=False):
        args = ["route", "--utterance-file", self.write_utterance(utterance)]
        if execute:
            args.append("--execute")
        return json.loads(self.meta_cli(*args).stdout)

    def answer_bytes(self):
        path = self.answers / f"answers-{DAY}.md"
        return path.read_bytes() if path.exists() else b""

    def state(self):
        return ra.effective_state(self.answers, DAY)

    def position(self):
        return self.state()["position"]

    def next_payload(self):
        return json.loads(self.runner("--next").stdout)

    def log(self, key, content="synthetic answer"):
        path = self.prep_file(f"answer-{key}.txt", content)
        return json.loads(
            self.runner("--log", key, "--answer-file", path).stdout
        )

    def partial(self, key, slot, content, late=False):
        path = self.prep_file(f"fragment-{len(list(self.tmp.iterdir()))}.txt",
                              content)
        args = ["--partial", key, "--slot", slot, "--answer-file", path]
        if late:
            args.append("--late")
        return json.loads(self.runner(*args).stdout)


class ThresholdTests(StoreCase):
    """The silence wait is worked out from the SSOT endpointing rules."""

    def setUp(self):
        super().setUp()
        self.registry = registry_mod.load_registry(ROOT)
        self.rules = loader.load_config().endpointing
        self.adapter = va.VoiceAdapter(registry=self.registry)

    def expected(self, rules, turn_type, capacity_mode="FULL",
                 dysfluency=False):
        if capacity_mode == "REST":
            return rules.max_ms
        wait = rules.base_ms
        if turn_type == "reflection":
            wait *= rules.reflection_multiplier
        elif turn_type == "assent":
            wait *= rules.assent_multiplier
        if capacity_mode in ("LIGHT", "MINIMUM"):
            wait *= rules.low_capacity_multiplier
        if dysfluency:
            wait += rules.dysfluency_extension_ms
        return min(max(round(wait), rules.min_ms), rules.max_ms)

    def test_table_cases_derive_from_config(self):
        rules = self.rules
        self.assertEqual(
            self.adapter.endpoint_threshold_ms("check_in"), rules.base_ms
        )
        self.assertEqual(
            self.adapter.endpoint_threshold_ms("check_in", dysfluency=True),
            self.expected(rules, "check_in", dysfluency=True),
        )
        self.assertEqual(
            self.adapter.endpoint_threshold_ms("reflection"),
            self.expected(rules, "reflection"),
        )
        reflection_light_raw = round(
            rules.base_ms
            * rules.reflection_multiplier
            * rules.low_capacity_multiplier
        )
        if reflection_light_raw > rules.max_ms:
            self.assertEqual(
                self.adapter.endpoint_threshold_ms("reflection", "LIGHT"),
                rules.max_ms,
            )
        reflection_min_dys_raw = round(
            rules.base_ms
            * rules.reflection_multiplier
            * rules.low_capacity_multiplier
            + rules.dysfluency_extension_ms
        )
        if reflection_min_dys_raw > rules.max_ms:
            self.assertEqual(
                self.adapter.endpoint_threshold_ms(
                    "reflection", "MINIMUM", True
                ),
                rules.max_ms,
            )
        self.assertEqual(
            self.adapter.endpoint_threshold_ms("assent"),
            self.expected(rules, "assent"),
        )
        for turn_type in get_args(TurnType):
            self.assertEqual(
                self.adapter.endpoint_threshold_ms(turn_type, "REST"),
                rules.max_ms,
            )

    def test_night_before_turn_uses_reflection_wait(self):
        phase = next(
            p for p in self.registry["phases"] if p["phase"] == "night_before"
        )
        key = phase["questions"][0]["key"]
        adapter = va.VoiceAdapter(registry=self.registry)
        envelope = va._synthetic_envelope(self.registry, key)
        result = adapter.handle_event({"type": "turn", "envelope": envelope})
        turn_type = self.rules.turn_type_by_phase.night_before
        self.assertEqual(turn_type, "reflection")
        self.assertEqual(result["payload"]["turn_type"], turn_type)
        expected = adapter.endpoint_threshold_ms(turn_type)
        self.assertEqual(
            result["payload"]["endpoint_silence_ms"], expected
        )
        self.assertEqual(adapter.endpoint_silence_ms, expected)
        rec = adapter.prompt(result["payload"]["prompt_id"])
        self.assertEqual(rec["turn_type"], turn_type)
        self.assertEqual(rec["endpoint_silence_ms"], expected)

    def test_shorter_host_value_refused_and_longer_kept(self):
        shortest = self.adapter.endpoint_threshold_ms("check_in")
        for bad in (shortest - 1, True, "long"):
            with self.subTest(bad=bad), self.assertRaises(
                va.VoiceAdapterError
            ):
                va.VoiceAdapter(
                    registry=self.registry, endpoint_silence_ms=bad
                )
        with self.assertRaises(va.VoiceAdapterError) as caught:
            va.VoiceAdapter(
                registry=self.registry, endpoint_silence_ms=shortest - 1
            )
        self.assertIn("a shorter wait would cut the person off",
                      str(caught.exception))
        longer = shortest + 1
        adapter = va.VoiceAdapter(
            registry=self.registry, endpoint_silence_ms=longer
        )
        self.assertEqual(adapter.endpoint_silence_ms, longer)
        daytime = next(
            p for p in self.registry["phases"] if p["phase"] == "daytime"
        )
        envelope = va._synthetic_envelope(
            self.registry, daytime["questions"][0]["key"]
        )
        result = adapter.handle_event({"type": "turn", "envelope": envelope})
        self.assertEqual(result["payload"]["endpoint_silence_ms"], longer)

    def test_changed_base_ms_in_config_copy_changes_result(self):
        old_base = self.rules.base_ms
        new_base = old_base + 100
        self.assertLessEqual(new_base, self.rules.max_ms)
        self.config["endpointing"]["base_ms"] = new_base
        self.save_config()
        loader.clear_cache()
        changed = va.VoiceAdapter(registry=self.registry)
        self.assertEqual(changed.endpoint_threshold_ms("check_in"), new_base)
        self.assertNotEqual(
            changed.endpoint_threshold_ms("check_in"), old_base
        )


class PauseTests(HoldCase):
    """A short pause closes nothing, and an interrupted question comes back."""

    def setUp(self):
        super().setUp()
        self.now = datetime(2030, 1, 1, tzinfo=timezone.utc).timestamp()
        patcher = mock.patch.object(
            ro,
            "utc_now",
            lambda: datetime.fromtimestamp(
                int(self.now), timezone.utc
            ).isoformat(),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def stamp(self):
        for name, field in (
            ("receipts.json", "recorded_at"),
            ("obligations.json", "created_at"),
        ):
            records = self.store._read_map(name)
            for record in records.values():
                if not record[field].startswith("2030"):
                    record[field] = ro.utc_now()
            self.store._save_map(name, records)

    def test_silence_one_frame_short_emits_no_endpoint(self):
        adapter = va.VoiceAdapter(registry=self.registry)
        envelope = va._synthetic_envelope(self.registry, "pain_tolerate")
        adapter.handle_event({"type": "turn", "envelope": envelope})
        threshold = adapter.endpoint_silence_ms
        frame_ms = 20
        frames = math.ceil(threshold / frame_ms)
        adapter.handle_event(
            {
                "type": "speech_start",
                "duration_ms": adapter.min_speech_ms,
            }
        )
        for _ in range(frames - 1):
            result = adapter.handle_event(
                {
                    "type": "audio_frame",
                    "speech": False,
                    "duration_ms": frame_ms,
                }
            )
        self.assertNotIn(
            "endpoint", [c["type"] for c in result["commands"]]
        )
        final = adapter.handle_event(
            {
                "type": "audio_frame",
                "speech": False,
                "duration_ms": frame_ms,
            }
        )
        self.assertIn("endpoint", [c["type"] for c in final["commands"]])

    def test_barge_in_then_resume_brings_back_exact_question(self):
        self.runner("--next")
        self.stamp()
        delivery = pc.TurnDelivery(self.store, date=DAY)
        shown = delivery.present()
        started = [
            c for c in shown["commands"] if c["type"] == "start_generation"
        ]
        self.assertEqual(
            [c["text"] for c in started],
            [self.wording["pain_tolerate"]],
        )
        gid = started[0]["generation_id"]
        delivery.handle_event(
            {"type": "generation_complete", "generation_id": gid}
        )
        delivery.handle_event(
            {
                "type": "speech_start",
                "duration_ms": delivery.adapter.min_speech_ms,
            }
        )
        frames = math.ceil(delivery.adapter.endpoint_silence_ms / 20)
        result = None
        for _ in range(frames):
            result = delivery.handle_event(
                {
                    "type": "audio_frame",
                    "speech": False,
                    "duration_ms": 20,
                }
            )
        self.assertIn("endpoint", [c["type"] for c in result["commands"]])
        self.assertEqual(len(self.ledger.owed(DAY)), 1)
        again = delivery.resume()
        restarted = [
            c for c in again["commands"] if c["type"] == "start_generation"
        ]
        self.assertEqual(
            [c["text"] for c in restarted],
            [self.wording["pain_tolerate"]],
        )

    def test_watchdog_tick_after_response_wait_asks_same_question(self):
        self.runner("--next")
        self.stamp()
        delivery = pc.TurnDelivery(self.store, date=DAY)
        dog = wd.Watchdog(
            self.store,
            date=DAY,
            delivery=delivery,
            policy=FAST,
            clock=lambda: self.now,
        )
        heard = dog.present()
        gid = next(
            c["generation_id"]
            for c in heard["commands"]
            if c["type"] == "start_generation"
        )
        dog.handle_event(
            {"type": "generation_complete", "generation_id": gid}
        )
        dog.handle_event(
            {"type": "playback_finished", "generation_id": gid}
        )
        self.now += FAST.response_wait + 1
        result = dog.tick()
        self.assertEqual(result["status"], "reprompted")
        spoken = [
            c["text"]
            for c in result["commands"]
            if c["type"] == "start_generation"
        ]
        self.assertEqual(spoken, [self.wording["pain_tolerate"]])


class HoldTests(HoldCase):
    """Meta, control, and design talk leave the open slot unchanged."""

    def slot_counts(self, state, key="pain_complaints"):
        slots = state["partials"].get(key, {}).get("slots", {})
        return {name: len(fragments) for name, fragments in slots.items()}

    def test_meta_and_control_leave_open_question_and_slot_unchanged(self):
        self.log("pain_tolerate", "synthetic answer one")
        self.partial(
            "pain_complaints", "complaints", "synthetic complaint one"
        )
        before_bytes = self.answer_bytes()
        start_state = self.state()
        start_pos = start_state["position"]
        start_partials = copy.deepcopy(start_state["partials"])
        start_counts = self.slot_counts(start_state)
        start_next = self.next_payload()
        self.assertEqual(start_next["next_key"], "pain_complaints")
        remaining = start_next["slot_progress"]["remaining_text"]
        utterances = (
            ("what's left?", "control"),
            ("why are you asking me this?", "meta"),
            ("design talk", "design_talk"),
        )
        for utterance, expected_intent in utterances:
            result = self.route(utterance)
            self.assertEqual(result["intent"], expected_intent, utterance)
            self.assertTrue(result["position_unchanged"], utterance)
            self.assertFalse(result["answer_written"], utterance)
            self.assertFalse(result["fills_answer_slot"], utterance)
            state = self.state()
            self.assertEqual(state["position"], start_pos)
            self.assertEqual(state["position"]["next_key"], "pain_complaints")
            self.assertEqual(state["partials"], start_partials)
            self.assertEqual(self.slot_counts(state), start_counts)
            nxt = self.next_payload()
            self.assertEqual(nxt["next_key"], "pain_complaints")
            self.assertEqual(
                nxt["next_question"],
                self.questions["pain_complaints"]["question"],
            )
            self.assertEqual(
                nxt["slot_progress"]["remaining_text"], remaining
            )
            self.assertEqual(self.answer_bytes(), before_bytes)
        for utterance, expected_paused in (("pause", True), ("resume", False)):
            result = self.route(utterance, execute=True)
            self.assertEqual(result["intent"], "control")
            self.assertEqual(result["flow_paused"], expected_paused)
            self.assertTrue(result["position_unchanged"])
            state = self.state()
            self.assertEqual(state["position"], start_pos)
            self.assertEqual(state["partials"], start_partials)
            self.assertEqual(self.slot_counts(state), start_counts)
            nxt = self.next_payload()
            self.assertEqual(nxt["next_key"], "pain_complaints")
            self.assertEqual(
                nxt["slot_progress"]["remaining_text"], remaining
            )
            self.assertEqual(self.answer_bytes(), before_bytes)


class ObligationTests(HoldCase):
    """The owed reply names the open slot's exact question and cannot be
    satisfied by a reply for a different question."""

    def test_owed_reply_names_exact_open_question_and_other_reply_does_not_satisfy(self):
        self.log("pain_tolerate", "synthetic answer one")
        self.partial(
            "pain_complaints", "complaints", "synthetic complaint one"
        )
        question = self.questions["pain_complaints"]
        owed = self.ledger.owed(DAY)
        self.assertEqual(len(owed), 1)
        item = owed[0]
        action = item["reply"]["turn_envelope"]["next_action"]
        self.assertEqual(action["id"], question["id"])
        self.assertEqual(action["key"], question["key"])
        self.assertEqual(action["question"], question["question"])
        self.assertEqual(item["text"], question["question"])
        snapshot = self.store.snapshot()
        obligation = next(
            o for o in snapshot["obligations"]
            if o["obligation_id"] == item["obligation_id"]
        )
        self.assertEqual(
            obligation["commit"]["question_id"], question["id"]
        )
        self.assertEqual(obligation["commit"]["key"], question["key"])
        self.assertEqual(obligation["commit"]["slot"], "complaints")
        receipt = next(
            r for r in snapshot["receipts"]
            if r["receipt_id"] == obligation["receipt_id"]
        )
        self.assertEqual(receipt["commit"]["question_id"], question["id"])
        self.assertEqual(receipt["commit"]["key"], question["key"])
        self.assertEqual(receipt["commit"]["slot"], "complaints")

        other_envelope = va._synthetic_envelope(
            self.registry, "pain_behavior"
        )
        recorded = self.store.record_turn(
            date=DAY,
            mode="next",
            payload={"turn_envelope": other_envelope},
            position=1,
        )
        other = recorded["obligation"]
        other_text = pc.reply_text(other["reply"])
        self.assertNotEqual(other_text, question["question"])
        self.assertNotEqual(
            other["obligation_id"], item["obligation_id"]
        )
        self.ledger.confirm(
            other["obligation_id"],
            channel="text",
            evidence_id="msg-1",
            text_sha256=va.sha256_text(other_text),
        )
        after = self.store.snapshot()
        self.assertIn(
            other["obligation_id"], after["satisfied_obligation_ids"]
        )
        self.assertNotIn(
            item["obligation_id"], after["satisfied_obligation_ids"]
        )
        still_owed = self.ledger.owed(DAY)
        self.assertEqual(
            [i["obligation_id"] for i in still_owed],
            [item["obligation_id"]],
        )
        self.assertEqual(still_owed[0]["text"], question["question"])
        still_action = still_owed[0]["reply"]["turn_envelope"]["next_action"]
        self.assertEqual(
            (
                still_action["id"],
                still_action["key"],
                still_action["question"],
            ),
            (question["id"], question["key"], question["question"]),
        )
        with self.assertRaises(pc.ConfirmationError):
            self.ledger.confirm(
                item["obligation_id"],
                channel="text",
                evidence_id="msg-2",
                text_sha256=va.sha256_text(other_text),
            )


class LateTests(HoldCase):
    """Late additions use explicit key and slot and preserve history."""

    def test_late_partial_on_skipped_slot_question_files_on_slot(self):
        self.log("pain_tolerate", "synthetic answer one")
        self.runner("--skip", "pain_complaints")
        before = self.answer_bytes()
        pos = self.position()
        self.assertEqual(pos["next_key"], "pain_behavior")
        out = self.partial(
            "pain_complaints",
            "complaints",
            "synthetic late complaint one",
            late=True,
        )
        self.assertIn("(late)", out["partial_logged"])
        after = self.answer_bytes()
        self.assertTrue(after.startswith(before))
        state = self.state()
        self.assertEqual(state["position"], pos)
        slots = state["partials"]["pain_complaints"]["slots"]
        self.assertEqual(
            slots["complaints"], ["synthetic late complaint one"]
        )

    def test_amend_slot_changes_only_that_slot_and_keeps_bytes(self):
        self.log("pain_tolerate", "synthetic answer one")
        self.partial(
            "pain_complaints", "complaints", "synthetic complaint one"
        )
        self.partial(
            "pain_complaints", "unchanged", "synthetic unchanged"
        )
        before = self.answer_bytes()
        pos = self.position()
        fixed = self.prep_file(
            "fixed-fragment.txt", "synthetic complaint corrected"
        )
        proc = self.repair_cli(
            "amend",
            "--key", "pain_complaints",
            "--slot", "complaints",
            "--answer-file", fixed,
            "--reason", "fix a misheard word",
        )
        result = json.loads(proc.stdout)
        self.assertTrue(result["original_bytes_preserved"])
        self.assertTrue(result["position_unchanged"])
        self.assertTrue(self.answer_bytes().startswith(before))
        self.assertEqual(self.position(), pos)
        effective = json.loads(
            self.repair_cli(
                "effective", "--key", "pain_complaints"
            ).stdout
        )
        slots = effective["partials"]["slots"]
        self.assertEqual(
            slots["complaints"], ["synthetic complaint corrected"]
        )
        self.assertEqual(slots["unchanged"], ["synthetic unchanged"])

    def test_late_log_on_logged_key_refused_naming_amend(self):
        self.log("pain_tolerate", "synthetic answer one")
        before = self.answer_bytes()
        late = self.prep_file("late-answer.txt", "synthetic late answer")
        proc = self.runner(
            "--log", "pain_tolerate", "--late", "--answer-file", late,
            ok=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn("flow/repair_amend.py", proc.stderr)
        self.assertRegex(proc.stderr, r"repair_amend\.py .*amend")
        self.assertIn("reopen", proc.stderr)
        self.assertEqual(proc.stderr.count("Fix:"), 1)
        self.assertNotIn("edit the answers file manually", proc.stderr)
        self.assertEqual(self.answer_bytes(), before)


class ScenarioTest(HoldCase):
    """Three branching turns, a pause, then a late addition."""

    def test_branching_answer_pause_and_late_addition_keep_open_question(self):
        self.log("pain_tolerate", "synthetic answer one")
        turns = (
            ("my back hurts most days", "answer", "synthetic complaint one"),
            ("why are you asking me this?", "meta", None),
            ("I keep putting off sleep too", "answer",
             "synthetic complaint two"),
        )
        for utterance, expected_intent, fragment in turns:
            result = self.route(utterance)
            self.assertEqual(result["intent"], expected_intent, utterance)
            self.assertTrue(result["position_unchanged"], utterance)
            self.assertEqual(
                self.position()["next_key"], "pain_complaints", utterance
            )
            if fragment is not None:
                self.partial("pain_complaints", "complaints", fragment)

        paused = self.route("pause", execute=True)
        self.assertTrue(paused["flow_paused"])
        self.assertTrue(paused["position_unchanged"])
        self.assertEqual(self.position()["next_key"], "pain_complaints")
        resumed = self.route("resume", execute=True)
        self.assertFalse(resumed["flow_paused"])
        self.assertTrue(resumed["position_unchanged"])

        before = self.answer_bytes()
        pos = self.position()
        late_fragment = "synthetic complaint three added late"
        self.partial(
            "pain_complaints", "complaints", late_fragment, late=True
        )
        after = self.answer_bytes()
        self.assertTrue(after.startswith(before))
        state = self.state()
        self.assertEqual(state["position"], pos)
        self.assertEqual(state["position"]["next_key"], "pain_complaints")
        slots = state["partials"]["pain_complaints"]["slots"]
        self.assertEqual(
            slots["complaints"],
            [
                "synthetic complaint one",
                "synthetic complaint two",
                late_fragment,
            ],
        )
        self.assertEqual(slots.get("unchanged", []), [])

        question = self.questions["pain_complaints"]
        nxt = self.next_payload()
        self.assertEqual(nxt["next_key"], question["key"])
        self.assertEqual(nxt["next_question"], question["question"])
        remaining = nxt["slot_progress"]["remaining_text"]
        self.assertNotIn("complaints", remaining)
        self.assertIn("unchanged", remaining)
        owed = self.ledger.owed(DAY)
        self.assertTrue(owed)
        latest = owed[-1]
        self.assertEqual(latest["text"], question["question"])
        action = latest["reply"]["turn_envelope"]["next_action"]
        self.assertEqual(
            (action["id"], action["key"], action["question"]),
            (question["id"], question["key"], question["question"]),
        )


if __name__ == "__main__":
    unittest.main()
