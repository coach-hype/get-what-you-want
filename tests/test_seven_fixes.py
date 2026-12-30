"""Unit tests for the seven fixes, each with fresh synthetic inputs."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import meta_router  # noqa: E402
import registry as registry_mod  # noqa: E402
import repair_amend as ra  # noqa: E402
import reply_obligations as ro  # noqa: E402
import voice_adapter as va  # noqa: E402
from ssot import loader  # noqa: E402
from tests.test_store import DAY, StoreCase  # noqa: E402

DAY2 = "2026-12-28"


class SevenFixesCase(StoreCase):
    def setUp(self):
        super().setUp()
        import os
        os.environ.pop(ro.STATE_DIR_ENV, None)

    def text_file(self, name, text):
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def ledger(self, *args):
        proc = self.run_tool(
            "flow/commitment_ledger.py", "--answers-dir", str(self.answers),
            *args,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def ledger_refused(self, *args):
        proc = self.run_tool(
            "flow/commitment_ledger.py", "--answers-dir", str(self.answers),
            *args,
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertTrue(proc.stderr.startswith("REFUSED:"), proc.stderr)
        return proc.stderr


class LeadingFillerTests(SevenFixesCase):
    def test_question_about_system_with_leading_filler_is_meta_control(self):
        self.assertEqual(meta_router.classify("um what's left?")[:2],
                         ("control", "status"))
        self.assertEqual(meta_router.classify("well why are you asking this?")[:2],
                         ("meta", "explain"))
        self.assertEqual(meta_router.classify("uh I feel stuck today")[:2],
                         ("answer", None))


class TurnEndTests(SevenFixesCase):
    def test_silence_frames_never_end_a_turn_but_speech_stop_does(self):
        registry = registry_mod.load_registry(ROOT)
        config = loader.load_config()
        self.assertEqual(set(type(config.endpointing).model_fields),
                         {"min_speech_ms"})
        adapter = va.VoiceAdapter(registry=registry)
        self.assertFalse(hasattr(adapter, "endpoint_threshold_ms"))
        envelope = va._synthetic_envelope(registry, "pain_tolerate")
        adapter.handle_event({"type": "turn", "envelope": envelope})
        adapter.handle_event({"type": "speech_start"})
        for _ in range(250):
            result = adapter.handle_event(
                {"type": "audio_frame", "speech": False, "duration_ms": 20})
            self.assertNotIn("endpoint",
                             [c["type"] for c in result["commands"]])
        stopped = adapter.handle_event({"type": "speech_stop"})
        self.assertEqual([c["type"] for c in stopped["commands"]],
                         ["endpoint"])


class LateAdditionTests(SevenFixesCase):
    def test_late_addition_targets_last_logged_question_and_appends(self):
        self.log("synthetic original earlier answer words")
        router = meta_router.MetaRouter(self.answers, date=DAY)
        routed = router.route("also add that to my last answer")
        self.assertEqual((routed["intent"], routed["control"]),
                         ("control", "change"))
        self.assertEqual(routed["target_key"], "pain_tolerate")
        self.assertNotEqual(routed["target_key"],
                            ra.effective_state(self.answers, DAY)["position"]["next_key"])
        self.assertIn("--append", routed["commands"][0])
        before = (self.answers / f"answers-{DAY}.md").read_bytes()
        addition = self.text_file("addition.txt", "plus added words")
        proc = self.run_tool(
            "flow/repair_amend.py", "--answers-dir", str(self.answers),
            "--date", DAY, "amend", "--key", "pain_tolerate",
            "--answer-file", addition, "--said-file", addition,
            "--reason", "late addition", "--actor", "user", "--append",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        output = json.loads(proc.stdout)
        self.assertTrue(output["original_bytes_preserved"])
        self.assertTrue(
            (self.answers / f"answers-{DAY}.md").read_bytes().startswith(before))
        effective = ra.effective_state(self.answers, DAY)["answers"]
        text = next(a["text"] for a in effective if a["key"] == "pain_tolerate")
        self.assertEqual(text,
                         "synthetic original earlier answer words plus added words")


class ConformanceOrderTests(SevenFixesCase):
    def test_swapped_answers_are_refused_as_out_of_order(self):
        pairs = [
            (question.id, question.key)
            for phase in loader.load_registry().phases
            for question in phase.questions
        ]
        swapped = [pairs[1], pairs[0], *pairs[2:]]
        self.write_day(DAY, *[
            (qid, key, f"synthetic swapped answer for {key}")
            for qid, key in swapped
        ])
        proc = self.run_tool(
            "flow/conformance.py", "--answers-dir", str(self.answers),
            "--date", DAY,
        )
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        self.assertFalse(report["ok"])
        self.assertEqual(report["out_of_order"],
                         [pairs[1][1], pairs[0][1]])
        self.assertIn("REFUSED:", proc.stderr)
        self.assertIn(pairs[1][1], proc.stderr)
        self.assertIn(pairs[0][1], proc.stderr)


class AssentedCommitmentsTests(SevenFixesCase):
    def test_three_assents_file_three_items_and_vague_goes_to_decide(self):
        self.log("plain words with no action marker")
        lanes = loader.load_config().commitments.lanes
        texts = ["water the plants", "tidy the desk", "maybe sort the shelf later"]
        for text in texts:
            self.ledger("propose", "--date", DAY, "--key", "pain_tolerate",
                        "--text", text)
        for candidate in self.ledger("candidates", "--date", DAY)["candidates"]:
            self.ledger("assent", "--candidate-id", candidate["id"],
                        "--decision", "yes")
        items = self.ledger("list")["items"]
        self.assertEqual({item["text"] for item in items}, set(texts))
        by_text = {item["text"]: item for item in items}
        self.assertEqual(by_text["water the plants"]["lane"], lanes[0])
        self.assertEqual(by_text["tidy the desk"]["lane"], lanes[0])
        self.assertEqual(by_text["maybe sort the shelf later"]["lane"], lanes[2])


class RewordedRepeatTests(SevenFixesCase):
    def test_reworded_repeat_merges_with_token_set_score(self):
        marker = self.config["commitments"]["action_marker"]
        self.write_day(DAY, ("M01", "pain_tolerate",
                             f"words\n{marker} organize the garage"))
        first = self.ledger("extract", "--date", DAY, "--key", "pain_tolerate")
        self.assertEqual(len(first["added"]), 1)
        self.write_day(DAY2, ("M01", "pain_tolerate",
                              f"words\n{marker} organize the garage this weekend"))
        second = self.ledger("extract", "--date", DAY2, "--key", "pain_tolerate")
        self.assertEqual(second["added"], [])
        self.assertEqual(len(second["duplicates"]), 1)
        self.assertEqual(second["duplicates"][0]["item_id"],
                         first["added"][0]["id"])
        self.assertEqual(len(self.ledger("list")["items"]), 1)


class OutwardApprovalTests(SevenFixesCase):
    def test_outward_action_waits_for_approval_before_close(self):
        marker = self.config["commitments"]["action_marker"]
        self.write_day(DAY, ("M01", "pain_tolerate",
                             f"words\n{marker} email the accountant about taxes"))
        result = self.ledger("extract", "--date", DAY, "--key", "pain_tolerate")
        item = result["added"][0]
        self.assertEqual(item["approval"], "waiting")
        receipt = self.text_file("receipt.json", json.dumps({
            "source": "owner", "confirmed_by": "Alex",
            "confirmed_at": "2026-12-27T12:00:00-05:00",
            "item_id": item["id"],
        }))
        stderr = self.ledger_refused(
            "close", "--item-id", item["id"], "--receipt-file", receipt)
        self.assertIn("waiting for approval", stderr)


if __name__ == "__main__":
    unittest.main()
