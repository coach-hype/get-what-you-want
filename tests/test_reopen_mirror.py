"""Acceptance tests for COA-1415 reopen path, effective mirror hash, and
end-to-end repair/meta integration.

Every answer here is synthetic and lives in a fresh temporary directory under a
fake HOME; tests never read live answers. They prove:
  - reopen refuses safely when absent/duplicate/invalid and succeeds for a real
    logged question, opening it again at the current place;
  - a slot-dropping amendment refuses unless the question is reopened first,
    and then remains open asking for the missing part;
  - the Space mirror uses the effective answer and its effective hash matches
    the effective answer state, while the mirror never becomes authoritative;
  - repair, meta routing, runner position, and mirror hash agree end to end.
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

import meta_router as mr  # noqa: E402
import registry as registry_mod  # noqa: E402
import repair_amend as ra  # noqa: E402
import reply_obligations as ro  # noqa: E402
import space_mirror as sm  # noqa: E402
from ssot import loader  # noqa: E402

DATE = "2026-12-27"


class ReopenMirrorTestBase(unittest.TestCase):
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
        self.router = mr.MetaRouter(self.answers, date=DATE)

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

    def answer_path(self):
        return self.answers / f"answers-{DATE}.md"

    def answer_bytes(self):
        path = self.answer_path()
        return path.read_bytes() if path.exists() else b""

    def state(self):
        return ra.effective_state(self.answers, DATE)

    def log(self, key, text="synthetic answer"):
        path = self.text("answer.txt", text)
        return json.loads(self.runner("--log", key, "--answer-file", path).stdout)

    def partial(self, key, slot, text):
        path = self.text("fragment.txt", text)
        return json.loads(self.runner(
            "--partial", key, "--slot", slot, "--answer-file", path
        ).stdout)

    def complete_m02(self):
        self.log("pain_tolerate", "synthetic answer one")
        for part in ("synthetic complaint one", "synthetic complaint two",
                     "synthetic complaint three"):
            self.partial("pain_complaints", "complaints", part)
        self.partial("pain_complaints", "unchanged", "synthetic unchanged")
        self.runner("--log", "pain_complaints")


class ReopenTests(ReopenMirrorTestBase):
    def test_reopen_refusals_write_nothing(self):
        self.log("pain_tolerate", "synthetic answer one")
        before = self.answer_bytes()
        pos = self.state()["position"]
        cases = [
            (["reopen", "--key", "pain_complaints", "--reason", "not logged"],
             "no logged or skipped answer"),
            (["reopen", "--key", "not_a_key", "--reason", "x"],
             "unknown question key"),
            (["reopen", "--key", "pain_tolerate", "--reason", ""],
             "--reopen needs --reason"),
        ]
        for args, expected in cases:
            proc = self.cli(*args, ok=False)
            self.assertIn(expected, proc.stderr, (args, proc.stderr))
            self.assertEqual(self.answer_bytes(), before)
            self.assertEqual(self.state()["position"], pos)
        # Duplicate reopen refuses once already open.
        reopened = json.loads(self.cli(
            "reopen", "--key", "pain_tolerate", "--reason", "fix a word"
        ).stdout)
        self.assertTrue(reopened["question_open"])
        after_first = self.answer_bytes()
        dup = self.cli("reopen", "--key", "pain_tolerate", "--reason", "again",
                       ok=False)
        self.assertIn("already open", dup.stderr)
        self.assertEqual(self.answer_bytes(), after_first)

    def test_reopen_success_opens_question_and_relog_keeps_history(self):
        self.log("pain_tolerate", "synthetic original answer")
        before = self.answer_bytes()
        self.assertEqual(self.state()["position"]["next_key"], "pain_complaints")
        reopened = json.loads(self.cli(
            "reopen", "--key", "pain_tolerate",
            "--reason", "re-answer after misheard word", "--actor", "user",
        ).stdout)
        self.assertTrue(reopened["question_open"])
        self.assertTrue(reopened["original_bytes_preserved"])
        self.assertTrue(self.answer_bytes().startswith(before))
        state = self.state()
        self.assertIn("pain_tolerate", state["position"]["open_keys"])
        self.assertEqual(state["position"]["next_key"], "pain_tolerate")
        # Runner surface asks the reopened exact question again.
        nxt = json.loads(self.runner("--next").stdout)
        self.assertEqual(nxt["next_key"], "pain_tolerate")
        self.assertEqual(nxt["next_question"],
                         self.registry["phases"][0]["questions"][0]["question"])
        # Re-logging keeps original bytes and moves position forward normally.
        self.log("pain_tolerate", "synthetic corrected complete answer")
        after = self.answer_bytes()
        self.assertTrue(after.startswith(before))
        state = self.state()
        self.assertEqual(state["position"]["open_keys"], [])
        self.assertEqual(state["position"]["next_key"], "pain_complaints")
        answer = next(a for a in state["answers"] if a["key"] == "pain_tolerate")
        self.assertEqual(answer["text"], "synthetic corrected complete answer")
        self.assertNotIn("open", answer)
        # Runner also sees the new position.
        status = json.loads(self.runner("--status").stdout)
        self.assertEqual(status["next"]["next_key"], "pain_complaints")
        self.assertIn("pain_tolerate", status["phases"][0]["done"])

    def test_slot_dropping_amendment_refuses_until_reopened_then_asks_missing(self):
        self.complete_m02()
        before = self.answer_bytes()
        pos = self.state()["position"]
        self.assertEqual(pos["next_key"], "pain_behavior")
        incomplete = self.text(
            "short.txt",
            "[complaints]\nsynthetic complaint one\n\n[unchanged]\nsynthetic unchanged",
        )
        refused = self.cli(
            "amend", "--key", "pain_complaints", "--answer-file", incomplete,
            "--said-file", incomplete,
            "--reason", "shorten answer", ok=False,
        )
        self.assertIn("drop required slots below minimum", refused.stderr)
        self.assertIn("flow/repair_amend.py reopen", refused.stderr)
        self.assertEqual(self.answer_bytes(), before)
        self.assertEqual(self.state()["position"], pos)
        # Explicit reopen opens the question and moves current place to it.
        reopened = json.loads(self.cli(
            "reopen", "--key", "pain_complaints",
            "--reason", "replace answer and refill missing complaint",
            "--actor", "user",
        ).stdout)
        self.assertTrue(reopened["question_open"])
        self.assertEqual(reopened["next_key"], "pain_complaints")
        self.assertTrue(self.answer_bytes().startswith(before))
        # Now the slot-dropping amendment succeeds but stays open asking for part.
        amended = json.loads(self.cli(
            "amend", "--key", "pain_complaints", "--answer-file", incomplete,
            "--said-file", incomplete,
            "--reason", "replace answer", "--actor", "user",
        ).stdout)
        self.assertTrue(amended["question_open"])
        self.assertFalse(amended["slot_progress"]["complete"])
        self.assertIn("need 2 more complaints", amended["slot_progress"]["remaining_text"])
        self.assertTrue(amended["original_bytes_preserved"])
        self.assertTrue(amended["position_unchanged"])
        state = self.state()
        self.assertIn("pain_complaints", state["position"]["open_keys"])
        self.assertEqual(state["position"]["next_key"], "pain_complaints")
        self.assertIn("need 2 more complaints",
                      state["open_slot_progress"]["pain_complaints"]["remaining_text"])
        answer = next(a for a in state["answers"] if a["key"] == "pain_complaints")
        self.assertTrue(answer["open"])
        self.assertEqual(answer["text"], Path(incomplete).read_text().strip())
        # Exact question the surface asks is still the canonical wording.
        nxt = json.loads(self.runner("--next").stdout)
        self.assertEqual(nxt["next_key"], "pain_complaints")
        self.assertEqual(nxt["next_question"],
                         self.registry["phases"][0]["questions"][1]["question"])


class MirrorEffectiveHashTests(ReopenMirrorTestBase):
    def test_mirror_effective_hash_matches_effective_answer_state(self):
        self.complete_m02()
        original_state = self.state()
        original_m01 = next(
            a for a in original_state["answers"] if a["key"] == "pain_tolerate"
        )
        replacement = self.text("amend.txt", "synthetic effective replacement text")
        self.cli("amend", "--key", "pain_tolerate", "--answer-file", replacement,
                 "--said-file", replacement,
                 "--reason", "correct wording", "--actor", "user")
        state = self.state()
        effective_m01 = next(
            a for a in state["answers"] if a["key"] == "pain_tolerate"
        )
        self.assertEqual(effective_m01["original_sha256"], original_m01["original_sha256"])
        self.assertEqual(effective_m01["text"], "synthetic effective replacement text")
        before_bytes = self.answer_bytes()
        plan = sm.plan_answers_file(self.answer_path())
        # Plan is read-only and never authoritative or advancing flow.
        self.assertEqual(self.answer_bytes(), before_bytes)
        self.assertFalse(plan["authoritative"])
        self.assertFalse(plan["advances_flow_position"])
        self.assertFalse(plan["writes_answers_file"])
        self.assertEqual(plan["effective_answer_state_sha256"],
                         state["effective_answer_state_sha256"])
        self.assertTrue(plan["mirror_effective_hash_matches_state"])
        self.assertIn("pain_tolerate", plan["amended_keys"])
        item = next(i for i in plan["items"] if i["questionKey"] == "pain_tolerate")
        self.assertEqual(item["answer"], "synthetic effective replacement text")
        self.assertEqual(item["effective_answer_sha256"],
                         effective_m01["effective_sha256"])
        self.assertEqual(item["answer_sha256"], effective_m01["effective_sha256"])
        self.assertEqual(item["original_answer_sha256"],
                         original_m01["original_sha256"])
        self.assertTrue(item["amendment_ids"])
        # The M02 effective answer hash also matches its state entry.
        effective_m02 = next(
            a for a in state["answers"] if a["key"] == "pain_complaints"
        )
        item2 = next(i for i in plan["items"] if i["questionKey"] == "pain_complaints")
        self.assertEqual(item2["effective_answer_sha256"],
                         effective_m02["effective_sha256"])
        # saveAnswer adapter receives effective text and mirror receipt keeps hash.
        sent = []
        receipt = sm.mirror_answers_file(
            self.answer_path(), save_answer=lambda p: sent.append(p) or {"ok": True}
        )
        self.assertEqual(receipt["effective_answer_state_sha256"],
                         state["effective_answer_state_sha256"])
        self.assertTrue(receipt["mirror_effective_hash_matches_state"])
        m01_payload = next(p for p in sent if p["questionKey"] == "pain_tolerate")
        self.assertEqual(m01_payload["answer"], "synthetic effective replacement text")
        self.assertEqual(self.answer_bytes(), before_bytes)
        self.assertEqual(self.state()["effective_answer_state_sha256"],
                         state["effective_answer_state_sha256"])

    def test_mirror_never_advances_position_or_rewrites_answers(self):
        self.log("pain_tolerate", "synthetic answer one")
        before = self.answer_bytes()
        pos = self.state()["position"]
        for _ in range(3):
            sm.plan_answers_file(self.answer_path())
            sm.mirror_answers_file(self.answer_path())
        self.assertEqual(self.answer_bytes(), before)
        self.assertEqual(self.state()["position"], pos)
        self.assertEqual(self.state()["position"]["next_key"], "pain_complaints")


class EndToEndIntegrationTests(ReopenMirrorTestBase):
    def test_repair_meta_runner_mirror_position_integrity(self):
        self.log("pain_tolerate", "synthetic original answer one")
        before = self.answer_bytes()
        pos = self.state()["position"]
        # Meta talk and design pause do not fill answers or move position.
        meta = self.router.route("what does this question mean?")
        self.assertEqual(meta["intent"], "meta")
        self.assertTrue(meta["position_unchanged"])
        design = self.router.route("let's talk about the design of this flow")
        self.assertTrue(design["flow_paused"])
        self.assertFalse(design["build_authorized"])
        self.assertTrue(design["position_unchanged"])
        self.assertEqual(self.state()["position"], pos)
        self.assertEqual(self.answer_bytes(), before)
        # Resume, then amend; mirror effective hash matches state and runner.
        self.router.route("resume", execute=True)
        replacement = self.text("amend.txt", "synthetic amended answer one")
        amended = json.loads(self.cli(
            "amend", "--key", "pain_tolerate", "--answer-file", replacement,
            "--said-file", replacement,
            "--reason", "correct answer", "--actor", "user",
        ).stdout)
        self.assertTrue(amended["original_bytes_preserved"])
        self.assertTrue(amended["position_unchanged"])
        state = self.state()
        plan = sm.plan_answers_file(self.answer_path())
        self.assertEqual(plan["effective_answer_state_sha256"],
                         state["effective_answer_state_sha256"])
        self.assertTrue(plan["mirror_effective_hash_matches_state"])
        # Reopen the same question, then re-log corrected answer; every surface agrees.
        reopened = json.loads(self.cli(
            "reopen", "--key", "pain_tolerate",
            "--reason", "re-answer with corrected complete words",
            "--actor", "user",
        ).stdout)
        self.assertEqual(reopened["next_key"], "pain_tolerate")
        self.assertEqual(self.router.status()["position"]["next_key"], "pain_tolerate")
        nxt = json.loads(self.runner("--next").stdout)
        self.assertEqual(nxt["next_key"], "pain_tolerate")
        self.log("pain_tolerate", "synthetic re-logged final answer")
        final_state = self.state()
        self.assertEqual(final_state["position"]["next_key"], "pain_complaints")
        self.assertEqual(final_state["position"]["open_keys"], [])
        self.assertEqual(self.router.status()["position"]["next_key"], "pain_complaints")
        status = json.loads(self.runner("--status").stdout)
        self.assertEqual(status["next"]["next_key"], "pain_complaints")
        final_plan = sm.plan_answers_file(self.answer_path())
        self.assertEqual(final_plan["effective_answer_state_sha256"],
                         final_state["effective_answer_state_sha256"])
        self.assertTrue(final_plan["mirror_effective_hash_matches_state"])
        item = next(i for i in final_plan["items"]
                    if i["questionKey"] == "pain_tolerate")
        self.assertEqual(item["answer"], "synthetic re-logged final answer")
        self.assertTrue(self.answer_bytes().startswith(before))


if __name__ == "__main__":
    unittest.main()
