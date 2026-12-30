"""Acceptance tests for COA-1413 repair, overflow, and amendment records.

Every answer here is synthetic and lives in a fresh temporary directory under a
fake HOME; tests never read live answers. They prove:
  - incomplete multi-part answers stay open and keep their original bytes;
  - stacked overflow is captured verbatim, never auto-fills a question, and
    applies only to the current question after explicit confirmation;
  - late backfills keep current position;
  - amendments are append-only, preserve original bytes and position, replay to
    one effective answer, and invalid amendments refuse without writing.
"""
import hashlib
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

import registry as registry_mod  # noqa: E402
import repair_amend as ra  # noqa: E402
import reply_obligations as ro  # noqa: E402
from ssot import loader  # noqa: E402

DATE = "2026-12-27"


class RepairTestBase(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.tmp = Path(self._td.name)
        self.answers = self.tmp / "answers"
        self.answers.mkdir()
        config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
        config["timezone"] = "Europe/London"
        config["timezone_label"] = "GMT"
        config["paths"]["answers_dir"] = str(self.answers)
        self.config_path = self.tmp / loader.LOCAL_CONFIG_NAME
        self.config_path.write_text(json.dumps(config))
        self.env = dict(
            os.environ,
            HOME=str(self.tmp / "fake-home"),
            GET_WHAT_YOU_WANT_ANSWERS_DIR=str(self.answers),
            GET_WHAT_YOU_WANT_CONFIG=str(self.config_path),
        )
        self.env.pop(ro.STATE_DIR_ENV, None)
        self.registry = registry_mod.load_registry(ROOT)
        self.wording = {
            q["key"]: q["question"]
            for phase in self.registry["phases"]
            for q in phase["questions"]
        }

    def text(self, name, content):
        path = self.tmp / name
        path.write_text(content)
        return str(path)

    def runner(self, *args, ok=True):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "flow_runner.py"), "--date", DATE, *args],
            env=self.env, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc

    def cli(self, *args, ok=True):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "flow/repair_amend.py"),
             "--answers-dir", str(self.answers), "--date", DATE, *args],
            env=self.env, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc

    def answer_bytes(self):
        path = self.answers / f"answers-{DATE}.md"
        return path.read_bytes() if path.exists() else b""

    def position(self):
        return ra.effective_state(self.answers, DATE)["position"]

    def log(self, key, text="synthetic answer"):
        path = self.text("answer.txt", text)
        return json.loads(self.runner("--log", key, "--answer-file", path).stdout)

    def partial(self, key, slot, text, late=False):
        path = self.text("fragment.txt", text)
        args = ["--partial", key, "--slot", slot, "--answer-file", path]
        if late:
            args.append("--late")
        return json.loads(self.runner(*args).stdout)

    def seed_logged_through(self, count, seed_text="synthetic seeded answer"):
        """Write valid logged blocks for the first N single/key questions."""
        keys = [key for phase in self.registry["phases"]
                for key in (q["key"] for q in phase["questions"])][:count]
        blocks = ["# Answers " + DATE]
        for key in keys:
            q = next(q for phase in self.registry["phases"]
                     for q in phase["questions"] if q["key"] == key)
            blocks.append(
                f"\n### {q['id']} {key} — scheduled first thing GMT, actual "
                "2026-12-27T07:40:00+00:00 Europe/London\n"
                f"{seed_text} {key}\n"
            )
        (self.answers / f"answers-{DATE}.md").write_text("".join(blocks))


class IncompleteTests(RepairTestBase):
    def test_incomplete_stays_open_and_early_log_keeps_original_bytes(self):
        self.log("pain_tolerate", "synthetic first answer")
        self.partial("pain_complaints", "complaints", "synthetic complaint one")
        before = self.answer_bytes()
        position_before = self.position()
        # A complete log before every slot minimum is refused, not closed.
        proc = self.runner("--log", "pain_complaints", ok=False)
        self.assertIn("incomplete", proc.stderr)
        self.assertEqual(self.answer_bytes(), before)
        self.assertEqual(self.position(), position_before)
        self.assertEqual(position_before["next_key"], "pain_complaints")
        report = ra.repair_report(self.answers, DATE)
        self.assertFalse(report["ok"])
        kinds = {item["kind"] for item in report["issues"]}
        self.assertIn("incomplete_slot", kinds)
        for item in report["issues"]:
            if item["kind"] == "incomplete_slot":
                self.assertIn("fix", item)

    def test_incomplete_slots_repair_verbatim_and_log_assembles_in_order(self):
        self.log("pain_tolerate", "synthetic first answer")
        self.partial("pain_complaints", "complaints", "synthetic complaint one")
        self.partial("pain_complaints", "complaints", "synthetic complaint two")
        mid = self.answer_bytes()
        self.partial("pain_complaints", "unchanged",
                     "synthetic unchanged")
        self.partial("pain_complaints", "complaints", "synthetic complaint three")
        self.assertTrue(self.answer_bytes().startswith(mid))
        self.runner("--log", "pain_complaints")
        state = ra.effective_state(self.answers, DATE)
        answer = next(a for a in state["answers"] if a["key"] == "pain_complaints")
        self.assertIn("[complaints]\nsynthetic complaint one\nsynthetic complaint two\n"
                      "synthetic complaint three", answer["text"])
        self.assertIn("[unchanged]\nsynthetic unchanged", answer["text"])
        self.assertEqual(state["position"]["next_key"], "pain_behavior")
        self.assertTrue(self.answer_bytes().startswith(mid))

    def test_partial_slot_amendment_preserves_bytes_and_position(self):
        self.log("pain_tolerate", "synthetic first answer")
        self.partial("pain_complaints", "complaints", "synthetic complaint one")
        self.partial("pain_complaints", "complaints", "synthetic complaint two")
        self.partial("pain_complaints", "unchanged", "synthetic unchanged")
        before = self.answer_bytes()
        pos = self.position()
        fixed = self.text("amended-fragment.txt", "synthetic complaint 2 corrected")
        said = self.text("said.txt", "synthetic complaint 2 corrected")
        out = json.loads(self.cli(
            "amend", "--key", "pain_complaints", "--slot", "complaints",
            "--answer-file", fixed, "--said-file", said,
            "--reason", "fix a misheard word",
            "--actor", "user", "--target-block", "3",
        ).stdout)
        self.assertTrue(out["original_bytes_preserved"])
        self.assertTrue(out["position_unchanged"])
        self.assertEqual(out["position_before"], pos)
        after = self.answer_bytes()
        self.assertTrue(after.startswith(before))
        partials = ra._effective_partials(after.decode(), "pain_complaints")["slots"]
        self.assertEqual(
            partials["complaints"],
            ["synthetic complaint one", "synthetic complaint 2 corrected"],
        )
        self.assertEqual(self.position(), pos)


class StackedOverflowTests(RepairTestBase):
    def test_stacked_overflow_is_captured_verbatim_without_answering_or_advancing(self):
        self.seed_logged_through(9)
        before = self.answer_bytes()
        pos = self.position()
        extra = self.text("overflow.txt", "synthetic extra answer meant for M02")
        cap = json.loads(self.cli(
            "capture", "--source-key", "anti_identity",
            "--target-hint", "anti_embarrassing", "--answer-file", extra,
        ).stdout)
        self.assertFalse(cap["applied"])
        self.assertFalse(cap["answers_file_written"])
        self.assertEqual(self.answer_bytes(), before)
        self.assertEqual(self.position(), pos)
        self.assertEqual(self.position()["next_key"], "anti_embarrassing")
        listing = json.loads(self.cli("captures").stdout)
        self.assertEqual(len(listing["captures"]), 1)
        held = listing["captures"][0]
        self.assertEqual(held["raw_text"], "synthetic extra answer meant for M02")
        self.assertEqual(held["raw_sha256"], hashlib.sha256(
            b"synthetic extra answer meant for M02").hexdigest())
        # Never auto-fill: missing --confirm refuses and changes nothing.
        refused = self.cli(
            "apply-capture", "--capture-id", cap["captured"],
            "--key", "anti_embarrassing", ok=False,
        )
        self.assertIn("confirmation is missing", refused.stderr)
        self.assertEqual(self.answer_bytes(), before)
        # Wrong future key refuses and changes nothing.
        wrong = self.cli(
            "apply-capture", "--capture-id", cap["captured"],
            "--key", "anti_protecting", "--confirm",
            ok=False,
        )
        self.assertIn("current question is anti_embarrassing", wrong.stderr)
        self.assertEqual(self.answer_bytes(), before)
        self.assertEqual(self.position(), pos)
        # Explicit confirmation applies to the exact current question once.
        applied = json.loads(self.cli(
            "apply-capture", "--capture-id", cap["captured"],
            "--key", "anti_embarrassing", "--confirm",
        ).stdout)
        self.assertEqual(applied["applied_to"], "anti_embarrassing")
        self.assertTrue(self.answer_bytes().startswith(before))
        state = ra.effective_state(self.answers, DATE)
        self.assertEqual(state["position"]["next_key"], "anti_protecting")
        answer = next(a for a in state["answers"] if a["key"] == "anti_embarrassing")
        self.assertEqual(answer["text"], "synthetic extra answer meant for M02")
        again = self.cli(
            "apply-capture", "--capture-id", cap["captured"],
            "--key", "anti_protecting", "--confirm", ok=False,
        )
        self.assertIn("already applied", again.stderr)

    def test_stacked_within_question_maps_parts_only_verbatim(self):
        self.log("pain_tolerate", "synthetic first answer")
        for part in ("synthetic complaint one", "synthetic complaint two"):
            self.partial("pain_complaints", "complaints", part)
        mid = self.answer_bytes()
        self.partial("pain_complaints", "unchanged", "synthetic unchanged")
        self.assertTrue(self.answer_bytes().startswith(mid))
        self.assertEqual(self.position()["next_key"], "pain_complaints")
        state = ra.effective_state(self.answers, DATE)
        slots = state["partials"]["pain_complaints"]["slots"]
        self.assertEqual(slots["complaints"],
                         ["synthetic complaint one", "synthetic complaint two"])
        self.assertEqual(slots["unchanged"], ["synthetic unchanged"])


class LateTests(RepairTestBase):
    def test_late_backfill_preserves_original_bytes_and_position(self):
        self.log("pain_tolerate", "synthetic answer one")
        self.runner("--skip", "pain_complaints")
        self.runner("--next")
        mid = self.answer_bytes()
        pos = self.position()
        self.assertEqual(pos["next_key"], "pain_behavior")
        for part in ("synthetic late complaint one", "synthetic late complaint two",
                     "synthetic late complaint three"):
            self.partial("pain_complaints", "complaints", part, late=True)
        self.partial("pain_complaints", "unchanged", "synthetic late unchanged",
                     late=True)
        out = json.loads(self.runner("--log", "pain_complaints", "--late").stdout)
        self.assertIn("(late)", out["logged"])
        after = self.answer_bytes()
        self.assertTrue(after.startswith(mid))
        pos_after = self.position()
        self.assertEqual(pos_after["next_key"], "pain_behavior")
        state = ra.effective_state(self.answers, DATE)
        answer = next(a for a in state["answers"] if a["key"] == "pain_complaints")
        self.assertIn("synthetic late complaint one", answer["text"])
        self.assertIn("synthetic late unchanged", answer["text"])
        self.assertIn("pain_complaints", pos_after["done_keys"])


class AmendmentTests(RepairTestBase):
    def test_amendment_is_append_only_preserves_original_bytes_and_position(self):
        self.log("pain_tolerate", "synthetic original words meandering")
        orig_bytes = self.answer_bytes()
        orig_state = ra.effective_state(self.answers, DATE)
        orig_answer = orig_state["answers"][0]
        pos = orig_state["position"]
        new_text = self.text("amend.txt", "synthetic corrected words")
        said = self.text("said.txt", "synthetic corrected words")
        out = json.loads(self.cli(
            "amend", "--key", "pain_tolerate", "--answer-file", new_text,
            "--said-file", said,
            "--reason", "correct one word", "--actor", "user",
        ).stdout)
        self.assertTrue(out["original_bytes_preserved"])
        self.assertTrue(out["position_unchanged"])
        self.assertEqual(out["original_sha256"], orig_answer["original_sha256"])
        after = self.answer_bytes()
        self.assertTrue(after.startswith(orig_bytes))
        self.assertGreater(len(after), len(orig_bytes))
        state = ra.effective_state(self.answers, DATE)
        self.assertEqual(state["position"], pos)
        answer = state["answers"][0]
        self.assertEqual(answer["text"], "synthetic corrected words")
        self.assertEqual(answer["original_sha256"], orig_answer["original_sha256"])
        self.assertEqual(answer["effective_sha256"],
                         hashlib.sha256(b"synthetic corrected words").hexdigest())
        self.assertIn("amend:", answer["amendments"][0])
        # Original bytes remain readable verbatim in the file.
        self.assertIn(b"synthetic original words meandering", after)
        # Second amendment chains from the effective answer; original still intact.
        second = self.text("amend2.txt", "synthetic corrected words again")
        said2 = self.text("said2.txt", "synthetic corrected words again")
        out2 = json.loads(self.cli(
            "amend", "--key", "pain_tolerate", "--answer-file", second,
            "--said-file", said2,
            "--reason", "second correction", "--actor", "user",
        ).stdout)
        self.assertTrue(out2["original_bytes_preserved"])
        self.assertTrue(self.answer_bytes().startswith(after))
        final = ra.effective_state(self.answers, DATE)["answers"][0]
        self.assertEqual(final["text"], "synthetic corrected words again")
        self.assertEqual(final["original_sha256"], orig_answer["original_sha256"])
        self.assertEqual(len(final["amendments"]), 2)
        self.assertEqual(ra.effective_state(self.answers, DATE)["position"], pos)

    def test_amendment_does_not_absorb_later_answer_blocks(self):
        self.log("pain_tolerate", "synthetic original")
        good = self.text("good.txt", "synthetic replaced")
        said = self.text("said.txt", "synthetic replaced")
        self.cli("amend", "--key", "pain_tolerate", "--answer-file", good,
                 "--said-file", said, "--reason", "correction")
        for part in ("synthetic complaint one", "synthetic complaint two",
                     "synthetic complaint three"):
            self.partial("pain_complaints", "complaints", part)
        self.partial("pain_complaints", "unchanged", "synthetic unchanged")
        self.runner("--log", "pain_complaints")
        state = ra.effective_state(self.answers, DATE)
        answer = next(a for a in state["answers"] if a["key"] == "pain_tolerate")
        self.assertEqual(answer["text"], "synthetic replaced")
        self.assertNotIn("synthetic complaint", answer["text"])
        self.assertEqual(state["position"]["next_key"], "pain_behavior")

    def test_invalid_amendments_refuse_safely_and_write_nothing(self):
        self.log("pain_tolerate", "synthetic original")
        before = self.answer_bytes()
        pos = self.position()
        good = self.text("good.txt", "synthetic replacement")
        said = self.text("said.txt", "synthetic replacement")
        empty = self.text("empty.txt", "   \n")
        blocks = ro.parse_answer_blocks(self.answer_bytes().decode())
        sha = hashlib.sha256(blocks[0]["raw"].encode()).hexdigest()
        cases = [
            (["amend", "--key", "not_a_key", "--answer-file", good,
              "--said-file", said, "--reason", "x"], "unknown question key"),
            (["amend", "--key", "pain_tolerate", "--answer-file", empty,
              "--said-file", said, "--reason", "x"], "empty amendment text"),
            (["amend", "--key", "pain_tolerate", "--answer-file", good,
              "--said-file", said, "--reason", ""], "--amend needs --reason"),
            (["amend", "--key", "pain_tolerate", "--answer-file", good,
              "--said-file", said, "--reason", "x", "--target-sha256", "0" * 64],
             "target sha256"),
            (["amend", "--key", "pain_complaints", "--answer-file", good,
              "--said-file", said, "--reason", "x"], "no logged answer"),
            (["amend", "--key", "pain_tolerate", "--answer-file", good,
              "--said-file", said, "--reason", "x", "--slot", "complaints"],
             "unknown slot"),
            (["amend", "--key", "pain_tolerate", "--answer-file", good,
              "--said-file", said, "--reason", "x", "--target-block", "99"],
             "not a logged answer"),
            (["amend", "--key", "pain_tolerate", "--answer-file", str(self.tmp / "missing.txt"),
              "--said-file", said, "--reason", "x"], "answer file not found"),
        ]
        for args, expected in cases:
            proc = self.cli(*args, ok=False)
            self.assertIn(expected, proc.stderr, (args, proc.stderr))
            self.assertEqual(self.answer_bytes(), before, args)
            self.assertEqual(self.position(), pos, args)
        # Valid target hash is accepted and keeps original bytes.
        ok = json.loads(self.cli(
            "amend", "--key", "pain_tolerate", "--answer-file", good,
            "--said-file", said,
            "--reason", "valid", "--target-sha256", sha,
        ).stdout)
        self.assertTrue(ok["original_bytes_preserved"])
        self.assertTrue(self.answer_bytes().startswith(before))

    def test_amendments_do_not_create_new_obligations(self):
        self.log("pain_tolerate", "synthetic original")
        good = self.text("good.txt", "synthetic replaced")
        said = self.text("said.txt", "synthetic replaced")
        self.cli("amend", "--key", "pain_tolerate", "--answer-file", good,
                 "--said-file", said, "--reason", "correction")
        store = ro.ObligationStore(self.answers)
        # Reconcile after an amendment keeps the same commit count and bytes.
        proc = subprocess.run(
            [sys.executable, str(ROOT / "flow/reply_obligations.py"),
             "--answers-dir", str(self.answers), "--date", DATE, "reconcile"],
            env=self.env, capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertEqual(report["answer_commits_seen"], 1)
        self.assertTrue(report["answers_unchanged"])
        snap = store.snapshot()
        self.assertEqual(len(snap["obligations"]), 1)
        self.assertTrue(any(
            "synthetic replaced" in answer["text"]
            for answer in ra.effective_state(self.answers, DATE)["answers"]
        ))


class SaidCheckTests(RepairTestBase):
    """A changed answer must be the person's whole words, never cut short."""

    def amend_with(self, answer_text, said_text, *, ok=True):
        answer_file = self.text("changed-answer.txt", answer_text)
        said_file = self.text("said-words.txt", said_text)
        return self.cli(
            "amend", "--key", "pain_tolerate", "--answer-file", answer_file,
            "--said-file", said_file, "--reason", "the person changed it",
            "--actor", "user", ok=ok,
        )

    def test_every_example_about_a_changed_answer(self):
        self.log("pain_tolerate", "my kitchen")
        cases = [
            ("Actually, change my first answer to: The garden, not my kitchen.",
             "The garden, not my kitchen.", True),
            ("Actually, change my first answer to: The garden, not my kitchen.",
             "The garden, not my kitchen", True),
            ("Actually, change my first answer to: The garden, not my kitchen.",
             "The garden", False),
            ("Actually, change my first answer to: The garden, not my kitchen.",
             "The garden.", False),
            ("Actually, change my first answer to: The garden, not my kitchen.",
             "the garden, not the kitchen.", False),
            ("Change it to the garden. Thanks!", "the garden.", True),
            ("Change it to the garden. Thanks!", "the garden", True),
            ("Make it 3.5 miles.", "3", False),
            ("Make it 3.5 miles.", "3.5 miles.", True),
        ]
        for said, words, allowed in cases:
            with self.subTest(said=said, words=words):
                before = self.answer_bytes()
                self.amend_with(words, said, ok=allowed)
                if allowed:
                    answer = next(
                        a for a in ra.effective_state(self.answers, DATE)["answers"]
                        if a["key"] == "pain_tolerate"
                    )
                    self.assertEqual(answer["text"], words)
                    self.assertTrue(self.answer_bytes().startswith(before))
                else:
                    self.assertEqual(self.answer_bytes(), before)

    def test_refusals_name_the_problem_show_left_out_words_and_give_one_fix(self):
        self.log("pain_tolerate", "my kitchen")
        fix = "put every word of the new answer in --answer-file, exactly as said"
        before = self.answer_bytes()
        not_theirs = self.amend_with(
            "the garden, not the kitchen.",
            "Actually, change my first answer to: The garden, not my kitchen.",
            ok=False,
        )
        self.assertIn("not theirs", not_theirs.stderr)
        self.assertIn(fix, not_theirs.stderr)
        self.assertEqual(self.answer_bytes(), before)
        cut_short = self.amend_with(
            "The garden",
            "Actually, change my first answer to: The garden, not my kitchen.",
            ok=False,
        )
        self.assertIn("cut short", cut_short.stderr)
        self.assertIn("not my kitchen", cut_short.stderr)
        self.assertIn(fix, cut_short.stderr)
        self.assertEqual(self.answer_bytes(), before)
        number = self.amend_with("3", "Make it 3.5 miles.", ok=False)
        self.assertIn("cut short", number.stderr)
        self.assertIn("5 miles", number.stderr)
        self.assertIn(fix, number.stderr)
        self.assertEqual(self.answer_bytes(), before)

    def test_amend_requires_said_file_on_the_command_line(self):
        self.log("pain_tolerate", "my kitchen")
        before = self.answer_bytes()
        answer_file = self.text("changed-answer.txt", "The garden.")
        proc = self.cli(
            "amend", "--key", "pain_tolerate", "--answer-file", answer_file,
            "--reason", "the person changed it", "--actor", "user", ok=False,
        )
        self.assertIn("--amend needs --said-file", proc.stderr)
        self.assertEqual(self.answer_bytes(), before)

    def test_said_check_applies_to_slot_and_append_amendments(self):
        self.log("pain_tolerate", "my kitchen")
        self.partial("pain_complaints", "complaints", "synthetic complaint one")
        before = self.answer_bytes()
        slot_file = self.text("changed-slot.txt", "synthetic complaint")
        good_slot = self.text("good-slot.txt", "synthetic complaint one fixed")
        bad_said = self.text("bad-said.txt",
                             "Actually make it synthetic complaint one fixed. Thanks.")
        short_said = self.text("short-said.txt", "Change it to synthetic complaint one fixed.")
        refused_slot = self.cli(
            "amend", "--key", "pain_complaints", "--slot", "complaints",
            "--answer-file", slot_file, "--said-file", short_said,
            "--reason", "fix it", "--actor", "user", ok=False,
        )
        self.assertIn("cut short", refused_slot.stderr)
        self.assertEqual(self.answer_bytes(), before)
        accepted_slot = json.loads(self.cli(
            "amend", "--key", "pain_complaints", "--slot", "complaints",
            "--answer-file", good_slot, "--said-file", bad_said,
            "--reason", "fix it", "--actor", "user",
        ).stdout)
        self.assertTrue(accepted_slot["original_bytes_preserved"])
        self.assertTrue(self.answer_bytes().startswith(before))
        before = self.answer_bytes()
        addition = self.text("addition.txt", "and the garden.")
        refused_append = self.cli(
            "amend", "--key", "pain_tolerate", "--append",
            "--answer-file", addition, "--said-file", short_said,
            "--reason", "late addition", "--actor", "user", ok=False,
        )
        self.assertIn("not theirs", refused_append.stderr)
        self.assertEqual(self.answer_bytes(), before)
        addition_said = self.text("addition-said.txt", "Also add that and the garden. Thanks!")
        accepted_append = json.loads(self.cli(
            "amend", "--key", "pain_tolerate", "--append",
            "--answer-file", addition, "--said-file", addition_said,
            "--reason", "late addition", "--actor", "user",
        ).stdout)
        self.assertTrue(accepted_append["original_bytes_preserved"])
        answer = next(
            a for a in ra.effective_state(self.answers, DATE)["answers"]
            if a["key"] == "pain_tolerate"
        )
        self.assertEqual(answer["text"], "my kitchen and the garden.")

    def test_append_amendment_without_said_keeps_in_process_callers_working(self):
        self.log("pain_tolerate", "my kitchen")
        out = ra.append_amendment(
            self.answers, DATE, key="pain_tolerate",
            new_text="in process words", reason="test", actor="user",
        )
        self.assertTrue(out["ok"])
        answer = next(
            a for a in ra.effective_state(self.answers, DATE)["answers"]
            if a["key"] == "pain_tolerate"
        )
        self.assertEqual(answer["text"], "in process words")


if __name__ == "__main__":
    unittest.main()
