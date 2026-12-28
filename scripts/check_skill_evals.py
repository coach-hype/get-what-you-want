#!/usr/bin/env python3
"""NAME
  check_skill_evals.py: verify the skill eval prompts and replay the sample session.

PURPOSE
  What this is: the checker for evals/skill-evals.json.
  Why it exists: prompt lists and the sample session must stay shaped right,
  repeat nothing, and match the runner's real receipts.
  Benefits: one command proves the eval file is valid and the sample session
  still behaves as written.

USAGE
  python3 scripts/check_skill_evals.py [--evals FILE]
  Every command prints JSON. The sample session replays in a temporary folder
  and the command exits 1 when any expected outcome or next key differs.

RECOMMENDED NEXT STEP
  Run: python3 scripts/check_skill_evals.py
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date as Date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import store  # noqa: E402
from ssot import loader  # noqa: E402

DEFAULT_EVALS = ROOT / "evals" / "skill-evals.json"
PROMPT_COUNT = 8
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ACTIONS = ("log", "partial", "meta")


class EvalError(store.StoreError):
    """Fail-closed eval error naming what failed, why, and the one fix."""


def _load(path):
    if not path.is_file():
        raise EvalError(
            f"the eval file was not found: {path}.",
            "the checker reads the prompt lists and sample session from it.",
            "restore evals/skill-evals.json and re-run python3 "
            "scripts/check_skill_evals.py.",
        )
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvalError(
            f"the eval file could not be read as JSON ({exc}).",
            "the checker needs one valid JSON object.",
            "fix the JSON in evals/skill-evals.json and re-run.",
        ) from exc


def _check_prompt_list(value, name, problems):
    if not isinstance(value, list):
        problems.append(f"{name} is not a list.")
        return []
    if len(value) != PROMPT_COUNT:
        problems.append(
            f"{name} has {len(value)} prompts; expected {PROMPT_COUNT}.")
    prompts = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            problems.append(f"{name}[{index}] is not a non-empty string.")
            continue
        prompts.append(item.strip())
    return prompts


def _check_shape(data, problems):
    if not isinstance(data, dict):
        problems.append("the eval file must be one JSON object.")
        return [], []
    for key in ("should_trigger", "should_not_trigger", "sample_session"):
        if key not in data:
            problems.append(f"missing key {key!r}.")
    trigger = _check_prompt_list(data.get("should_trigger"),
                                 "should_trigger", problems)
    not_trigger = _check_prompt_list(data.get("should_not_trigger"),
                                     "should_not_trigger", problems)
    session = data.get("sample_session")
    if not isinstance(session, dict):
        problems.append("sample_session is not an object.")
    else:
        date_text = session.get("date")
        if not isinstance(date_text, str) or not DATE_RE.match(date_text):
            problems.append("sample_session.date must look like YYYY-MM-DD.")
        else:
            try:
                Date.fromisoformat(date_text)
            except ValueError:
                problems.append("sample_session.date is not a real date.")
        turns = session.get("turns")
        if not isinstance(turns, list):
            problems.append("sample_session.turns is not a list.")
        elif len(turns) != 3:
            problems.append(
                f"sample_session.turns has {len(turns)} turns; expected 3.")
        else:
            seen_actions = []
            for index, turn in enumerate(turns):
                where = f"sample_session.turns[{index}]"
                if not isinstance(turn, dict):
                    problems.append(f"{where} is not an object.")
                    continue
                action = turn.get("action")
                if action not in ACTIONS:
                    problems.append(
                        f"{where}.action must be one of {', '.join(ACTIONS)}.")
                    continue
                seen_actions.append(action)
                if action == "log":
                    required = ("key", "answer", "outcome", "next_key")
                elif action == "partial":
                    required = ("key", "slot", "answer", "outcome", "next_key")
                else:
                    required = ("utterance", "outcome", "next_key")
                for field in required:
                    value = turn.get(field)
                    if not isinstance(value, str) or not value.strip():
                        problems.append(
                            f"{where}.{field} must be a non-empty string.")
            if seen_actions != list(ACTIONS):
                problems.append(
                    "sample_session.turns must be log, partial, then meta.")
    return trigger, not_trigger


def _duplicate_prompts(trigger, not_trigger):
    seen = {}
    duplicates = []
    for name, prompts in (("should_trigger", trigger),
                          ("should_not_trigger", not_trigger)):
        for prompt in prompts:
            key = " ".join(prompt.split()).lower()
            if key in seen:
                duplicates.append({
                    "prompt": prompt,
                    "first": seen[key],
                    "second": name,
                })
            else:
                seen[key] = name
    return duplicates


def _run_json(command, env, mismatches, label):
    proc = subprocess.run(command, env=env, cwd=str(ROOT),
                          capture_output=True, text=True)
    if proc.returncode != 0:
        mismatches.append({
            "turn": label,
            "problem": f"command exited {proc.returncode}",
            "stderr": proc.stderr.strip(),
        })
        return None
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        mismatches.append({
            "turn": label,
            "problem": f"command did not print JSON ({exc})",
        })
        return None


def _replay(session, mismatches):
    results = []
    with tempfile.TemporaryDirectory(prefix="gwyw-skill-evals-") as td:
        tmp = Path(td)
        answers = tmp / "answers"
        answers.mkdir()
        config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
        config["paths"]["answers_dir"] = str(answers)
        config_path = tmp / loader.LOCAL_CONFIG_NAME
        config_path.write_text(json.dumps(config), encoding="utf-8")
        env = dict(
            os.environ,
            HOME=str(tmp / "fake-home"),
            GET_WHAT_YOU_WANT_ANSWERS_DIR=str(answers),
            GET_WHAT_YOU_WANT_CONFIG=str(config_path),
        )
        env.pop("GET_WHAT_YOU_WANT_OBLIGATIONS_DIR", None)
        date_text = session["date"]
        for index, turn in enumerate(session["turns"]):
            action = turn["action"]
            label = f"turn {index + 1} ({action})"
            text = turn["answer"] if action != "meta" else turn["utterance"]
            words = tmp / f"turn-{index + 1}.txt"
            words.write_text(text, encoding="utf-8")
            if action == "log":
                receipt = _run_json(
                    [sys.executable, str(ROOT / "flow_runner.py"),
                     "--date", date_text, "--log", turn["key"],
                     "--actual-at", "07:40",
                     "--answer-file", str(words)],
                    env, mismatches, label,
                )
                if receipt is not None:
                    envelope = receipt.get("turn_envelope") or {}
                    real_outcome = envelope.get("outcome")
                    action_next = envelope.get("next_action") or {}
                    real_next = action_next.get("key")
            elif action == "partial":
                receipt = _run_json(
                    [sys.executable, str(ROOT / "flow_runner.py"),
                     "--date", date_text, "--partial", turn["key"],
                     "--slot", turn["slot"], "--actual-at", "07:45",
                     "--answer-file", str(words)],
                    env, mismatches, label,
                )
                if receipt is not None:
                    envelope = receipt.get("turn_envelope") or {}
                    real_outcome = envelope.get("outcome")
                    action_next = envelope.get("next_action") or {}
                    real_next = action_next.get("key")
            else:
                receipt = _run_json(
                    [sys.executable, str(ROOT / "flow/meta_router.py"),
                     "--answers-dir", str(answers),
                     "--date", date_text, "route",
                     "--utterance-file", str(words)],
                    env, mismatches, label,
                )
                if receipt is not None:
                    meta_ok = (
                        receipt.get("intent") == "meta"
                        and receipt.get("meta_retained") is True
                        and receipt.get("answer_written") is False
                        and receipt.get("position_unchanged") is True
                    )
                    real_outcome = "meta_retained" if meta_ok else receipt.get(
                        "intent")
                    action_next = receipt.get("next_action") or {}
                    position = receipt.get("position_after") or {}
                    real_next = action_next.get("key") or position.get("next_key")
            if receipt is None:
                continue
            expected_outcome = turn["outcome"]
            expected_next = turn["next_key"]
            turn_ok = (real_outcome == expected_outcome
                       and real_next == expected_next)
            if real_outcome != expected_outcome:
                mismatches.append({
                    "turn": label,
                    "field": "outcome",
                    "expected": expected_outcome,
                    "actual": real_outcome,
                })
            if real_next != expected_next:
                mismatches.append({
                    "turn": label,
                    "field": "next_key",
                    "expected": expected_next,
                    "actual": real_next,
                })
            results.append({
                "turn": label,
                "outcome": real_outcome,
                "next_key": real_next,
                "ok": turn_ok,
            })
    return results


def check(path):
    data = _load(path)
    problems = []
    trigger, not_trigger = _check_shape(data, problems)
    duplicates = _duplicate_prompts(trigger, not_trigger)
    mismatches = []
    turns = []
    if not problems:
        turns = _replay(data["sample_session"], mismatches)
    ok = not problems and not duplicates and not mismatches
    return {
        "ok": ok,
        "command": "check",
        "evals": str(path),
        "should_trigger": len(trigger),
        "should_not_trigger": len(not_trigger),
        "duplicates": duplicates,
        "shape_problems": problems,
        "turns": turns,
        "mismatches": mismatches,
        "next_step": (
            "The eval file is valid and the sample session matches the "
            "runner receipts."
            if ok else
            "Fix each listed problem or run python3 scripts/check_skill_evals.py."
        ),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--evals", help="eval JSON file (default: evals/skill-evals.json)")
    args = parser.parse_args(argv)
    path = Path(args.evals).expanduser() if args.evals else DEFAULT_EVALS
    try:
        out = check(path)
    except (EvalError, loader.SsotError) as exc:
        out = {
            "ok": False,
            "command": "check",
            "evals": str(path),
            "error": str(exc),
            "next_step": "Fix the eval file and rerun python3 scripts/check_skill_evals.py.",
        }
        print(json.dumps(out, indent=2, ensure_ascii=False))
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    if not out["ok"]:
        detail_parts = []
        if out["shape_problems"]:
            detail_parts.append("shape: " + "; ".join(out["shape_problems"]))
        if out["duplicates"]:
            detail_parts.append(
                "duplicates: " + ", ".join(
                    item["prompt"] for item in out["duplicates"]))
        if out["mismatches"]:
            detail_parts.append(
                "mismatches: " + "; ".join(
                    f"{item.get('turn')} {item.get('field', item.get('problem'))} "
                    f"expected {item.get('expected')!r} got {item.get('actual')!r}"
                    for item in out["mismatches"]))
        print(
            "REFUSED: the skill evals failed. Why: "
            + " | ".join(detail_parts)
            + ". Fix: update evals/skill-evals.json to match the runner "
              "receipts, then re-run python3 scripts/check_skill_evals.py.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
