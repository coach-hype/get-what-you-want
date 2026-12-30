#!/usr/bin/env python3
"""Fresh-agent cold-boot conformance proof for Get What You Want.

What this is: a self-contained conformance run from an empty bundle copy and
temporary answers only. It behaves like a fresh agent: reads the bundle docs
and CLI outputs, asks only exact registry wording, logs verbatim answers,
handles partials, refuses early completion, recovers a swallowed prompt,
handles meta talk and design pause, amends without rewriting, completes the
day, checks the Space drift gate, regenerates setup byte-exact, and produces
the final zero-dead-air metrics report.
Why it exists: portability is asserted unless a cold bundle with no prior
chat, no repository history, and no live answer path actually passes.
Benefits: one command proves the bundle alone runs the full dialogue flow and
keeps every non-negotiable (exact wording, verbatim append-only answers,
synthetic-only temp data, attribution up front).
How to use:
  python3 scripts/cold_boot_conformance.py --bundle-only
  python3 scripts/cold_boot_conformance.py [--bundle-dir DIR]
Next step: run `bash scripts/check-cold-boot.sh` from the repo root.
Needs: Python 3 and requirements.txt.
Attribution: adapted from Dan Koe, "How to fix your entire life in 1 day";
see ssot/registry.json _about.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
from ssot import loader  # noqa: E402

DATE = "2026-12-27"
CONFORMANCE_VERSION = "1.0.0"
_LAUNCH = loader.load_config(loader.ssot_paths()[loader.CONFIG_FILE]).launch
ATTRIBUTION_LINKS = (_LAUNCH.letter_url, _LAUNCH.x_post_url, _LAUNCH.breakdown_url)


def _sha_bytes(data):
    return hashlib.sha256(data).hexdigest()


def _read_json(proc):
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(
            f"FAIL: expected JSON output, got {proc.stdout[:200]!r}: {exc}"
        ) from exc


def _check(checks, name, condition, detail=None):
    if not condition:
        raise SystemExit(f"FAIL: {name}" + (f": {detail}" if detail else ""))
    checks.append({"check": name, "pass": True})


def _bundle_clean(bundle):
    forbidden_names = {".git", ".worktrees", ".reply-obligations", ".env",
                       loader.LOCAL_CONFIG_NAME}
    for path in bundle.rglob("*"):
        rel_parts = path.relative_to(bundle).parts
        if any(part in forbidden_names for part in rel_parts):
            raise SystemExit(f"FAIL: cold bundle is not clean: {path}")
        if path.name.startswith("answers-") or path.name.endswith(".local.json"):
            raise SystemExit(f"FAIL: cold bundle contains answer/state file: {path}")
        if any(part in ("__pycache__",) for part in rel_parts):
            continue


def _write_answer(work, name, text):
    path = work / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def build_report(bundle_dir, bundle_only=False):
    bundle = Path(bundle_dir).resolve()
    checks = []
    if bundle_only:
        _bundle_clean(bundle)
    required = [
        "README.md", "INSTALL.md", "SKILL.md", "requirements.txt",
        *loader.SSOT_FILES, "ssot/loader.py", "ssot/models.py", "flow_runner.py", "flow/dialogue_state.py",
        "flow/reply_obligations.py", "flow/voice_adapter.py", "flow/playback_confirmation.py",
        "flow/watchdog.py", "flow/repair_amend.py", "flow/meta_router.py", "flow/pause.py", "flow/space_mirror.py",
        "setup.html", "scripts/mirror_setup.py", "scripts/final_metrics.py",
    ]
    for name in required:
        if not (bundle / name).exists():
            raise SystemExit(f"FAIL: bundle missing required file {name}")
    _check(checks, "bundle_files_present", True)

    readme_front = "\n".join(
        (bundle / "README.md").read_text(encoding="utf-8").splitlines()[:45]
    )
    for label, text in (("README.md", readme_front),
                        ("SKILL.md", (bundle / "SKILL.md").read_text(encoding="utf-8")[:4000]),
                        ("INSTALL.md", (bundle / "INSTALL.md").read_text(encoding="utf-8")[:4000])):
        _check(checks, f"attribution_up_front_{label}",
               all(link in text for link in ATTRIBUTION_LINKS)
               and "inspired" in text.lower()
               and "adaptation" in text.lower())

    registry = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.REGISTRY_FILE, bundle)))
    questions = {}
    order = []
    for phase in registry["phases"]:
        for question in phase["questions"]:
            questions[question["key"]] = question
            order.append(question["key"])
    _check(checks, "registry_30_questions",
           len(order) == 30 and sum(len(q.get("slots") or []) for q in questions.values()) == 27)

    with tempfile.TemporaryDirectory(prefix="gwyw-cold-boot-") as td:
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

        def call(args, ok=True, module=None):
            if module:
                cmd = [sys.executable, str(bundle / module), *args]
            else:
                cmd = args
            proc = subprocess.run(
                cmd, env=env, cwd=str(bundle), capture_output=True, text=True
            )
            if (proc.returncode == 0) != ok:
                raise SystemExit(
                    f"FAIL: {' '.join(str(c) for c in cmd)} exit {proc.returncode}: "
                    f"{proc.stderr.strip()}"
                )
            return proc

        def rjson(*args, ok=True):
            return _read_json(call([*runner, *args], ok=ok))

        def route(utterance, *extra):
            path = work / f"utterance-{len(checks)}.txt"
            path.write_text(utterance, encoding="utf-8")
            return _read_json(call(
                ["--answers-dir", str(answers), "--date", DATE, "route",
                 "--utterance-file", str(path), *extra],
                module="flow/meta_router.py",
            ))

        def answers_path():
            return answers / f"answers-{DATE}.md"

        def answers_bytes():
            return answers_path().read_bytes() if answers_path().exists() else b""

        responses = []

        # 1. Exact next question from canonical registry.
        nxt = rjson("--next")
        responses.append(nxt)
        _check(checks, "first_question_exact",
               nxt["next_key"] == "pain_tolerate"
               and nxt["next_question"] == questions["pain_tolerate"]["question"]
               and nxt["turn_envelope"]["next_action"]["key"] == "pain_tolerate")

        # 2. Verbatim M01 answer, next exact question M02.
        m01_text = "Synthetic M01 answer, meandering and punctuation kept verbatim!"
        logged = rjson("--log", "pain_tolerate",
                       "--answer-file", _write_answer(work, "m01.txt", m01_text))
        responses.append(logged)
        _check(checks, "m01_verbatim_logged",
               m01_text.encode("utf-8") in answers_bytes()
               and logged["answer_sha256"] == _sha_bytes(m01_text.encode("utf-8"))
               and logged["dialogue_state"]["current"]["key"] == "pain_complaints"
               and logged["turn_envelope"]["next_action"]["question"]
               == questions["pain_complaints"]["question"])

        # 3. Partial slot answer stays open, original bytes remain prefix.
        prefix = answers_bytes()
        partial = rjson("--partial", "pain_complaints", "--slot", "complaints",
                        "--actual-at", "07:45",
                        "--answer-file", _write_answer(work, "c1.txt",
                                                       "synthetic complaint one"))
        responses.append(partial)
        _check(checks, "partial_stays_open",
               partial["dialogue_state"]["current"]["key"] == "pain_complaints"
               and partial["slot_progress"]["complete"] is False
               and partial["turn_envelope"]["next_action"]["key"] == "pain_complaints"
               and answers_bytes().startswith(prefix))

        # 4. Early complete log refuses with one Fix and writes nothing.
        before_refuse = answers_bytes()
        refused = call([*runner, "--log", "pain_complaints"], ok=False)
        _check(checks, "early_complete_log_refused",
               "Fix:" in refused.stderr and answers_bytes() == before_refuse)

        # 5. Complete the slots verbatim and log; moves to M03.
        for name, slot, text in (
            ("c2.txt", "complaints", "synthetic complaint two"),
            ("c3.txt", "complaints", "synthetic complaint three"),
            ("u1.txt", "unchanged", "synthetic unchanged part"),
        ):
            out = rjson("--partial", "pain_complaints", "--slot", slot,
                        "--actual-at", "07:46",
                        "--answer-file", _write_answer(work, name, text))
            responses.append(out)
        logged2 = rjson("--log", "pain_complaints", "--actual-at", "07:47")
        responses.append(logged2)
        state_proc = call(
            ["--answers-dir", str(answers), "--date", DATE, "effective",
             "--key", "pain_complaints"], module="flow/repair_amend.py"
        )
        eff_m02 = _read_json(state_proc)["answer"]["text"]
        _check(checks, "m02_assembled_verbatim",
               "synthetic complaint one" in eff_m02
               and "synthetic complaint two" in eff_m02
               and "synthetic complaint three" in eff_m02
               and "synthetic unchanged part" in eff_m02
               and logged2["dialogue_state"]["current"]["key"] == "pain_behavior"
               and logged2["turn_envelope"]["next_action"]["question"]
               == questions["pain_behavior"]["question"]
               and answers_bytes().startswith(prefix))

        # 6. Simulated swallowed prompt: lose obligation state, reconcile from
        # the answers-file commit blocks, recover the owed exact next prompt.
        before_recovery = answers_bytes()
        import shutil
        shutil.rmtree(answers / ".reply-obligations")
        reconcile = _read_json(call(
            ["--answers-dir", str(answers), "--date", DATE, "reconcile"],
            module="flow/reply_obligations.py",
        ))
        owed_proc = call(
            ["--answers-dir", str(answers), "--date", DATE, "owed"],
            module="flow/playback_confirmation.py",
        )
        owed = _read_json(owed_proc)
        _check(checks, "crash_recovery_swallowed_prompt",
               reconcile["ok"] and reconcile["answers_unchanged"]
               and reconcile["pending"] == 0
               and reconcile["receipts_recovered"] >= 3
               and answers_bytes() == before_recovery
               and owed["satisfied"] is False
               and questions["pain_behavior"]["question"]
               in json.dumps(owed, ensure_ascii=False))

        # 7. Meta talk retained without filling slots; design talk pauses and
        # never builds; resume restores flow with the same place.
        pos_before_meta = _read_json(call(
            ["--answers-dir", str(answers), "--date", DATE, "position"],
            module="flow/repair_amend.py",
        ))["position"]
        meta = route("what does this question mean?")
        _check(checks, "meta_talk_retained_not_answer",
               meta["intent"] == "meta" and meta["annotated"]
               and meta["meta_retained"] and not meta["answer_written"]
               and not meta["fills_answer_slot"] and meta["position_unchanged"]
               and meta["position_after"] == pos_before_meta)
        design = route("let's talk about the design of this system")
        _check(checks, "design_talk_pauses_never_builds",
               design["intent"] == "design_talk" and design["flow_paused"]
               and not design["build_authorized"] and design["commands"] == []
               and not design["answer_written"] and design["position_unchanged"])
        resumed = route("resume", "--execute")
        _check(checks, "resume_clears_pause_same_place",
               not resumed["flow_paused"] and resumed["position_unchanged"])
        _check(checks, "answers_untouched_by_meta",
               answers_bytes() == before_recovery)

        # 8. Amend without rewriting history; mirror effective hash matches.
        amend_text = "Synthetic M01 amended effective answer."
        amended = _read_json(call(
            ["--answers-dir", str(answers), "--date", DATE, "amend",
             "--key", "pain_tolerate", "--answer-file",
             _write_answer(work, "amend.txt", amend_text),
             "--said-file",
             _write_answer(work, "amend-said.txt", amend_text),
             "--reason", "fresh-agent amendment", "--actor", "fresh-agent"],
            module="flow/repair_amend.py",
        ))
        eff_state = _read_json(call(
            ["--answers-dir", str(answers), "--date", DATE, "effective"],
            module="flow/repair_amend.py",
        ))
        plan = _read_json(call(
            ["--answers-file", str(answers_path())], module="flow/space_mirror.py"
        ))
        _check(checks, "amend_without_rewriting_and_mirror_hash",
               amended["original_bytes_preserved"]
               and amended["position_unchanged"]
               and amend_text.encode("utf-8") in answers_bytes()
               and m01_text.encode("utf-8") in answers_bytes()
               and eff_state["effective_answer_state_sha256"]
               == plan["effective_answer_state_sha256"]
               and plan["mirror_effective_hash_matches_state"]
               and not plan["authoritative"]
               and not plan["advances_flow_position"]
               and not plan["writes_answers_file"])
        _check(checks, "amend_effective_answer",
               next(a for a in eff_state["answers"]
                    if a["key"] == "pain_tolerate")["text"] == amend_text)

        # 9. Complete the day: skip remaining questions through the runner,
        # checking every emitted prompt uses exact registry wording and every
        # accepted input returns a structured outcome (zero silence).
        skips = 0
        nxt = rjson("--next")
        while nxt.get("next_key"):
            key = nxt["next_key"]
            if nxt.get("next_question") != questions[key]["question"]:
                raise SystemExit(f"FAIL: wording drift on {key}")
            skipped = rjson("--skip", key)
            responses.append(skipped)
            envelope = skipped["turn_envelope"]
            action = envelope["next_action"]
            if action["type"] in ("ask", "log"):
                _check(checks, f"skip_outcome_{key}", True)
                if action["question"] != questions[action["key"]]["question"]:
                    raise SystemExit(f"FAIL: skip next wording drift on {key}")
            else:
                _check(checks, f"skip_outcome_{key}", action["type"] == "complete")
            skips += 1
            nxt = rjson("--next")
            responses.append(nxt)
            if nxt.get("next_key") and nxt["next_question"] != questions[nxt["next_key"]]["question"]:
                raise SystemExit(f"FAIL: next wording drift on {nxt['next_key']}")
        final_next = rjson("--next")
        responses.append(final_next)
        status = rjson("--status")
        responses.append(status)
        silent_responses = sum(
            1 for item in responses if not isinstance(item, dict)
            or not isinstance(item.get("turn_envelope"), dict)
        )
        _check(checks, "day_complete_zero_silence",
               status["dialogue_state"]["day_complete"] is True
               and status["dialogue_state"]["completed_questions"] == 30
               and status["dialogue_state"]["remaining_questions"] == 0
               and final_next["turn_envelope"]["next_action"]["type"] == "complete"
               and silent_responses == 0
               and skips == 28)

        # 10. Space drift gate from the bundle alone.
        drift = _read_json(call(["--check"], module="flow/space_mirror.py"))
        _check(checks, "space_drift_gate_zero",
               drift["ok"] and drift["key_drift"] == 0
               and drift["authoritative"] is False and drift["may_lag"] is True
               and drift["advances_flow_position"] is False)

        # 11. Setup check and byte-exact regeneration in the temporary bundle.
        setup_path = bundle / "setup.html"
        setup_before = setup_path.read_bytes()
        setup_proc = call(["--check-only"], module="scripts/mirror_setup.py")
        setup_check = _read_json(setup_proc)
        regen_proc = call([], module="scripts/mirror_setup.py")
        regen = _read_json(regen_proc)
        setup_after = setup_path.read_bytes()
        setup_text = setup_after.decode("utf-8")
        _check(checks, "setup_regeneration_byte_exact",
               setup_check["ok"] and regen["ok"]
               and setup_before == setup_after
               and _sha_bytes(setup_before) == _sha_bytes(setup_after)
               and all(link in setup_text for link in ATTRIBUTION_LINKS))

        # 12. Final metrics report from the temporary bundle, zero dead air.
        metrics_proc = call(
            ["--bundle-dir", str(bundle)], module="scripts/final_metrics.py"
        )
        metrics = json.loads(metrics_proc.stdout)
        _check(checks, "final_metrics_zero_dead_air",
               metrics["synthetic_only"] is True
               and metrics["live_answer_path_used"] is False
               and metrics["metrics"]["dead_air"]["dead_air_count"] == 0
               and metrics["metrics"]["fixtures"]["dead_air_count"] == 0
               and metrics["metrics"]["fixtures"]["all_zero_dead_air"] is True
               and metrics["metrics"]["task_success"]["success_rate"] == 1.0
               and metrics["metrics"]["recovery"]["recovery_success_rate"] == 1.0
               and metrics["metrics"]["position_integrity"]["position_violations"] == 0)

        return {
            "ok": True,
            "cold_boot_conformance_version": CONFORMANCE_VERSION,
            "bundle_only": bool(bundle_only),
            "fresh_agent_conformance_passed": True,
            "synthetic_only": True,
            "live_answer_path_used": False,
            "checks_passed": len(checks),
            "checks": checks,
            "final_position": status["dialogue_state"]["current"],
            "final_effective_answer_state_sha256": eff_state[
                "effective_answer_state_sha256"
            ],
            "space_key_drift": drift["key_drift"],
            "setup_regeneration_byte_exact": True,
            "setup_sha256": _sha_bytes(setup_after),
            "final_metrics": {
                "dead_air_count": metrics["metrics"]["dead_air"]["dead_air_count"],
                "fixtures_dead_air_count": metrics["metrics"]["fixtures"]["dead_air_count"],
                "task_success_rate": metrics["metrics"]["task_success"]["success_rate"],
                "recovery_success_rate": metrics["metrics"]["recovery"]["recovery_success_rate"],
                "position_violations": metrics["metrics"]["position_integrity"]["position_violations"],
                "commit_to_prompt_p95_seconds": metrics["metrics"]["dead_air"]["commit_to_prompt_p95_seconds"],
            },
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle-dir", default=str(Path(__file__).resolve().parent.parent))
    parser.add_argument("--bundle-only", action="store_true")
    args = parser.parse_args(argv)
    report = build_report(args.bundle_dir, bundle_only=args.bundle_only)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
