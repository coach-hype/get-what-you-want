"""Acceptance tests for COA-1409 durable reply obligations and reconciliation.

All temporary answers and obligation state live in fresh synthetic temp
directories under a fake HOME; tests never read live answers. They prove:
  - every accepted runner input/commit ends in a validated prompt,
    confirmation, refusal with one fix, or explicit close;
  - kill-after-commit recovery rebuilds the owed turn from the answers-file
    commit receipt and delivers it exactly once in effect;
  - duplicate hooks fire twice but produce one delivery effect;
  - obligations rebuild safely from receipts, and recovery never rolls back
    or rewrites answers files;
  - the delivery gate rejects malformed replies and fallback delivery lands
    when the primary sink fails.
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

import dialogue_state  # noqa: E402
import registry as registry_mod  # noqa: E402
import reply_obligations as ro  # noqa: E402
from ssot import loader  # noqa: E402


def write_config(tmp, answers_dir):
    config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
    config["timezone"] = "Europe/London"
    config["timezone_label"] = "GMT"
    config["paths"]["answers_dir"] = str(answers_dir)
    path = Path(tmp) / loader.LOCAL_CONFIG_NAME
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return path


def runner_env(tmp, answers_dir, config_path):
    env = dict(os.environ)
    env["HOME"] = str(Path(tmp) / "fake-home")
    env["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(answers_dir)
    env["GET_WHAT_YOU_WANT_CONFIG"] = str(config_path)
    env.pop(ro.STATE_DIR_ENV, None)
    return env


def run_runner(env, *args, check=True):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "flow_runner.py"), *args],
        env=env,
        capture_output=True,
        text=True,
    )
    if check and proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return proc


def run_obligations_cli(env, *args, check=True):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "flow/reply_obligations.py"), *args],
        env=env,
        capture_output=True,
        text=True,
    )
    if check and proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return proc


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


KILL_WRAPPER = r"""
import os, sys
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/flow"]
import flow_runner

original_append = flow_runner.append_block

def append_then_die(date, block):
    original_append(date, block)
    os._exit(137)

flow_runner.append_block = append_then_die
mode = sys.argv[2]
date = "2026-12-27"
if mode == "log":
    flow_runner.log_answer(
        date, "pain_tolerate", flow_runner.resolve_actual("07:40", date),
        "synthetic kill-after-commit answer",
    )
elif mode == "partial":
    flow_runner.log_partial(
        date, "pain_complaints", "complaints",
        flow_runner.resolve_actual("08:00", date),
        "synthetic kill-after-commit fragment",
    )
elif mode == "skip":
    flow_runner.skip_answer(date, "pain_tolerate")
elif mode == "nudge":
    flow_runner.nudge(date)
else:
    raise SystemExit(f"unknown mode {mode}")
"""


class ObligationTestBase(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self.answers_dir = self.tmp / "answers"
        self.answers_dir.mkdir()
        self.config_path = write_config(self.tmp, self.answers_dir)
        self.env = runner_env(self.tmp, self.answers_dir, self.config_path)
        self.registry = registry_mod.load_registry(ROOT)
        self.canonical = dialogue_state.canonical_question_map(self.registry)

    def tearDown(self):
        self._td.cleanup()

    def state_dir(self):
        return self.answers_dir / ro.STATE_DIR_NAME

    def answers_path(self, date="2026-12-27"):
        return self.answers_dir / f"answers-{date}.md"

    def kill_after_commit(self, mode, *, seed=None):
        if seed:
            run_runner(self.env, "--date", "2026-12-27", "--skip", seed)
        proc = subprocess.run(
            [sys.executable, "-c", KILL_WRAPPER, str(ROOT), mode],
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 137, proc.stderr)
        self.assertTrue(self.answers_path().exists())
        if seed is None:
            self.assertFalse(self.state_dir().exists())


class KillAfterCommitRecoveryTests(ObligationTestBase):
    def test_kill_after_log_commit_recovers_owed_turn_exactly_once(self):
        self.kill_after_commit("log")
        before_bytes = self.answers_path().read_bytes()
        before_hash = sha256_file(self.answers_path())

        proc = run_obligations_cli(self.env, "reconcile")
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["receipts_recovered"], 1)
        self.assertEqual(report["obligations_created"], 1)
        self.assertEqual(report["outbox_created"], 1)
        self.assertEqual(report["delivered"], 1)
        self.assertEqual(report["effects_total"], 1)
        self.assertEqual(report["pending"], 0)
        self.assertTrue(report["answers_unchanged"])
        self.assertEqual(
            report["answer_file_hashes"]["answers-2026-12-27.md"],
            before_hash,
        )
        self.assertEqual(self.answers_path().read_bytes(), before_bytes)

        snapshot = json.loads(
            run_obligations_cli(self.env, "outbox").stdout
        )
        self.assertEqual(len(snapshot["obligations"]), 1)
        self.assertEqual(len(snapshot["outbox"]), 1)
        self.assertEqual(len(snapshot["effects"]), 1)
        obligation = snapshot["obligations"][0]
        reply = obligation["reply"]
        self.assertTrue(ro.validate_reply(reply, registry=self.registry))
        self.assertTrue(obligation["recovered"])
        self.assertEqual(reply["reply_kind"], "confirmation")
        envelope = reply["turn_envelope"]
        self.assertEqual(envelope["turn"], "log")
        self.assertEqual(envelope["outcome"], "answer_logged")
        self.assertEqual(envelope["acknowledgement"]["code"], "answer_logged")
        self.assertEqual(envelope["next_action"]["type"], "ask")
        self.assertEqual(envelope["next_action"]["key"], "pain_complaints")
        self.assertEqual(
            envelope["next_action"]["question"],
            self.canonical["pain_complaints"]["question"],
        )
        self.assertEqual(snapshot["outbox"][0]["status"], "delivered")
        self.assertEqual(snapshot["outbox"][0]["delivery_attempts"], 1)
        self.assertEqual(
            snapshot["effects"][0]["obligation_id"],
            obligation["obligation_id"],
        )

        # Fallback reconciliation, duplicate hook, and deliver must not re-fire.
        for command in ("reconcile", "hook", "deliver"):
            again = json.loads(
                run_obligations_cli(self.env, command).stdout
            )
            self.assertTrue(again["ok"])
            self.assertEqual(again["effects_total"], 1)
            self.assertEqual(again["pending"], 0)
        self.assertEqual(
            len(list((self.state_dir() / "effects").glob("*.json"))), 1
        )
        self.assertEqual(self.answers_path().read_bytes(), before_bytes)
        self.assertEqual(
            self.answers_path().read_text(encoding="utf-8").count(
                "### M01 pain_tolerate"
            ),
            1,
        )
        status = json.loads(
            run_runner(self.env, "--date", "2026-12-27", "--status").stdout
        )
        self.assertEqual(status["next"]["next_key"], "pain_complaints")
        self.assertEqual(status["phases"][0]["done"], ["pain_tolerate"])

    def test_kill_after_partial_skip_and_nudge_commits_recover_owed_turns(self):
        cases = [
            ("partial", "confirmation", "partial_logged", "partial", "pain_tolerate"),
            ("skip", "confirmation", "question_skipped", "skip", None),
            ("nudge", "prompt", "nudge_sent", "nudge", None),
        ]
        for mode, expected_kind, expected_outcome, expected_turn, seed in cases:
            with self.subTest(mode=mode):
                self.tearDown()
                self.setUp()
                self.kill_after_commit(mode, seed=seed)
                before = self.answers_path().read_bytes()
                report = json.loads(
                    run_obligations_cli(self.env, "reconcile").stdout
                )
                self.assertTrue(report["ok"])
                self.assertEqual(report["receipts_recovered"], 1)
                self.assertEqual(report["delivered"], 1)
                expected_total = 2 if seed else 1
                self.assertEqual(report["effects_total"], expected_total)
                self.assertTrue(report["answers_unchanged"])
                self.assertEqual(self.answers_path().read_bytes(), before)
                snapshot = json.loads(
                    run_obligations_cli(self.env, "outbox").stdout
                )
                matching = [
                    o for o in snapshot["obligations"]
                    if o["recovered"]
                ]
                self.assertEqual(len(matching), 1)
                reply = matching[0]["reply"]
                self.assertEqual(reply["reply_kind"], expected_kind)
                envelope = reply["turn_envelope"]
                self.assertEqual(envelope["outcome"], expected_outcome)
                self.assertEqual(envelope["turn"], expected_turn)
                self.assertTrue(
                    ro.validate_reply(reply, registry=self.registry)
                )
                if expected_turn == "partial":
                    self.assertEqual(
                        envelope["next_action"]["key"], "pain_complaints"
                    )
                    self.assertEqual(envelope["next_action"]["type"], "ask")
                if expected_turn == "skip":
                    self.assertEqual(
                        envelope["next_action"]["key"], "pain_complaints"
                    )
                if expected_turn == "nudge":
                    self.assertEqual(
                        envelope["next_action"]["key"], "pain_tolerate"
                    )
                # Re-running the duplicate hook changes nothing.
                again = json.loads(
                    run_obligations_cli(self.env, "hook").stdout
                )
                self.assertEqual(again["effects_total"], expected_total)
                self.assertEqual(self.answers_path().read_bytes(), before)

    def test_recovery_does_not_duplicate_earlier_live_commits_or_rollback(self):
        answer = self.tmp / "answer.txt"
        answer.write_text("synthetic first live answer", encoding="utf-8")
        first = run_runner(
            self.env, "--date", "2026-12-27", "--log", "pain_tolerate",
            "--actual-at", "07:40", "--answer-file", str(answer),
        )
        self.assertEqual(first.returncode, 0, first.stderr)
        store = ro.ObligationStore(self.answers_dir)
        self.assertEqual(
            store.snapshot()["obligations"][0]["reply_kind"], "confirmation"
        )
        # Simulate a second commit killed immediately after append, leaving
        # the first live commit's deterministic identity in the same file.
        proc = subprocess.run(
            [
                sys.executable, "-c",
                r"""
import os, sys, json
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/flow"]
import flow_runner
orig = flow_runner.append_block
def append_then_die(date, block):
    orig(date, block)
    os._exit(137)
flow_runner.append_block = append_then_die
flow_runner.skip_answer("2026-12-27", "pain_complaints")
""",
                str(ROOT),
            ],
            env=self.env,
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 137, proc.stderr)
        before = self.answers_path().read_bytes()
        report = json.loads(
            run_obligations_cli(self.env, "reconcile").stdout
        )
        self.assertTrue(report["ok"])
        self.assertEqual(report["answer_commits_seen"], 2)
        self.assertEqual(report["receipts_total"], 2)
        self.assertEqual(report["receipts_recovered"], 1)
        self.assertEqual(report["obligations_total"], 2)
        self.assertEqual(report["effects_total"], 2)
        self.assertEqual(report["pending"], 0)
        self.assertTrue(report["answers_unchanged"])
        self.assertEqual(self.answers_path().read_bytes(), before)
        snapshot = json.loads(
            run_obligations_cli(self.env, "outbox").stdout
        )
        self.assertEqual(
            [o["reply_kind"] for o in snapshot["obligations"]].count(
                "confirmation"
            ),
            2,
        )
        self.assertEqual(
            {e["obligation_id"] for e in snapshot["effects"]},
            {o["obligation_id"] for o in snapshot["obligations"]},
        )
        status = json.loads(
            run_runner(self.env, "--date", "2026-12-27", "--status").stdout
        )
        self.assertEqual(status["next"]["next_key"], "pain_behavior")
        self.assertEqual(
            status["phases"][0]["done"], ["pain_tolerate", "pain_complaints"]
        )


class DuplicateHookAndReceiptRebuildTests(ObligationTestBase):
    def test_duplicate_hook_records_same_receipt_once_in_effect(self):
        answer = self.tmp / "answer.txt"
        answer.write_text("synthetic duplicate hook answer", encoding="utf-8")
        proc = run_runner(
            self.env, "--date", "2026-12-27", "--log", "pain_tolerate",
            "--actual-at", "07:40", "--answer-file", str(answer),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        before = self.answers_path().read_bytes()
        store = ro.ObligationStore(self.answers_dir)
        snapshot_before = store.snapshot()
        self.assertEqual(len(snapshot_before["obligations"]), 1)
        receipt_id = snapshot_before["obligations"][0]["receipt_id"]
        duplicate = ro.record_turn(
            store,
            date="2026-12-27",
            mode="log",
            payload=payload,
            receipt_id=receipt_id,
            commit=None,
            request={"mode": "log", "date": "2026-12-27", "key": "pain_tolerate"},
        )
        self.assertFalse(duplicate["delivery"]["delivered"])
        self.assertTrue(duplicate["delivery"]["duplicate_suppressed"])
        self.assertEqual(duplicate["delivery"]["effect_count"], 1)
        self.assertEqual(duplicate["summary"]["effect_count"], 1)
        self.assertEqual(
            len(list((self.state_dir() / "effects").glob("*.json"))), 1
        )
        snapshot = json.loads(
            run_obligations_cli(self.env, "outbox").stdout
        )
        self.assertEqual(len(snapshot["obligations"]), 1)
        self.assertEqual(len(snapshot["outbox"]), 1)
        self.assertEqual(len(snapshot["effects"]), 1)
        self.assertEqual(snapshot["outbox"][0]["delivery_attempts"], 2)
        self.assertEqual(self.answers_path().read_bytes(), before)

    def test_concurrent_duplicate_hooks_after_kill_recover_once(self):
        self.kill_after_commit("log")
        before = self.answers_path().read_bytes()
        procs = [
            subprocess.Popen(
                [sys.executable, str(ROOT / "flow/reply_obligations.py"), "hook"],
                env=self.env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for _ in range(2)
        ]
        results = []
        for proc in procs:
            out, err = proc.communicate()
            self.assertEqual(proc.returncode, 0, err)
            results.append(json.loads(out))
        self.assertEqual(
            len(list((self.state_dir() / "effects").glob("*.json"))), 1
        )
        self.assertEqual(sum(r["delivered"] for r in results), 1)
        self.assertEqual(max(r["effects_total"] for r in results), 1)
        self.assertTrue(all(r["pending"] == 0 for r in results))
        self.assertEqual(self.answers_path().read_bytes(), before)
        snapshot = json.loads(
            run_obligations_cli(self.env, "outbox").stdout
        )
        self.assertEqual(len(snapshot["outbox"]), 1)
        self.assertEqual(snapshot["outbox"][0]["status"], "delivered")
        self.assertEqual(len(snapshot["effects"]), 1)

    def test_obligations_rebuild_from_receipts_and_answers_without_rollback(self):
        answer = self.tmp / "answer.txt"
        answer.write_text("synthetic rebuild answer", encoding="utf-8")
        run_runner(
            self.env, "--date", "2026-12-27", "--log", "pain_tolerate",
            "--actual-at", "07:40", "--answer-file", str(answer),
        )
        before = self.answers_path().read_bytes()
        effects_dir = self.state_dir() / "effects"
        effect_before = sorted(p.name for p in effects_dir.glob("*.json"))

        # Drop obligations and outbox but keep receipts + delivery effects:
        # they rebuild as already delivered with no second effect.
        (self.state_dir() / "obligations.json").unlink()
        (self.state_dir() / "outbox.json").unlink()
        report = json.loads(
            run_obligations_cli(self.env, "reconcile").stdout
        )
        self.assertTrue(report["ok"])
        self.assertEqual(report["obligations_created"], 1)
        self.assertEqual(report["outbox_created"], 1)
        self.assertEqual(report["effects_total"], 1)
        self.assertEqual(report["delivered"], 0)
        self.assertEqual(report["duplicate_suppressed"], 0)
        self.assertEqual(
            sorted(p.name for p in effects_dir.glob("*.json")),
            effect_before,
        )
        self.assertEqual(self.answers_path().read_bytes(), before)
        snapshot = json.loads(
            run_obligations_cli(self.env, "outbox").stdout
        )
        self.assertEqual(snapshot["obligations"][0]["status"], "delivered")
        self.assertEqual(snapshot["outbox"][0]["status"], "delivered")

        # Wipe all state: obligations rebuild from the answers-file commit
        # receipt, answer bytes stay identical, and the turn delivers once.
        import shutil

        shutil.rmtree(self.state_dir())
        report = json.loads(
            run_obligations_cli(self.env, "reconcile").stdout
        )
        self.assertTrue(report["ok"])
        self.assertEqual(report["receipts_recovered"], 1)
        self.assertEqual(report["obligations_created"], 1)
        self.assertEqual(report["delivered"], 1)
        self.assertEqual(report["effects_total"], 1)
        self.assertTrue(report["answers_unchanged"])
        self.assertEqual(self.answers_path().read_bytes(), before)
        self.assertEqual(
            len(list((self.state_dir() / "effects").glob("*.json"))), 1
        )


class DeliveryGateAndFallbackTests(ObligationTestBase):
    def _payload(self, key="pain_tolerate"):
        import shutil

        proc = run_runner(self.env, "--date", "2026-12-27", "--next")
        payload = json.loads(proc.stdout)
        self.assertEqual(
            payload["turn_envelope"]["next_action"]["key"], key
        )
        if self.state_dir().exists():
            shutil.rmtree(self.state_dir())
        return payload

    def test_delivery_gate_rejects_malformed_replies_and_keeps_pending(self):
        self.assertTrue(
            ro.validate_reply(
                {
                    "reply_version": ro.REPLY_OBLIGATION_VERSION,
                    "obligation_id": "obl_x",
                    "receipt_id": "input:x",
                    "reply_kind": "refusal",
                    "turn_envelope": None,
                    "refusal": {
                        "code": "refused",
                        "message": "bad input",
                        "why": "input failed validation",
                        "fix": "correct the input",
                        "one_line": "REFUSED: bad input Why: input failed validation Fix: correct the input",
                    },
                },
                registry=self.registry,
            )
        )
        bad_cases = [
            {
                "reply_version": ro.REPLY_OBLIGATION_VERSION,
                "obligation_id": "obl_x",
                "receipt_id": "input:x",
                "reply_kind": "mystery",
            },
            {
                "reply_version": ro.REPLY_OBLIGATION_VERSION,
                "obligation_id": "obl_x",
                "receipt_id": "input:x",
                "reply_kind": "refusal",
                "turn_envelope": None,
                "refusal": {
                    "code": "refused",
                    "message": "bad",
                    "why": "why",
                    "fix": "",
                    "one_line": "REFUSED: bad Why: why Fix: ",
                },
            },
            {
                "reply_version": ro.REPLY_OBLIGATION_VERSION,
                "obligation_id": "obl_x",
                "receipt_id": "input:x",
                "reply_kind": "refusal",
                "turn_envelope": None,
                "refusal": {
                    "code": "refused",
                    "message": "bad",
                    "why": "why",
                    "fix": "first Fix: second",
                    "one_line": "REFUSED: bad Why: why Fix: first Fix: second",
                },
            },
            {
                "reply_version": ro.REPLY_OBLIGATION_VERSION,
                "obligation_id": "obl_x",
                "receipt_id": "input:x",
                "reply_kind": "confirmation",
                "turn_envelope": None,
            },
        ]
        for bad in bad_cases:
            with self.assertRaises(ro.ObligationError):
                ro.validate_reply(bad, registry=self.registry)

        # The store fails closed before creating any effect when an obligation
        # carries an invalid reply.
        store = ro.ObligationStore(self.answers_dir)
        payload = self._payload()
        result = store.record_turn(
            date="2026-12-27",
            mode="next",
            payload=payload,
            sink=None,
        )
        oid = result["summary"]["obligation_id"]
        effects_dir = self.state_dir() / "effects"
        (effects_dir / f"{oid}.json").unlink()
        obligations_path = self.state_dir() / "obligations.json"
        obligations = json.loads(obligations_path.read_text(encoding="utf-8"))
        obligations[oid]["reply"]["reply_kind"] = "mystery"
        obligations_path.write_text(
            json.dumps(obligations, indent=2, sort_keys=True), encoding="utf-8"
        )
        outbox_path = self.state_dir() / "outbox.json"
        outbox = json.loads(outbox_path.read_text(encoding="utf-8"))
        outbox[oid]["status"] = "pending"
        outbox_path.write_text(
            json.dumps(outbox, indent=2, sort_keys=True), encoding="utf-8"
        )
        with self.assertRaises(ro.ObligationError):
            store.deliver_pending()
        self.assertEqual(len(list(effects_dir.glob("*.json"))), 0)
        after = json.loads(
            run_obligations_cli(self.env, "outbox").stdout
        )
        target = [entry for entry in after["outbox"] if entry["obligation_id"] == oid]
        self.assertEqual(len(target), 1)
        self.assertEqual(target[0]["status"], "pending")
        self.assertEqual(target[0]["delivery_attempts"], 1)

    def test_fallback_delivery_lands_once_when_primary_sink_fails(self):
        store = ro.ObligationStore(self.answers_dir)
        payload = self._payload()
        calls = []

        def failing_sink(reply):
            calls.append(reply["obligation_id"])
            raise RuntimeError("synthetic primary channel down")

        result = store.record_turn(
            date="2026-12-27",
            mode="next",
            payload=payload,
            sink=failing_sink,
        )
        self.assertTrue(result["delivery"]["delivered"])
        self.assertEqual(result["delivery"]["delivery_channel"], "fallback")
        self.assertEqual(result["summary"]["effect_count"], 1)
        self.assertEqual(len(calls), 1)
        oid = result["summary"]["obligation_id"]
        fallback_file = self.state_dir() / "fallback" / f"{oid}.json"
        self.assertTrue(fallback_file.exists())
        fallback = json.loads(fallback_file.read_text(encoding="utf-8"))
        self.assertIn("synthetic primary channel down", fallback["primary_error"])
        self.assertEqual(fallback["reply"]["reply_kind"], "prompt")
        self.assertEqual(
            len(list((self.state_dir() / "effects").glob("*.json"))), 1
        )
        # A duplicate hook does not call the sink again or create another effect.
        duplicate = ro.record_turn(
            store,
            date="2026-12-27",
            mode="next",
            payload=payload,
            receipt_id=result["summary"]["receipt_id"],
            sink=failing_sink,
        )
        self.assertTrue(duplicate["delivery"]["duplicate_suppressed"])
        self.assertEqual(duplicate["delivery"]["effect_count"], 1)
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            len(list((self.state_dir() / "effects").glob("*.json"))), 1
        )
        pending = store.deliver_pending(sink=failing_sink)
        self.assertTrue(pending["ok"])
        self.assertEqual(pending["delivered"], 0)
        self.assertEqual(pending["effects_total"], 1)

    def test_successful_primary_sink_delivers_once(self):
        store = ro.ObligationStore(self.answers_dir)
        payload = self._payload()
        delivered = []
        store.record_turn(
            date="2026-12-27",
            mode="next",
            payload=payload,
            sink=lambda reply: delivered.append(reply["obligation_id"]),
        )
        self.assertEqual(len(delivered), 1)
        snapshot = store.snapshot()
        self.assertEqual(
            snapshot["outbox"][0]["delivery_channel"], "primary_sink"
        )
        self.assertEqual(len(snapshot["effects"]), 1)


class EveryAcceptedInputOrCommitTests(ObligationTestBase):
    def _validate_obligations(self):
        snapshot = json.loads(
            run_obligations_cli(self.env, "outbox").stdout
        )
        self.assertGreater(len(snapshot["obligations"]), 0)
        self.assertEqual(len(snapshot["obligations"]), len(snapshot["outbox"]))
        self.assertEqual(len(snapshot["obligations"]), len(snapshot["effects"]))
        kinds = set()
        for obligation in snapshot["obligations"]:
            self.assertTrue(
                ro.validate_reply(obligation["reply"], registry=self.registry)
            )
            kinds.add(obligation["reply_kind"])
            self.assertIn(obligation["reply_kind"], ro.REPLY_KINDS)
            self.assertEqual(obligation["status"], "delivered")
        for entry in snapshot["outbox"]:
            self.assertEqual(entry["status"], "delivered")
        return kinds, snapshot

    def test_all_runner_modes_end_in_one_of_four_reply_kinds(self):
        seen = set()

        def new_obligation():
            snapshot = json.loads(
                run_obligations_cli(self.env, "outbox").stdout
            )
            fresh = [
                o for o in snapshot["obligations"]
                if o["obligation_id"] not in seen
            ]
            self.assertEqual(
                len(fresh), 1,
                f"expected exactly one new obligation, got {len(fresh)}",
            )
            seen.add(fresh[0]["obligation_id"])
            return fresh[0]

        kinds = set()
        next_payload = json.loads(
            run_runner(self.env, "--date", "2026-12-27", "--next").stdout
        )
        self.assertNotIn("reply_obligation", next_payload)
        next_obligation = new_obligation()
        self.assertEqual(next_obligation["reply_kind"], "prompt")
        kinds.add(next_obligation["reply_kind"])

        run_runner(self.env, "--date", "2026-12-27", "--status")
        status_obligation = new_obligation()
        kinds.add(status_obligation["reply_kind"])

        answer = self.tmp / "answer.txt"
        answer.write_text("synthetic reply obligation answer", encoding="utf-8")
        run_runner(
            self.env, "--date", "2026-12-27", "--log", "pain_tolerate",
            "--actual-at", "07:40", "--answer-file", str(answer),
        )
        log_obligation = new_obligation()
        self.assertEqual(log_obligation["reply_kind"], "confirmation")
        kinds.add(log_obligation["reply_kind"])

        fragment = self.tmp / "fragment.txt"
        fragment.write_text("synthetic reply obligation fragment", encoding="utf-8")
        run_runner(
            self.env, "--date", "2026-12-27", "--partial",
            "pain_complaints", "--slot", "complaints",
            "--actual-at", "08:00", "--answer-file", str(fragment),
        )
        partial_obligation = new_obligation()
        self.assertEqual(partial_obligation["reply_kind"], "confirmation")

        run_runner(self.env, "--date", "2026-12-27", "--nudge")
        self.assertEqual(new_obligation()["reply_kind"], "prompt")
        run_runner(self.env, "--date", "2026-12-27", "--nudge")
        self.assertEqual(new_obligation()["reply_kind"], "confirmation")
        run_runner(
            self.env, "--date", "2026-12-27", "--skip", "pain_complaints"
        )
        self.assertEqual(new_obligation()["reply_kind"], "confirmation")

        refusal = run_runner(
            self.env, "--date", "2026-12-27", "--log", "pain_behavior",
            check=False,
        )
        self.assertEqual(refusal.returncode, 1)
        self.assertIn("REFUSED:", refusal.stderr)
        self.assertIn("Fix:", refusal.stderr)
        refusal_obligation = new_obligation()
        self.assertEqual(refusal_obligation["reply_kind"], "refusal")
        refusal_reply = refusal_obligation["reply"]
        self.assertTrue(
            ro.validate_reply(refusal_reply, registry=self.registry)
        )
        self.assertEqual(refusal_reply["refusal"]["one_line"].count("Fix:"), 1)
        self.assertTrue(refusal_reply["refusal"]["fix"])
        kinds.add("refusal")

        # Finish the day with the remaining questions so the final skip is an
        # explicit close.
        ordered = [
            q["key"] for phase in self.registry["phases"]
            for q in phase["questions"]
        ]
        done = {"pain_tolerate", "pain_complaints"}
        for key in ordered:
            if key in done:
                continue
            run_runner(
                self.env, "--date", "2026-12-27", "--skip", key
            )
            kinds.add(new_obligation()["reply_kind"])
        self.assertIn("explicit_close", kinds)

        final_kinds, snapshot = self._validate_obligations()
        self.assertEqual(kinds, set(ro.REPLY_KINDS))
        self.assertEqual(final_kinds, set(ro.REPLY_KINDS))
        reconcile = json.loads(
            run_obligations_cli(self.env, "reconcile").stdout
        )
        self.assertTrue(reconcile["ok"])
        self.assertEqual(reconcile["pending"], 0)
        self.assertEqual(reconcile["receipts_recovered"], 0)
        self.assertTrue(reconcile["answers_unchanged"])


if __name__ == "__main__":
    unittest.main()
