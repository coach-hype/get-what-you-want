"""Tests for the commitment ledger (COA-1421). Temporary stores only."""
import hashlib
import json
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import commitment_ledger  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402
from tests.test_store import DAY, StoreCase  # noqa: E402

DAY2 = "2026-12-28"


class LedgerCase(StoreCase):
    def ledger(self, *args):
        return self.run_tool(
            "flow/commitment_ledger.py", "--answers-dir", str(self.answers), *args
        )

    def ledger_json(self, *args):
        proc = self.ledger(*args)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return json.loads(proc.stdout)

    def refused(self, *args):
        proc = self.ledger(*args)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertTrue(proc.stderr.startswith("REFUSED:"), proc.stderr)
        self.assertEqual(proc.stderr.count("Fix:"), 1, proc.stderr)
        return proc.stderr

    def marker(self):
        return self.config["commitments"]["action_marker"]

    def say(self, text):
        path = self.tmp / f"words-{len(list(self.tmp.iterdir()))}.txt"
        path.write_text(text, encoding="utf-8")
        return path

    def question_id(self, key):
        for phase in loader.load_registry().phases:
            for question in phase.questions:
                if question.key == key:
                    return question.id
        raise AssertionError(f"no registry question for {key}")

    def db_items(self):
        with store.connect(self.answers) as conn:
            rows = conn.execute("SELECT * FROM commitments").fetchall()
        return [dict(row) for row in rows]

    def db_events(self, item_id):
        with store.connect(self.answers) as conn:
            rows = conn.execute(
                "SELECT event FROM commitment_events WHERE item_id = ? "
                "ORDER BY id", (item_id,)
            ).fetchall()
        return [row["event"] for row in rows]

    def file_marker_items(self, *texts, day=DAY, key="pain_tolerate"):
        marker = self.marker()
        body = "plain words\n" + "\n".join(f"{marker} {text}" for text in texts)
        proc = self.run_tool(
            "flow_runner.py", "--date", day, "--log", key,
            "--answer-file", str(self.say(body)),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return self.ledger_json("list")["items"]

    def item_by_text(self, text):
        for item in self.ledger_json("list")["items"]:
            if item["text"] == text:
                return item
        raise AssertionError(f"no item with text {text!r}")

    def write_receipt(self, name, data):
        path = self.tmp / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)


class ExtractionTests(LedgerCase):
    def test_runner_log_files_items_with_source_question(self):
        proc = self.log(
            f"words\n{self.marker()} call the dentist\n{self.marker()} buy a lamp"
        )
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))
        receipt = json.loads(proc.stdout)
        self.assertIn("answer_sha256", receipt)
        self.assertNotIn("added", receipt)
        self.assertNotIn("commitments", receipt)
        items = self.db_items()
        self.assertEqual(len(items), 2)
        question = self.question_id("pain_tolerate")
        for item in items:
            self.assertEqual(item["question_id"], question)
            self.assertEqual(item["key"], "pain_tolerate")
            self.assertEqual(item["state"], "open")
            self.assertEqual(item["owner"], self.config["person"]["name"])
            self.assertEqual(item["lane"], self.config["commitments"]["lanes"][0])
            self.assertEqual(item["approval"], "waiting")
            self.assertFalse(bool(item["calendar_stopgap"]))
            self.assertEqual(self.db_events(item["id"]), ["created"])
        self.assertEqual(
            {item["text"] for item in items},
            {"call the dentist", "buy a lamp"},
        )

    def test_structured_fragments_and_marker_lines_work(self):
        marker = self.marker()
        for offset, field in enumerate(self.config["commitments"]["structured_fields"]):
            key = field["key"]
            slot = field["slot"]
            question = self.question_id(key)
            day = f"2026-12-{28 + offset:02d}"
            parts = [f"# Answers {day}\n"]
            vocab = (
                ("zebra slot alpha", "quartz fragment beta",
                 "violet marker gamma", "harbor marker delta"),
                ("maple slot omega", "cobalt fragment sigma",
                 "thunder marker kappa", "meadow marker zeta"),
            )
            slot_text, second_text, log_text, other_text = vocab[offset]
            for fragment in (f"{marker} {slot_text}", second_text):
                parts.append(
                    f"\n#### partial {question} {key} slot={slot} — actual "
                    f"{day}T07:40:00+00:00 Europe/London\n{fragment}\n"
                )
            parts.append(
                f"\n### {question} {key} — scheduled first thing GMT, actual "
                f"{day}T07:45:00+00:00 Europe/London\nsummary words\n"
                f"{marker} {log_text}\n{marker} {other_text}\n"
            )
            (self.answers / f"answers-{day}.md").write_text(
                "".join(parts), encoding="utf-8"
            )
            result = self.ledger_json("extract", "--date", day, "--key", key)
            self.assertEqual(len(result["added"]), 4)
            self.assertEqual(
                [item["slot"] for item in result["added"]],
                [slot, slot, "", ""],
            )
            self.assertEqual(
                [item["text"] for item in result["added"]],
                [slot_text, second_text, log_text, other_text],
            )
            self.assertEqual(
                [item["item_index"] for item in result["added"][2:]],
                [0, 1],
            )
            self.assertEqual(
                [item["item_index"] for item in result["added"][:2]], [0, 0]
            )

    def test_two_new_one_duplicate_then_second_extract_adds_nothing(self):
        self.log(f"words\n{self.marker()} call the dentist")
        existing = self.db_items()[0]
        marker = self.marker()
        self.write_day(
            DAY2,
            ("M01", "pain_tolerate",
             f"words\n{marker} Buy the lamp!\n{marker} call the dentist.\n"
             f"{marker} water the plants"),
        )
        first = self.ledger_json(
            "extract", "--date", DAY2, "--key", "pain_tolerate"
        )
        self.assertEqual(len(first["added"]), 2)
        self.assertEqual(len(first["duplicates"]), 1)
        self.assertEqual(first["duplicates"][0]["item_id"], existing["id"])
        self.assertEqual(first["already_filed"], 0)
        self.assertEqual(len(self.db_items()), 3)
        second = self.ledger_json(
            "extract", "--date", DAY2, "--key", "pain_tolerate"
        )
        self.assertEqual(second["added"], [])
        self.assertEqual(second["duplicates"], [])
        self.assertEqual(second["already_filed"], 3)
        self.assertEqual(len(self.db_items()), 3)

    def test_marker_without_a_logged_answer_is_refused(self):
        self.write_day(DAY, ("M01", "pain_tolerate", "no marker words"))
        self.write_day(DAY2, ("M01", "pain_truth", "other key"))
        self.refused("extract", "--date", DAY, "--key", "pain_truth")

    def test_normalize_strips_marker_case_spaces_and_punctuation(self):
        marker = self.marker()
        text = f"  {marker}  Call   THE Dentist!! "
        self.assertEqual(commitment_ledger.normalize(text), "call the dentist")


class CandidateTests(LedgerCase):
    def test_proposed_statement_filed_only_on_yes_and_no_ask_ssot_prompt(self):
        self.log("plain words with no action marker")
        proposed = self.ledger_json(
            "propose", "--date", DAY, "--key", "pain_tolerate",
            "--text", "water the plants",
        )
        self.assertEqual(proposed["candidate"]["decision"], "pending")
        self.assertTrue(proposed["candidate"]["id"].startswith("cand-"))
        expected_ask = self.config["commitments"]["assent_prompt"].replace(
            "{item}", "water the plants"
        )
        self.assertEqual(proposed["ask"], expected_ask)
        self.assertEqual(self.db_items(), [])
        again = self.ledger_json(
            "propose", "--date", DAY, "--key", "pain_tolerate",
            "--text", "water the plants",
        )
        self.assertEqual(again["candidate"]["id"], proposed["candidate"]["id"])
        pending = self.ledger_json("candidates", "--date", DAY)
        self.assertEqual(len(pending["candidates"]), 1)
        self.assertEqual(pending["candidates"][0]["ask"], expected_ask)
        result = self.ledger_json(
            "assent", "--candidate-id", proposed["candidate"]["id"],
            "--decision", "yes",
        )
        self.assertEqual(result["candidate"]["decision"], "yes")
        items = self.db_items()
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item["text"], "water the plants")
        self.assertEqual(item["slot"], "assent")
        self.assertEqual(item["item_index"], 0)
        self.assertEqual(item["question_id"], self.question_id("pain_tolerate"))
        self.assertEqual(item["key"], "pain_tolerate")
        self.assertEqual(item["date"], DAY)
        self.assertEqual(item["state"], "open")

    def test_no_and_unanswered_candidates_file_nothing(self):
        self.log("plain words with no action marker")
        first = self.ledger_json(
            "propose", "--date", DAY, "--key", "pain_tolerate",
            "--text", "water the plants",
        )
        second = self.ledger_json(
            "propose", "--date", DAY, "--key", "pain_tolerate",
            "--text", "call the bank",
        )
        self.assertEqual(self.db_items(), [])
        answer = self.ledger_json(
            "assent", "--candidate-id", first["candidate"]["id"],
            "--decision", "no",
        )
        self.assertEqual(answer["candidate"]["decision"], "no")
        self.assertIsNone(answer["item"])
        self.assertEqual(self.db_items(), [])
        pending = self.ledger_json("candidates", "--date", DAY)["candidates"]
        self.assertEqual([entry["id"] for entry in pending],
                         [second["candidate"]["id"]])

    def test_repeating_the_same_decision_changes_nothing_and_opposite_refused(self):
        self.log("plain words with no action marker")
        proposed = self.ledger_json(
            "propose", "--date", DAY, "--key", "pain_tolerate",
            "--text", "water the plants",
        )
        candidate_id = proposed["candidate"]["id"]
        first = self.ledger_json(
            "assent", "--candidate-id", candidate_id, "--decision", "yes"
        )
        decided_at = first["candidate"]["decided_at"]
        repeat = self.ledger_json(
            "assent", "--candidate-id", candidate_id, "--decision", "yes"
        )
        self.assertEqual(repeat["candidate"]["decided_at"], decided_at)
        self.assertEqual(len(self.db_items()), 1)
        self.assertEqual(len(self.db_events(self.db_items()[0]["id"])), 1)
        self.refused(
            "assent", "--candidate-id", candidate_id, "--decision", "no"
        )
        self.assertEqual(self.db_items()[0]["text"], "water the plants")

        other = self.ledger_json(
            "propose", "--date", DAY, "--key", "pain_tolerate",
            "--text", "call the bank",
        )
        self.ledger_json(
            "assent", "--candidate-id", other["candidate"]["id"],
            "--decision", "no",
        )
        self.refused(
            "assent", "--candidate-id", other["candidate"]["id"],
            "--decision", "yes",
        )
        self.assertEqual(len(self.db_items()), 1)


class BindApprovalReceiptTests(LedgerCase):
    def test_lane_rules_and_park_reason(self):
        items = self.file_marker_items("call the dentist", "buy a lamp")
        first = items[0]["id"]
        do_now, calendar, decide, park = self.config["commitments"]["lanes"]
        for lane, stopgap in ((do_now, False), (calendar, True), (decide, False)):
            bound = self.ledger_json(
                "bind", "--item-id", first, "--lane", lane
            )["item"]
            self.assertEqual(bound["lane"], lane)
            self.assertEqual(bound["calendar_stopgap"], stopgap)
        self.refused(
            "bind", "--item-id", first, "--lane", park
        )
        parked = self.ledger_json(
            "bind", "--item-id", first, "--lane", park,
            "--park-reason", "waiting on the weather",
        )["item"]
        self.assertEqual(parked["park_reason"], "waiting on the weather")
        self.refused(
            "bind", "--item-id", first, "--lane", do_now,
            "--park-reason", "wrong lane",
        )
        self.refused(
            "bind", "--item-id", first, "--lane", "no-such-lane"
        )

    def test_bind_outside_waits_for_approval_before_close(self):
        item = self.file_marker_items("call the dentist")[0]
        do_now = self.config["commitments"]["lanes"][0]
        bound = self.ledger_json(
            "bind", "--item-id", item["id"], "--lane", do_now,
            "--next-step", "call at noon", "--due-at", "2026-12-31",
            "--outside",
        )["item"]
        self.assertEqual(bound["approval"], "waiting")
        self.assertEqual(bound["next_step"], "call at noon")
        self.assertEqual(bound["due_at"], "2026-12-31")
        self.assertFalse(bound["calendar_stopgap"])
        receipt = self.write_receipt("owner.json", {
            "source": "owner", "confirmed_by": "Sam",
            "confirmed_at": "2026-12-27T12:00:00-05:00",
            "item_id": item["id"],
        })
        self.refused(
            "close", "--item-id", item["id"], "--receipt-file", receipt
        )
        self.refused(
            "approve", "--item-id", item["id"], "--confirmed", "no"
        )
        approved = self.ledger_json(
            "approve", "--item-id", item["id"], "--confirmed", "yes"
        )["item"]
        self.assertEqual(approved["approval"], "approved")
        closed = self.ledger_json(
            "close", "--item-id", item["id"], "--receipt-file", receipt
        )["item"]
        self.assertEqual(closed["state"], "closed")

    def test_both_receipt_kinds_close_and_bad_receipts_are_refused(self):
        items = self.file_marker_items("water the plants", "tidy the desk")
        first, second = items[0], items[1]
        empty = self.write_receipt("empty.json", {})
        self.assertIn("Fix:", self.refused(
            "close", "--item-id", first["id"], "--receipt-file", empty
        ))
        bad_owner = self.write_receipt("bad-owner.json", {
            "source": "owner", "confirmed_by": "Sam",
            "confirmed_at": "2026-12-27T12:00:00",
            "item_id": first["id"],
        })
        self.refused(
            "close", "--item-id", first["id"], "--receipt-file", bad_owner
        )
        wrong_item = self.write_receipt("wrong-item.json", {
            "source": "owner", "confirmed_by": "Sam",
            "confirmed_at": "2026-12-27T12:00:00-05:00",
            "item_id": second["id"],
        })
        self.refused(
            "close", "--item-id", first["id"], "--receipt-file", wrong_item
        )
        bad_sha = self.write_receipt("bad-sha.json", {
            "confirmed": True, "message_id": "msg-1",
            "text_sha256": "not-hex",
        })
        self.refused(
            "close", "--item-id", first["id"], "--receipt-file", bad_sha
        )

        message = self.write_receipt("message.json", {
            "confirmed": True, "message_id": "msg-1",
            "text_sha256": hashlib.sha256(b"water the plants").hexdigest(),
        })
        closed = self.ledger_json(
            "close", "--item-id", first["id"], "--receipt-file", message
        )
        self.assertEqual(closed["item"]["state"], "closed")
        self.assertIn("msg-1", closed["item"]["receipt"])
        self.assertEqual(self.db_events(first["id"]), ["created", "closed"])
        repeat = self.ledger_json(
            "close", "--item-id", first["id"], "--receipt-file", message
        )
        self.assertTrue(repeat["unchanged"])
        self.assertEqual(len(self.db_events(first["id"])), 2)
        different = self.write_receipt("different.json", {
            "confirmed": True, "message_id": "msg-2",
            "text_sha256": hashlib.sha256(b"water the plants").hexdigest(),
        })
        self.refused(
            "close", "--item-id", first["id"], "--receipt-file", different
        )

        owner = self.write_receipt("owner.json", {
            "source": "owner", "confirmed_by": "Sam",
            "confirmed_at": "2026-12-27T12:00:00-05:00",
            "item_id": second["id"],
        })
        owner_closed = self.ledger_json(
            "close", "--item-id", second["id"], "--receipt-file", owner
        )
        self.assertEqual(owner_closed["item"]["state"], "closed")
        self.assertEqual(
            json.loads(owner_closed["item"]["receipt"])["source"], "owner"
        )


class StalledTests(LedgerCase):
    def obligation_snapshot(self):
        folder = self.answers / ".reply-obligations"
        if not folder.exists():
            return {}
        return {
            str(path.relative_to(folder)): path.read_bytes()
            for path in sorted(folder.rglob("*")) if path.is_file()
        }

    def test_stalled_lists_oldest_first_and_leaves_obligations_unchanged(self):
        items = self.file_marker_items("call the dentist", "buy a lamp")
        first = next(item for item in items if item["text"] == "call the dentist")
        second = next(item for item in items if item["text"] == "buy a lamp")
        tz = ZoneInfo(self.config["timezone"])
        older = datetime(2026, 12, 20, 9, 0, tzinfo=tz)  # ssot-ok: test date year, not the license year
        newer = datetime(2026, 12, 21, 9, 0, tzinfo=tz)  # ssot-ok: test date year, not the license year
        now = datetime(2026, 12, 27, 9, 0, tzinfo=tz)  # ssot-ok: test date year, not the license year
        commitment_ledger.bind(
            self.answers, first["id"],
            self.config["commitments"]["lanes"][0], now=older,
        )
        commitment_ledger.bind(
            self.answers, second["id"],
            self.config["commitments"]["lanes"][0], now=newer,
        )
        before = self.obligation_snapshot()
        result = commitment_ledger.stalled(self.answers, now=now)
        self.assertEqual(
            [item["id"] for item in result["items"]],
            [first["id"], second["id"]],
        )
        self.assertTrue(all(item["state"] == "stalled"
                            for item in result["items"]))
        stamped = {item["id"]: item["stalled_at"] for item in result["items"]}
        again = commitment_ledger.stalled(self.answers, now=now + timedelta(hours=2))
        self.assertEqual(
            {item["id"]: item["stalled_at"] for item in again["items"]},
            stamped,
        )
        self.assertEqual(self.obligation_snapshot(), before)
        moved = self.ledger_json(
            "bind", "--item-id", first["id"], "--lane",
            self.config["commitments"]["lanes"][0],
        )["item"]
        self.assertEqual(moved["state"], "open")

    def test_due_date_before_now_stalls(self):
        item = self.file_marker_items("call the dentist")[0]
        do_now = self.config["commitments"]["lanes"][0]
        tz = ZoneInfo(self.config["timezone"])
        moved = datetime(2026, 12, 27, 9, 0, tzinfo=tz)  # ssot-ok: test date year, not the license year
        commitment_ledger.bind(
            self.answers, item["id"], do_now,
            due_at="2026-12-26", now=moved,
        )
        result = commitment_ledger.stalled(
            self.answers, now=moved + timedelta(hours=1)
        )
        self.assertEqual([row["id"] for row in result["items"]], [item["id"]])


class FailureAndDerivationTests(LedgerCase):
    def test_ledger_failure_leaves_log_exit_and_receipt_intact(self):
        blocked = self.answers / self.config["store"]["file_name"]
        blocked.mkdir()
        text = f"still saved\n{self.marker()} call the dentist"
        proc = self.log(text)
        self.assertEqual(proc.returncode, 0)
        receipt = json.loads(proc.stdout)
        self.assertNotIn("added", receipt)
        self.assertEqual(
            receipt["answer_sha256"], hashlib.sha256(text.encode()).hexdigest()
        )
        self.assertIn("WARNING:", proc.stderr)
        self.assertEqual(proc.stderr.count("Fix:"), 1, proc.stderr)
        self.assertIn(text, Path(receipt["file"]).read_text("utf-8"))

    def test_changed_action_marker_changes_extraction(self):
        old_marker = self.marker()
        new_marker = "NEXT:"
        self.config["commitments"]["action_marker"] = new_marker
        self.save_config()
        loader.clear_cache()
        self.log(
            f"words\n{new_marker} filed with the new marker\n"
            f"{old_marker} ignored old marker line"
        )
        items = self.db_items()
        self.assertEqual([item["text"] for item in items],
                         ["filed with the new marker"])

    def test_changed_lanes_change_binding_and_validation(self):
        old_lanes = list(self.config["commitments"]["lanes"])
        new_lanes = ["now", "soon", "maybe", "someday"]
        self.config["commitments"]["lanes"] = new_lanes
        self.save_config()
        loader.clear_cache()
        item = self.file_marker_items("call the dentist")[0]
        self.assertEqual(item["lane"], new_lanes[0])
        self.refused(
            "bind", "--item-id", item["id"], "--lane", old_lanes[1]
        )
        bound = self.ledger_json(
            "bind", "--item-id", item["id"], "--lane", new_lanes[1]
        )["item"]
        self.assertTrue(bound["calendar_stopgap"])
        self.refused(
            "bind", "--item-id", item["id"], "--lane", new_lanes[3]
        )
        parked = self.ledger_json(
            "bind", "--item-id", item["id"], "--lane", new_lanes[3],
            "--park-reason", "parked for now",
        )["item"]
        self.assertEqual(parked["lane"], new_lanes[3])

    def test_changed_stall_days_changes_stalled_behaviour(self):
        marker = self.marker()
        self.write_day(DAY, ("M01", "pain_tolerate", f"{marker} call the dentist"))
        tz = ZoneInfo(self.config["timezone"])
        start = datetime(2026, 12, 20, 9, 0, tzinfo=tz)  # ssot-ok: test date year, not the license year
        commitment_ledger.extract(self.answers, DAY, "pain_tolerate", now=start)
        days = self.config["commitments"]["commitment_stall_days"]
        later = start + timedelta(days=days - 1)
        before = commitment_ledger.stalled(self.answers, now=later)
        self.assertEqual(before["items"], [])
        self.config["commitments"]["commitment_stall_days"] = 1
        self.save_config()
        loader.clear_cache()
        after = commitment_ledger.stalled(self.answers, now=later)
        self.assertEqual(len(after["items"]), 1)
        self.assertEqual(after["items"][0]["text"], "call the dentist")


if __name__ == "__main__":
    unittest.main()
