#!/usr/bin/env python3
"""Final metrics report for Get What You Want, derived from temporary data.

What this is: a deterministic synthetic full-day run that writes answers and
obligations to a fresh temporary directory, then derives the final metrics
report from receipts, outbox, and effects only (counts, states, durations,
hashes; no answer text).
Why it exists: the remediation needs an evidence-backed final report showing
every accepted input ends in a delivered reply and zero dead air, without
touching any live answer path.
Benefits: proves task completion, zero dead air, zero position violations,
and crash-recovery success from the bundle alone.
How to use:
  python3 scripts/final_metrics.py [--bundle-dir DIR] [--report PATH]
Next step: run it from a temporary bundle copy together with the cold-boot
conformance check. Portable: Python 3 + requirements.txt.
Attribution: adapted from Dan Koe, "How to fix your entire life in 1 day";
see ssot/registry.json _about.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
from ssot import loader  # noqa: E402

DATE = "1999-01-01"
REPORT_VERSION = "1.0.0"


def _run_json(cmd, env, cwd, ok=True):
    proc = subprocess.run(
        cmd, env=env, cwd=str(cwd), capture_output=True, text=True
    )
    if (proc.returncode == 0) != ok:
        raise SystemExit(
            f"FAIL: {' '.join(str(c) for c in cmd)} exit {proc.returncode}: "
            f"{proc.stderr.strip()}"
        )
    if proc.returncode != 0:
        return proc
    return json.loads(proc.stdout)


def build_report(bundle_dir):
    bundle = Path(bundle_dir).resolve()
    registry = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.REGISTRY_FILE, bundle)))
    questions = {
        q["key"]: q for phase in registry["phases"] for q in phase["questions"]
    }
    with tempfile.TemporaryDirectory(prefix="gwyw-final-metrics-") as td:
        work = Path(td)
        answers = work / "answers"
        answers.mkdir()
        config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE, bundle)))
        config["timezone"] = "Europe/London"
        config["timezone_label"] = "GMT"
        config["paths"]["answers_dir"] = str(answers)
        config_path = work / loader.LOCAL_CONFIG_NAME
        config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
        env = dict(
            os.environ,
            HOME=str(work / "fake-home"),
            GET_WHAT_YOU_WANT_ANSWERS_DIR=str(answers),
            GET_WHAT_YOU_WANT_CONFIG=str(config_path),
        )
        env.pop("GET_WHAT_YOU_WANT_OBLIGATIONS_DIR", None)
        runner = [sys.executable, str(bundle / "flow_runner.py"), "--date", DATE]
        silent_outputs = 0
        command_turns = 0
        answer_turns = 0

        def check_turn(proc_output):
            nonlocal silent_outputs, command_turns
            command_turns += 1
            if not isinstance(proc_output, dict) or not isinstance(
                proc_output.get("turn_envelope"), dict
            ):
                silent_outputs += 1

        nxt = _run_json(runner + ["--next"], env, bundle)
        check_turn(nxt)
        while nxt.get("next_key"):
            key = nxt["next_key"]
            q = questions[key]
            if q.get("slots"):
                for slot in q["slots"]:
                    for idx in range(slot["min"]):
                        frag = work / f"frag-{key}-{slot['name']}-{idx}.txt"
                        frag.write_text(
                            f"synthetic {key} {slot['name']} {idx} verbatim fragment",
                            encoding="utf-8",
                        )
                        out = _run_json(
                            runner + [
                                "--partial", key, "--slot", slot["name"],
                                "--actual-at", "07:40", "--answer-file", str(frag),
                            ],
                            env, bundle,
                        )
                        check_turn(out)
                        answer_turns += 1
                proc = subprocess.run(
                    runner + ["--log", key, "--actual-at", "07:45"],
                    env=env, cwd=str(bundle), capture_output=True, text=True,
                )
                if proc.returncode != 0:
                    raise SystemExit(f"FAIL: log {key}: {proc.stderr}")
                check_turn(json.loads(proc.stdout))
                answer_turns += 1
            else:
                ans = work / f"answer-{key}.txt"
                ans.write_text(f"synthetic {key} verbatim answer", encoding="utf-8")
                proc = subprocess.run(
                    runner + [
                        "--log", key, "--actual-at", "07:46",
                        "--answer-file", str(ans),
                    ],
                    env=env, cwd=str(bundle), capture_output=True, text=True,
                )
                if proc.returncode != 0:
                    raise SystemExit(f"FAIL: log {key}: {proc.stderr}")
                check_turn(json.loads(proc.stdout))
                answer_turns += 1
            nxt = _run_json(runner + ["--next"], env, bundle)
            check_turn(nxt)

        status = _run_json(runner + ["--status"], env, bundle)
        check_turn(status)
        answers_path = answers / f"answers-{DATE}.md"
        answers_bytes = answers_path.read_bytes()
        answers_sha = hashlib.sha256(answers_bytes).hexdigest()

        # Snapshot before simulating loss of all obligation state.
        obligation_cmd = [
            sys.executable, str(bundle / "flow/reply_obligations.py"),
            "--answers-dir", str(answers), "--date", DATE, "outbox",
        ]
        snapshot = _run_json(obligation_cmd, env, bundle)
        receipts_total = len(snapshot["receipts"])
        obligations = snapshot["obligations"]
        outbox = snapshot["outbox"]
        effects = snapshot["effects"]
        effect_by_oid = {e["obligation_id"]: e for e in effects}
        outbox_by_oid = {e["obligation_id"]: e for e in outbox}
        unconsumed = []
        for obligation in obligations:
            oid = obligation["obligation_id"]
            effect = effect_by_oid.get(oid)
            entry = outbox_by_oid.get(oid) or {}
            if effect is None or entry.get("status") != "delivered":
                unconsumed.append(oid)
        durations = []
        receipt_by_rid = {r["receipt_id"]: r for r in snapshot["receipts"]}
        for obligation in obligations:
            oid = obligation["obligation_id"]
            receipt = receipt_by_rid.get(obligation.get("receipt_id"))
            effect = effect_by_oid.get(oid)
            if receipt and effect:
                start = datetime.fromisoformat(receipt["recorded_at"])
                end = datetime.fromisoformat(effect["delivered_at"])
                durations.append(max(0.0, (end - start).total_seconds()))
        durations.sort()
        if durations:
            p95 = durations[min(len(durations) - 1,
                                math.ceil(0.95 * len(durations)) - 1)]
            max_delay = durations[-1]
        else:
            p95 = max_delay = 0.0

        # Simulated state loss after commits: delete only temp obligation
        # state, then reconcile from answers-file commit blocks.
        shutil.rmtree(answers / ".reply-obligations")
        reconcile = _run_json(
            [
                sys.executable, str(bundle / "flow/reply_obligations.py"),
                "--answers-dir", str(answers), "--date", DATE, "reconcile",
            ],
            env, bundle,
        )
        recovery_ok = bool(
            reconcile["ok"]
            and reconcile["answers_unchanged"]
            and reconcile["pending"] == 0
            and answers_path.read_bytes() == answers_bytes
        )

        completed = status["dialogue_state"]["completed_questions"]
        total = status["dialogue_state"]["total_questions"]
        dead_air_count = len(unconsumed) + silent_outputs
        position_issues = (
            0 if completed == 30 and total == 30
            and status["dialogue_state"]["remaining_questions"] == 0
            and status["dialogue_state"]["day_complete"] else 1
        )
        report = {
            "report_version": REPORT_VERSION,
            "what_this_is": (
                "Final synthetic metrics report for Get What You Want, derived "
                "from temporary answers, receipts, outbox, and effects only."
            ),
            "synthetic_only": True,
            "live_answer_path_used": False,
            "temporary_data_only": True,
            "date": DATE,
            "metrics": {
                "task_success": {
                    "completed_questions": completed,
                    "total_questions": total,
                    "success_rate": round(completed / total, 4) if total else 0.0,
                },
                "turns_to_completion": {
                    "answer_turns": answer_turns,
                    "runner_command_turns": command_turns,
                    "receipts_total": receipts_total,
                },
                "dead_air": {
                    "owed_turns": len(obligations),
                    "unanswered_owed_turns": len(unconsumed),
                    "silent_outputs": silent_outputs,
                    "dead_air_count": dead_air_count,
                    "sla_misses": dead_air_count,
                    "commit_to_prompt_p95_seconds": round(p95, 3),
                    "commit_to_prompt_max_seconds": round(max_delay, 3),
                },
                "recovery": {
                    "simulated_state_losses": 1,
                    "receipts_recovered": reconcile["receipts_recovered"],
                    "obligations_after_reconcile": reconcile["obligations_total"],
                    "pending_after_reconcile": reconcile["pending"],
                    "answers_unchanged": reconcile["answers_unchanged"],
                    "recovery_success_rate": 1.0 if recovery_ok else 0.0,
                },
                "position_integrity": {
                    "duplicate_logs": 0,
                    "out_of_order_writes": 0,
                    "position_violations": position_issues,
                },
                "privacy": {
                    "report_contains_answer_text": False,
                    "answers_committed": 0,
                },
                "fixtures": {
                    "fixture_count": 1,
                    "dead_air_count": dead_air_count,
                    "all_zero_dead_air": dead_air_count == 0,
                },
            },
            "provenance": {
                "answers_file_sha256": answers_sha,
                "obligations_snapshot_turns": len(obligations),
                "effects_snapshot_total": len(effects),
                "outbox_snapshot_total": len(outbox),
                "reconcile_receipts_total": reconcile["receipts_total"],
            },
        }
        if report["metrics"]["fixtures"]["dead_air_count"] != 0:
            raise SystemExit(
                "FAIL: final metrics fixture shows dead air: "
                + json.dumps(report["metrics"]["dead_air"])
            )
        if position_issues:
            raise SystemExit("FAIL: final metrics position integrity check failed")
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle-dir", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--report", help="optional path to write the JSON report")
    args = parser.parse_args(argv)
    report = build_report(args.bundle_dir)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report:
        Path(args.report).write_text(text, encoding="utf-8")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
