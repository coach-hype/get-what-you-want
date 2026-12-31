"""What this is: proof that every crisis phrase gets the help text on every route, and nothing else."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import commitment_ledger  # noqa: E402
import crisis  # noqa: E402
import dialogue_state  # noqa: E402
import meta_router  # noqa: E402
import reply_obligations as ro  # noqa: E402
import unschedule  # noqa: E402
from ssot import loader  # noqa: E402

DAY = "2026-12-20"
BOOK = loader.load_config().playbook
HELP = BOOK.crisis_protocol


class CrisisCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.env = {**os.environ, "GET_WHAT_YOU_WANT_ANSWERS_DIR": tmp.name}

    def words(self, text):
        path = self.dir / "words.txt"
        path.write_text(text)
        return str(path)

    def run_tool(self, tool, *args, code=0):
        run = subprocess.run([sys.executable, str(ROOT / tool), *args],
                             capture_output=True, text=True, env=self.env, cwd=ROOT)
        self.assertEqual(run.returncode, code, run.stderr)
        return json.loads(run.stdout)

    def runner(self, *args, code=0):
        return self.run_tool("flow_runner.py", "--date", DAY, *args, code=code)

    def assert_help_only(self, out):
        self.assertEqual(out["say"], HELP)
        action = (out.get("turn_envelope") or out)["next_action"]
        self.assertEqual(action, {"type": "crisis", "message": HELP})
        self.assertNotIn("next_in_phase", out)
        self.assertNotIn("next_step", out)
        self.assertNotIn("next_question", out)

    def saved(self):
        return (self.dir / f"answers-{DAY}.md").read_text()


class EveryPhrase(CrisisCase):
    """Each phrase in the settings, through each of the four routes."""

    def each(self):
        for phrase in BOOK.crisis_phrases:
            with self.subTest(phrase), tempfile.TemporaryDirectory() as tmp:
                yield Path(tmp), f"Made up: some days I think {phrase.upper()}, okay"

    def in_process(self, folder, text, partial=False):
        """Run the runner's own functions, so every phrase is quick to check."""
        import flow_runner as fr
        words = folder / "w.txt"
        words.write_text(text)
        crisis_hold = crisis.has_phrase(words.read_text())
        self.assertTrue(crisis_hold)
        printed = []
        with mock.patch.object(fr, "ANSWERS_DIR", folder), \
                mock.patch("builtins.print", lambda *a, **k: printed.append(a[0])):
            crisis.hold(folder, DAY)
            now = fr.now_local()
            if partial:
                fr.append_block(DAY, "### M01 pain_tolerate — skipped (no answer)\n")
                fr.log_partial(DAY, "pain_complaints", "complaints", now, text)
            else:
                fr.log_answer(DAY, "pain_tolerate", now, text)
        return json.loads(printed[-1])

    def test_log(self):
        for folder, text in self.each():
            self.assert_help_only(self.in_process(folder, text))

    def test_partial(self):
        for folder, text in self.each():
            self.assert_help_only(self.in_process(folder, text, partial=True))

    def test_router(self):
        for folder, text in self.each():
            out = meta_router.MetaRouter(folder, date=DAY).route(text)
            self.assertEqual((out["intent"], out["response"]), ("crisis", HELP))
            self.assertEqual(out["next_action"], crisis.action())
            self.assertNotIn(text, json.dumps(out))

    def test_space(self):
        sys.path.insert(0, str(ROOT / "space"))
        self.addCleanup(sys.path.remove, str(ROOT / "space"))
        import flow_runner as fr
        import sync
        for folder, text in self.each():
            with mock.patch.object(fr, "ANSWERS_DIR", folder):
                self.assertEqual(sync.add(fr, DAY, "pain_tolerate", text)["say"], HELP)
                self.assertTrue(crisis.held(folder, DAY))


class RealCommands(CrisisCase):
    TEXT = "Made up: I want to kill myself"

    def test_log_keeps_the_words_and_holds_until_resume(self):
        out = self.runner("--log", "pain_tolerate", "--answer-file", self.words(self.TEXT))
        self.assert_help_only(out)
        self.assertIn(self.TEXT, self.saved())
        for mode in ("--next", "--nudge"):
            self.assert_help_only(self.runner(mode))
        self.assertNotIn("nudge", self.saved())
        self.run_tool("flow/meta_router.py", "route", "--date", DAY, "--execute",
                      "--utterance-file", self.words("resume"))
        self.assertEqual(self.runner("--next")["next_key"], "pain_complaints")

    def test_partial(self):
        self.runner("--skip", "pain_tolerate")
        self.assert_help_only(self.runner("--partial", "pain_complaints", "--slot", "complaints",
                                          "--answer-file", self.words(self.TEXT)))

    def test_a_refusal_still_helps(self):
        out = self.runner("--log", "pain_behavior", "--answer-file", self.words(self.TEXT), code=1)
        self.assertEqual(out, {"say": HELP, "next_action": crisis.action()})

    def test_page_answer_out_of_order_still_helps(self):
        self.run_tool("space/sync.py", "add", "--date", DAY, "--key", "pain_behavior",
                      "--answer-file", self.words(self.TEXT))
        entry = self.run_tool("space/sync.py", "file")[0]
        self.assertEqual((entry["status"], entry["say"]), ("refused", HELP))

    def test_changing_an_answer(self):
        self.runner("--log", "pain_tolerate", "--answer-file", self.words("made up"))
        words = self.words(self.TEXT)
        out = self.run_tool("flow/repair_amend.py", "amend", "--date", DAY, "--key", "pain_tolerate",
                            "--answer-file", words, "--said-file", words,
                            "--reason", "made up", "--actor", "user")
        self.assert_help_only(out)

    def test_a_refused_change_still_helps(self):
        self.runner("--log", "pain_tolerate", "--answer-file", self.words("made up"))
        said = self.dir / "said.txt"
        said.write_text(self.TEXT, "utf-8")
        out = self.run_tool("flow/repair_amend.py", "amend", "--date", DAY, "--key", "pain_tolerate",
                            "--answer-file", self.words("not their words"), "--said-file", str(said),
                            "--reason", "made up", "--actor", "user", code=1)
        self.assertEqual(out, {"say": HELP, "next_action": crisis.action()})
        self.assertTrue(crisis.held(self.dir, DAY))

    def test_words_never_become_a_to_do(self):
        text = f"{loader.load_config().commitments.action_marker} {self.TEXT}"
        self.runner("--log", "pain_tolerate", "--answer-file", self.words(text))
        self.assertEqual(commitment_ledger.list_items(self.dir)["items"], [])
        with self.assertRaises(commitment_ledger.LedgerError):
            commitment_ledger.propose(self.dir, DAY, "pain_tolerate", self.TEXT)


class HoldTests(CrisisCase):
    def test_help_said_in_other_words_still_holds_the_next_question(self):
        out = self.run_tool("flow/crisis.py", "hold", "--date", DAY)
        self.assertEqual((out["kind"], out["say"]), ("crisis", HELP))
        self.assertEqual(self.runner("--next", "--say")["say"], HELP)
        words = self.words("resume")
        self.run_tool("flow/meta_router.py", "route", "--date", DAY,
                      "--utterance-file", words, "--execute")
        self.assertNotEqual(self.runner("--next", "--say")["say"], HELP)

    def test_the_hold_gives_help_even_when_it_cannot_be_saved(self):
        blocker = self.dir / "a-file"
        blocker.write_text("")
        out = self.run_tool("flow/crisis.py", "hold", "--date", DAY,
                            "--answers-dir", str(blocker / "answers"))
        self.assertEqual(out["say"], HELP)

    def test_design_talk_and_pause_keep_the_hold(self):
        crisis.hold(self.dir, DAY)
        router = meta_router.MetaRouter(self.dir, date=DAY)
        router.route("pause", execute=True)
        self.assertTrue(crisis.held(self.dir, DAY))
        router.route("resume", execute=True)
        self.assertFalse(crisis.held(self.dir, DAY))

    def test_an_ordinary_pause_is_not_a_crisis(self):
        meta_router.MetaRouter(self.dir, date=DAY).route("pause", execute=True)
        self.assertFalse(crisis.held(self.dir, DAY))
        crisis.release(self.dir, DAY)
        self.assertTrue(meta_router.MetaRouter(self.dir, date=DAY).status()["paused"])

    def test_the_next_day_starts_fresh(self):
        crisis.hold(self.dir, DAY)
        self.assertFalse(crisis.held(self.dir, "2026-12-21"))

    def test_a_reply_rebuilt_after_a_crash_is_the_help_text(self):
        block = f"### M01 pain_tolerate — scheduled x, actual 09:00\n{RealCommands.TEXT}\n"
        (self.dir / f"answers-{DAY}.md").write_text(f"# Answers {DAY}\n{block}")
        store = ro.ObligationStore(self.dir)
        store.reconcile(date=DAY)
        envelope = store.snapshot()["obligations"][0]["reply"]["turn_envelope"]
        self.assertEqual(envelope["next_action"], crisis.action())

    def test_onboarding_answer(self):
        first = unschedule.first_question(self.dir)
        key = first.get("key") or first["question_key"]
        out = unschedule.save_onboarding_answer(self.dir, key, RealCommands.TEXT)
        self.assertEqual((out["say"], out["next_action"]), (HELP, crisis.action()))

    def test_an_empty_help_action_is_refused(self):
        import flow_runner as fr
        with self.assertRaises(dialogue_state.DialogueStateError):
            dialogue_state.compose_turn_envelope(
                turn="log", outcome=crisis.OUTCOME, acknowledgement="ok",
                dialogue_state=fr.build_turn_state(DAY, None),
                next_action={"type": "crisis", "message": ""})


class ContactTests(unittest.TestCase):
    def test_every_us_number_in_the_text_has_a_link(self):
        links = " ".join(c.href for c in loader.load_config().crisis.contacts)
        for number in ("988", "741741", "18006624357"):
            self.assertIn(number, links)

    def test_an_older_own_config_gets_the_new_lines(self):
        own = json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE))
        own.pop("crisis")
        own["replies"].pop("nothing_due")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "own-settings.json"
            path.write_text(json.dumps(own))
            config = loader.load_config(path)
        self.assertTrue(config.crisis.contacts and config.replies.nothing_due)


if __name__ == "__main__":
    unittest.main()
