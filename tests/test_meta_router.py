"""Acceptance tests for COA-1414 meta/control router and design pause.

Every answer here is synthetic and lives in a fresh temporary directory under a
fake HOME; tests never read live answers. They prove:
  - status, skip intent, pause, change, and design-talk routing leave flow
    position unchanged;
  - meta talk is annotated and retained verbatim without filling answer slots;
  - design talk pauses the flow and never authorizes a build;
  - explicit control execution calls the runner only when asked, and low
    confidence asks one clarifying question instead of guessing.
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
from ssot import loader  # noqa: E402

DATE = "2026-12-27"


class MetaRouterTestBase(unittest.TestCase):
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
            [sys.executable, str(ROOT / "flow/meta_router.py"),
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

    def partial(self, key, slot, text):
        path = self.text("fragment.txt", text)
        return json.loads(self.runner(
            "--partial", key, "--slot", slot, "--answer-file", path
        ).stdout)


class ClassificationTests(unittest.TestCase):
    def test_allowlist_intents_and_controls(self):
        cases = {
            "what's left?": ("control", "status"),
            "where am I": ("control", "status"),
            "repeat that": ("control", "repeat"),
            "skip": ("control", "skip"),
            "skip this": ("control", "skip"),
            "skip pain_complaints": ("control", "skip"),
            "pause": ("control", "pause"),
            "resume": ("control", "resume"),
            "change that": ("control", "change"),
            "amend pain_tolerate": ("control", "change"),
            "can I skip this?": ("meta", "skip_meta"),
            "what does this question mean?": ("meta", "explain"),
            "where is this from?": ("meta", "attribution"),
            "help": ("meta", "help"),
            "design talk": ("design_talk", None),
            "let's talk about the design": ("design_talk", None),
            "how would you build this system": ("design_talk", None),
            "I feel stuck and tired today": ("answer", None),
        }
        for utterance, (intent, control) in cases.items():
            got_intent, got_control, _matched = mr.classify(utterance)
            self.assertEqual((got_intent, got_control), (intent, control), utterance)


class PositionUnchangedTests(MetaRouterTestBase):
    def test_position_unchanged_across_status_skip_pause_change_and_design(self):
        self.log("pain_tolerate", "synthetic answer one")
        self.partial("pain_complaints", "complaints", "synthetic complaint one")
        before = self.answer_bytes()
        start = self.position()
        self.assertEqual(start["next_key"], "pain_complaints")
        phrases = [
            "what's left?",
            "skip",
            "skip this",
            "skip pain_complaints",
            "pause",
            "resume",
            "change that",
            "design talk",
            "let's talk about the design of this system",
        ]
        for utterance in phrases:
            result = self.router.route(utterance)
            self.assertTrue(result["position_unchanged"], utterance)
            self.assertEqual(result["position_before"], start, utterance)
            self.assertEqual(result["position_after"], start, utterance)
            self.assertFalse(result["answer_written"], utterance)
            self.assertEqual(self.position(), start, utterance)
            self.assertEqual(self.answer_bytes(), before, utterance)
            self.assertFalse(result["build_authorized"], utterance)
        # Pause or design talk must not fire a prompt command.
        paused = self.router.route("resume")  # router route alone does not execute
        self.assertEqual(paused["commands"], [])

    def test_explicit_execute_pause_and_resume_keep_place(self):
        self.log("pain_tolerate", "synthetic answer one")
        before = self.answer_bytes()
        pos = self.position()
        paused = self.router.route("pause", execute=True)
        self.assertTrue(paused["executed"])
        self.assertTrue(paused["flow_paused"])
        self.assertEqual(self.position(), pos)
        self.assertEqual(self.answer_bytes(), before)
        resumed = self.router.route("resume", execute=True)
        self.assertTrue(resumed["executed"])
        self.assertFalse(resumed["flow_paused"])
        self.assertEqual(self.position(), pos)
        self.assertEqual(self.answer_bytes(), before)

    def test_explicit_skip_executes_only_as_commanded(self):
        self.log("pain_tolerate", "synthetic answer one")
        before = self.answer_bytes()
        started = self.position()
        self.assertEqual(started["next_key"], "pain_complaints")
        # Router alone proposes the skip and leaves place untouched.
        proposed = self.router.route("skip this")
        self.assertFalse(proposed["executed"])
        self.assertEqual(self.position(), started)
        self.assertEqual(self.answer_bytes(), before)
        # Explicit execution calls the runner and advances one commanded step.
        done = self.router.route("skip this", execute=True)
        self.assertTrue(done["executed"])
        self.assertIsNotNone(done["runner_receipt"])
        self.assertEqual(done["runner_receipt"]["skipped"], "M02 pain_complaints")
        self.assertEqual(self.position()["next_key"], "pain_behavior")
        self.assertTrue(self.answer_bytes().startswith(before))

    def test_change_never_rewrites_or_advances(self):
        self.log("pain_tolerate", "synthetic original answer")
        before = self.answer_bytes()
        pos = self.position()
        result = self.router.route("change that", execute=True)
        self.assertEqual(result["intent"], "control")
        self.assertEqual(result["control"], "change")
        self.assertFalse(result["executed"])
        self.assertEqual(self.answer_bytes(), before)
        self.assertEqual(self.position(), pos)
        self.assertIn("python3 flow/repair_amend.py amend", result["commands"][0])
        self.assertIn("--said-file", result["commands"][0])
        self.assertNotIn("repair_amend", result["response"])


class MetaRetentionTests(MetaRouterTestBase):
    def test_meta_talk_annotated_and_retained_without_filling_slots(self):
        self.log("pain_tolerate", "synthetic answer one")
        self.partial("pain_complaints", "complaints", "synthetic complaint one")
        before = self.answer_bytes()
        state_before = ra.effective_state(self.answers, DATE)
        pos = state_before["position"]
        for utterance in (
            "what does this question mean?",
            "can I skip this?",
            "why are you asking this?",
            "where is this from?",
        ):
            result = self.router.route(utterance)
            self.assertEqual(result["intent"], "meta", utterance)
            self.assertTrue(result["annotated"], utterance)
            self.assertTrue(result["meta_retained"], utterance)
            self.assertFalse(result["answer_written"], utterance)
            self.assertFalse(result["fills_answer_slot"], utterance)
            self.assertTrue(result["position_unchanged"], utterance)
            self.assertEqual(self.position(), pos, utterance)
            self.assertEqual(self.answer_bytes(), before, utterance)
        state_after = ra.effective_state(self.answers, DATE)
        self.assertEqual(state_after["partials"]["pain_complaints"]["slots"],
                         state_before["partials"]["pain_complaints"]["slots"])
        self.assertEqual(state_after["answers"], state_before["answers"])
        records = self.router.records()["records"]
        self.assertEqual(len(records), 4)
        self.assertEqual(
            [r["utterance"] for r in records],
            ["what does this question mean?", "can I skip this?",
             "why are you asking this?", "where is this from?"],
        )
        for record in records:
            self.assertTrue(record["position_unchanged"])
            self.assertFalse(record["answer_written"])
            self.assertFalse(record["fills_answer_slot"])
            self.assertFalse(record["builds_authorized"])
        # Next action is still the exact current question with remaining slots.
        result = self.router.route("what's left?")
        self.assertEqual(result["next_action"]["key"], "pain_complaints")
        self.assertEqual(result["next_action"]["question"],
                         self.registry["phases"][0]["questions"][1]["question"])
        self.assertIn("need 2 more complaints", result["response"] + " " +
                      result["next_action"]["slot_progress"]["remaining_text"])

    def test_answer_candidate_is_not_retained_as_meta(self):
        self.log("pain_tolerate", "synthetic answer one")
        before = self.answer_bytes()
        pos = self.position()
        result = self.router.route("I feel stuck in my work")
        self.assertEqual(result["intent"], "answer")
        self.assertFalse(result["annotated"])
        self.assertFalse(result["meta_retained"])
        self.assertEqual(self.position(), pos)
        self.assertEqual(self.answer_bytes(), before)
        self.assertEqual(self.router.records()["records"], [])

    def test_low_confidence_classifier_asks_one_clarifying_question(self):
        self.log("pain_tolerate", "synthetic answer one")
        before = self.answer_bytes()
        pos = self.position()
        result = self.router.route(
            "I feel stuck",
            classifier=lambda _t: {"label": "answer", "confidence": 0.2},
        )
        self.assertEqual(result["intent"], "clarify")
        self.assertEqual(result["clarifying_question"], mr.UNSURE_TEXT)
        self.assertEqual(result["response"], mr.UNSURE_TEXT)
        self.assertFalse(result["answer_written"])
        self.assertTrue(result["position_unchanged"])
        self.assertEqual(self.position(), pos)
        self.assertEqual(self.answer_bytes(), before)
        # Unsupported label also clarifies instead of guessing.
        bad = self.router.route(
            "something odd",
            classifier=lambda _t: {"label": "build_now", "confidence": 0.99},
        )
        self.assertEqual(bad["intent"], "clarify")
        self.assertFalse(bad["build_authorized"])


class DesignPauseTests(MetaRouterTestBase):
    def test_design_talk_pauses_flow_and_never_builds(self):
        self.log("pain_tolerate", "synthetic answer one")
        before = self.answer_bytes()
        pos = self.position()
        repo_before = sorted(
            str(p.relative_to(ROOT)) for p in ROOT.iterdir() if p.is_file()
        )
        result = self.router.route("let's talk about the design of this system")
        self.assertEqual(result["intent"], "design_talk")
        self.assertTrue(result["design_talk"])
        self.assertTrue(result["flow_paused"])
        self.assertTrue(result["annotated"])
        self.assertFalse(result["answer_written"])
        self.assertFalse(result["fills_answer_slot"])
        self.assertFalse(result["build_authorized"])
        self.assertEqual(result["commands"], [])
        self.assertIsNone(result["next_action"])
        self.assertTrue(result["position_unchanged"])
        self.assertEqual(self.position(), pos)
        self.assertEqual(self.answer_bytes(), before)
        repo_after = sorted(
            str(p.relative_to(ROOT)) for p in ROOT.iterdir() if p.is_file()
        )
        self.assertEqual(repo_after, repo_before)
        status = self.router.status()
        self.assertTrue(status["paused"])
        self.assertEqual(status["pause_reason"], "design_talk")
        self.assertEqual(status["position"], pos)
        records = self.router.records()["records"]
        self.assertEqual(records[-1]["intent"], "design_talk")
        self.assertTrue(records[-1]["design_talk"])
        self.assertFalse(records[-1]["builds_authorized"])
        # Resume clears the design pause without moving place.
        resumed = self.router.route("resume", execute=True)
        self.assertFalse(resumed["flow_paused"])
        self.assertEqual(self.position(), pos)
        self.assertEqual(self.answer_bytes(), before)


class CliTests(MetaRouterTestBase):
    def test_cli_route_status_and_records(self):
        self.log("pain_tolerate", "synthetic answer one")
        pos = self.position()
        file = self.text("say.txt", "what's left?")
        routed = json.loads(self.cli("route", "--utterance-file", file).stdout)
        self.assertEqual(routed["control"], "status")
        self.assertTrue(routed["position_unchanged"])
        self.assertEqual(self.position(), pos)
        status = json.loads(self.cli("status").stdout)
        self.assertEqual(status["position"], pos)
        records = json.loads(self.cli("records").stdout)
        self.assertEqual(records["records"][-1]["utterance"], "what's left?")
        self.assertEqual(self.position(), pos)

    def test_cli_classifier_low_confidence_and_bad_file(self):
        self.log("pain_tolerate", "synthetic answer one")
        pos = self.position()
        file = self.text("say.txt", "I feel stuck")
        routed = json.loads(self.cli(
            "route", "--utterance-file", file,
            "--classifier-label", "answer", "--confidence", "0.30",
        ).stdout)
        self.assertEqual(routed["intent"], "clarify")
        self.assertEqual(self.position(), pos)
        refused = self.cli("route", "--utterance-file", str(self.tmp / "none.txt"),
                           ok=False)
        self.assertIn("utterance file not found", refused.stderr)


if __name__ == "__main__":
    unittest.main()
