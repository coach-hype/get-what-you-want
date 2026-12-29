"""Acceptance tests for COA-1420 provenance, honest pause wording, and conformance.

Every answer is synthetic and lives in a fresh temporary directory under a fake
HOME; tests never read live answers. They prove:
  - a fully logged day passes, a deliberate skip passes as skipped, and only
    an unanswered question with no skip fails and names its key;
  - a runner envelope carries the SSOT provenance mark, voice commands carry
    the SSOT lead-in separately from exact text, and meta-router results carry
    no provenance key;
  - changing the wording in a config copy changes the output;
  - a forced write failure makes no "Logged" or "saved" claim, and pause and
    watchdog texts claim no "saved";
  - old state without provenance still reconciles and lists owed turns.
"""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import reply_obligations as ro  # noqa: E402
from ssot import loader  # noqa: E402
from tests.test_store import DAY, StoreCase, answers_text  # noqa: E402


def registry_pairs():
    return [
        (question.id, question.key)
        for phase in loader.load_registry().phases
        for question in phase.questions
    ]


def all_keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from all_keys(item)
    elif isinstance(value, list):
        for item in value:
            yield from all_keys(item)


class ConformanceCase(StoreCase):
    def setUp(self):
        super().setUp()
        os.environ.pop(ro.STATE_DIR_ENV, None)
        self.pairs = registry_pairs()
        self.keys = [key for _qid, key in self.pairs]

    def check(self, date=DAY):
        return self.run_tool(
            "flow/conformance.py",
            "--answers-dir", str(self.answers),
            "--date", date,
        )

    def answer_file(self, text="synthetic answer"):
        path = self.tmp / "answer.txt"
        path.write_text(text, encoding="utf-8")
        return path

    def write_logged(self, pairs):
        return self.write_day(
            DAY,
            *[(qid, key, f"synthetic answer for {key}") for qid, key in pairs],
        )


class ConformanceReportTests(ConformanceCase):
    def test_fully_logged_day_passes(self):
        self.write_logged(self.pairs)
        proc = self.check()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["command"], "conformance")
        self.assertEqual(report["date"], DAY)
        self.assertEqual(report["registry_order"], self.keys)
        self.assertEqual([entry["key"] for entry in report["filed"]], self.keys)
        self.assertTrue(all(entry["status"] == "logged" for entry in report["filed"]))
        self.assertEqual(report["asked"], [])
        self.assertEqual(report["missing"], [])

    def test_skipped_question_passes_and_shows_skipped(self):
        skip_id, skip_key = self.pairs[0]
        skip_block = f"### {skip_id} {skip_key} — skipped (no answer)\n"
        rest = answers_text(
            DAY,
            *[(qid, key, f"synthetic answer for {key}")
              for qid, key in self.pairs[1:]],
        ).split("\n\n", 1)[1]
        (self.answers / f"answers-{DAY}.md").write_text(
            f"# Answers {DAY}\n\n{skip_block}\n{rest}", encoding="utf-8")
        proc = self.check()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        entry = next(item for item in report["filed"] if item["key"] == skip_key)
        self.assertEqual(entry, {"id": skip_id, "key": skip_key, "status": "skipped"})

    def test_later_log_of_a_skipped_key_is_logged(self):
        qid, key = self.pairs[0]
        path = self.answers / f"answers-{DAY}.md"
        skip_block = f"### {qid} {key} — skipped (no answer)\n"
        log_body = answers_text(DAY, (qid, key, "synthetic later answer")).split("\n\n", 1)[1]
        path.write_text(f"# Answers {DAY}\n\n{skip_block}\n{log_body}", encoding="utf-8")
        proc = self.check()
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        entry = next(item for item in report["filed"] if item["key"] == key)
        self.assertEqual(entry["status"], "logged")

    def test_one_unanswered_question_exits_1_and_names_key(self):
        missing_id, missing_key = self.pairs[0]
        self.write_logged(self.pairs[1:])
        proc = self.check()
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(proc.stderr.startswith("REFUSED: no answer and no skip for "))
        self.assertIn(missing_key, proc.stderr)
        self.assertEqual(proc.stderr.count("Fix:"), 1)
        self.assertIn(
            f"Fix: python3 flow_runner.py --date {DAY} --next", proc.stderr
        )
        report = json.loads(proc.stdout)
        self.assertFalse(report["ok"])
        self.assertEqual(report["missing"], [missing_key])
        self.assertEqual(
            next(item for item in report["registry_order"] if item == missing_key),
            missing_key,
        )
        self.assertNotIn(missing_id, report["missing"])

    def test_missing_files_mean_all_missing_and_nothing_asked(self):
        proc = self.check()
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        self.assertEqual(report["asked"], [])
        self.assertEqual(report["filed"], [])
        self.assertEqual(report["missing"], self.keys)

    def test_real_runner_log_files_answer_and_asks_next(self):
        first_id, first_key = self.pairs[0]
        second_id, second_key = self.pairs[1]
        next_proc = self.run_tool("flow_runner.py", "--date", DAY, "--next")
        self.assertEqual(next_proc.returncode, 0, next_proc.stderr)
        proc = self.run_tool(
            "flow_runner.py", "--date", DAY, "--log", first_key,
            "--answer-file", str(self.answer_file()),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(self.check().stdout)
        self.assertEqual(report["filed"][0]["id"], first_id)
        self.assertEqual(report["filed"][0]["key"], first_key)
        self.assertEqual(report["filed"][0]["status"], "logged")
        asked = [item["key"] for item in report["asked"]]
        self.assertEqual(asked[:2], [first_key, second_key])
        self.assertEqual(report["asked"][0], {"id": first_id, "key": first_key})
        self.assertEqual(report["asked"][1], {"id": second_id, "key": second_key})


class ProvenanceAndWordingTests(ConformanceCase):
    def test_runner_mark_lead_in_exact_text_and_meta_without_mark(self):
        wording = self.config["wording"]
        first_id, first_key = self.pairs[0]
        proc = self.run_tool(
            "flow_runner.py", "--date", DAY, "--log", first_key,
            "--answer-file", str(self.answer_file()),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        envelope = payload["turn_envelope"]
        self.assertEqual(envelope["provenance"], wording["provenance"])
        self.assertEqual(envelope["next_action"]["key"], self.pairs[1][1])
        loader.clear_cache()
        import voice_adapter as va
        adapter = va.VoiceAdapter()
        result = adapter.submit_turn(envelope)
        start = next(
            command for command in result["commands"]
            if command["type"] == "start_generation"
        )
        self.assertEqual(start["provenance"], wording["provenance"])
        self.assertEqual(start["spoken_lead_in"], wording["spoken_lead_in"])
        self.assertEqual(start["text"], envelope["next_action"]["question"])
        self.assertEqual(
            start["text_sha256"],
            va.sha256_text(envelope["next_action"]["question"]),
        )
        prompt = adapter.prompt(result["payload"]["prompt_id"])
        self.assertEqual(prompt["provenance"], wording["provenance"])
        self.assertEqual(prompt["spoken_lead_in"], wording["spoken_lead_in"])
        self.assertEqual(prompt["text"], envelope["next_action"]["question"])
        self.assertNotIn(wording["spoken_lead_in"], prompt["text"])
        complete = adapter.handle_event({
            "type": "generation_complete",
            "generation_id": start["generation_id"],
        })
        play = next(
            command for command in complete["commands"]
            if command["type"] == "play"
        )
        self.assertEqual(play["provenance"], wording["provenance"])
        self.assertEqual(play["spoken_lead_in"], wording["spoken_lead_in"])
        self.assertEqual(play["text"], envelope["next_action"]["question"])
        self.assertEqual(
            play["text_sha256"],
            va.sha256_text(envelope["next_action"]["question"]),
        )
        utterance = self.tmp / "utterance.txt"
        utterance.write_text("what's left?", encoding="utf-8")
        meta = self.run_tool(
            "flow/meta_router.py", "--answers-dir", str(self.answers), "--date", DAY,
            "route", "--utterance-file", str(utterance),
        )
        self.assertEqual(meta.returncode, 0, meta.stderr)
        meta_result = json.loads(meta.stdout)
        self.assertNotIn("provenance", set(all_keys(meta_result)))

    def run_python(self, code, stdin_text=None):
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=ROOT, env=dict(os.environ, PYTHONPATH=str(ROOT / "flow")), input=stdin_text,
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def test_changing_wording_in_config_copy_changes_outputs(self):
        changed = {
            "spoken_lead_in": "Synthetic lead in.",
            "provenance": "synthetic-mark",
            "place_unchanged": "the synthetic place stays",
        }
        self.config["wording"].update(changed)
        self.save_config()
        proc = self.run_tool("flow_runner.py", "--date", DAY, "--next")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(
            payload["turn_envelope"]["provenance"], changed["provenance"]
        )
        voice_script = (
            "import json, sys\n"
            "import voice_adapter as va\n"
            "envelope = json.load(sys.stdin)\n"
            "adapter = va.VoiceAdapter()\n"
            "result = adapter.submit_turn(envelope)\n"
            "start = next(c for c in result['commands'] "
            "if c['type'] == 'start_generation')\n"
            "done = adapter.handle_event({'type': 'generation_complete', "
            "'generation_id': start['generation_id']})\n"
            "play = next(c for c in done['commands'] if c['type'] == 'play')\n"
            "prompt = dict(adapter.prompt(result['payload']['prompt_id']))\n"
            "print(json.dumps({'start': start, 'play': play, 'prompt': prompt}))\n"
        )
        voice = json.loads(self.run_python(
            voice_script, json.dumps(payload["turn_envelope"])
        ))
        for field in ("start", "play", "prompt"):
            self.assertEqual(voice[field]["provenance"], changed["provenance"])
            self.assertEqual(
                voice[field]["spoken_lead_in"], changed["spoken_lead_in"]
            )
            self.assertEqual(
                voice[field]["text"],
                payload["turn_envelope"]["next_action"]["question"],
            )
        wording_script = (
            "import json\n"
            "import meta_router, watchdog\n"
            "print(json.dumps({"
            "'design': meta_router.DESIGN_PAUSE_TEXT, "
            "'pause': meta_router.PAUSE_TEXT, "
            "'safe': watchdog.SAFE, 'copy': watchdog.COPY}))\n"
        )
        texts = json.loads(self.run_python(wording_script))
        for text in (
            texts["design"], texts["pause"], texts["safe"],
            *texts["copy"].values(),
        ):
            self.assertIn(changed["place_unchanged"], text)
            self.assertNotIn("saved", text.lower())

    @unittest.skipIf(
        hasattr(os, "geteuid") and os.geteuid() == 0,
        "root ignores a read-only answers folder",
    )
    def test_forced_write_failure_makes_no_logged_or_saved_claim(self):
        first_id, first_key = self.pairs[0]
        original_mode = self.answers.stat().st_mode
        self.answers.chmod(0o500)
        self.addCleanup(lambda: self.answers.chmod(original_mode))
        proc = self.run_tool(
            "flow_runner.py", "--date", DAY, "--log", first_key,
            "--answer-file", str(self.answer_file()),
        )
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(proc.stderr.startswith("REFUSED:"))
        self.assertEqual(proc.stderr.count("Fix:"), 1)
        output = proc.stdout + proc.stderr
        self.assertNotIn("Logged", output)
        self.assertNotIn("saved", output)

    def test_pause_and_watchdog_texts_have_no_saved_claim(self):
        loader.clear_cache()
        import meta_router as mr
        import watchdog as wd
        place = self.config["wording"]["place_unchanged"]
        for text in (mr.DESIGN_PAUSE_TEXT, mr.PAUSE_TEXT):
            self.assertNotIn("saved", text.lower())
            self.assertIn(place, text)
            self.assertIn("no answer was logged", text.lower())
        for text in (wd.SAFE, *wd.COPY.values()):
            self.assertNotIn("saved", text.lower())
            self.assertIn(place, text)
            self.assertIn("nothing was logged or skipped", text.lower())

    def test_old_state_without_provenance_reconciles_and_lists_owed(self):
        proc = self.run_tool("flow_runner.py", "--date", DAY, "--next")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        state = self.answers / ro.STATE_DIR_NAME
        for name in ("receipts.json", "obligations.json"):
            path = state / name
            data = json.loads(path.read_text(encoding="utf-8"))
            for record in data.values():
                for holder in ("response", "reply"):
                    block = record.get(holder)
                    if not isinstance(block, dict):
                        continue
                    envelope = block.get("turn_envelope")
                    if isinstance(envelope, dict):
                        envelope.pop("provenance", None)
            path.write_text(
                json.dumps(data, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            self.assertNotIn('"provenance"', path.read_text(encoding="utf-8"))
        reconcile = self.run_tool(
            "flow/reply_obligations.py", "--answers-dir", str(self.answers),
            "reconcile",
        )
        self.assertEqual(reconcile.returncode, 0, reconcile.stderr)
        report = json.loads(reconcile.stdout)
        self.assertTrue(report["ok"])
        self.assertTrue(report["answers_unchanged"])
        owed_proc = self.run_tool(
            "flow/playback_confirmation.py", "--answers-dir", str(self.answers),
            "--date", DAY, "owed",
        )
        self.assertEqual(owed_proc.returncode, 0, owed_proc.stderr)
        owed = json.loads(owed_proc.stdout)
        self.assertTrue(owed["ok"])
        self.assertTrue(owed["owed"])
        mark = self.config["wording"]["provenance"]
        for item in owed["owed"]:
            if item["reply_kind"] != "refusal":
                self.assertEqual(
                    item["reply"]["turn_envelope"]["provenance"], mark
                )


if __name__ == "__main__":
    unittest.main()
