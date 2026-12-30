#!/usr/bin/env python3
"""Dialogue state and turn envelope composer for Get What You Want.

What this is: the machine-readable dialogue state snapshot and the turn
envelope composer used by flow_runner.py. A dialogue state is derived from the
registry plus the append-only answers file position (never stored separately).
A turn envelope wraps one runner outcome with exactly three things:
  - acknowledgement: what the system heard/did (machine code + human message)
  - progress: where the day stands (counts derived from the registry)
  - next_action: exactly one next action (ask, log, phase_complete, complete, crisis, paused)

Why it exists: dialogue turns need deterministic, machine-readable structure
while existing runner JSON stays valid during transition. The composer
compares every emitted question string byte-for-byte against ssot/registry.json and
fails closed on wording drift; it never addresses questions by shorthand.

How to use:
  from dialogue_state import build_dialogue_state, compose_turn_envelope
  python3 flow/dialogue_state.py --check    verify exact registry wording bindings
Portable: Python 3 + requirements.txt.
One next step: run `python3 flow/dialogue_state.py --check`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import registry as registry_mod  # noqa: E402
from ssot import loader  # noqa: E402

DIALOGUE_STATE_VERSION = "1.0.0"
TURN_ENVELOPE_VERSION = "1.0.0"

TURN_TYPES = ("next", "status", "log", "partial", "skip", "nudge", "due")
ACTION_TYPES = ("ask", "log", "phase_complete", "complete", "crisis", "paused")
REQUIRED_ENVELOPE_FIELDS = (
    "envelope_version",
    "turn",
    "outcome",
    "acknowledgement",
    "progress",
    "next_action",
    "dialogue_state",
    "provenance",
)
REQUIRED_PROGRESS_FIELDS = (
    "date",
    "completed_questions",
    "total_questions",
    "remaining_questions",
    "answered_questions",
    "skipped_questions",
    "day_complete",
)


class DialogueStateError(Exception):
    """Fail-closed error naming what failed, why, and the one fix."""

    def __init__(self, message, why, fix):
        super().__init__(f"{message} Why: {why} Fix: {fix}")
        self.message = message
        self.why = why
        self.fix = fix


def canonical_question_map(registry):
    """Return key -> canonical registry question info in canonical order."""
    canonical = {}
    for phase in registry.get("phases", []):
        phase_id = phase.get("phase")
        phase_label = phase.get("label", phase_id)
        for question in phase.get("questions", []):
            canonical[question["key"]] = {
                "id": question["id"],
                "key": question["key"],
                "phase": phase_id,
                "phase_label": phase_label,
                "question": question["question"],
                "slots": question.get("slots") or [],
            }
    return canonical


def verify_exact_question(key, text, registry):
    """Fail closed unless text is byte-for-byte the registry wording for key."""
    canonical = canonical_question_map(registry)
    if key not in canonical:
        raise DialogueStateError(
            f"question key {key!r} is not in the canonical registry.",
            "the dialogue composer may only address registry questions.",
            "use a key from ssot/registry.json (run flow_runner.py --status for next_key).",
        )
    expected = canonical[key]["question"]
    if text != expected:
        raise DialogueStateError(
            f"question wording drift for {key!r}: expected {expected!r}, got {text!r}.",
            "exact registry wording prevents improvising or paraphrasing questions.",
            "emit the registry question string unchanged (never shorthand).",
        )
    return text


def question_sha256(registry, key):
    """SHA-256 of the exact registry wording for one question key."""
    canonical = canonical_question_map(registry)
    if key not in canonical:
        raise DialogueStateError(
            f"question key {key!r} is not in the canonical registry.",
            "wording receipts exist only for canonical questions.",
            "use a key from ssot/registry.json.",
        )
    return hashlib.sha256(canonical[key]["question"].encode("utf-8")).hexdigest()


def make_acknowledgement(code, message, **details):
    """Build the machine-readable acknowledgement block for a turn outcome."""
    if not isinstance(code, str) or not code.strip():
        raise DialogueStateError(
            "acknowledgement code must be a non-empty string.",
            "every turn outcome needs a machine-readable acknowledgement code.",
            "pass a stable snake_case code such as answer_logged.",
        )
    if not isinstance(message, str) or not message.strip():
        raise DialogueStateError(
            "acknowledgement message must be a non-empty string.",
            "every turn outcome needs a readable acknowledgement.",
            "pass a short confirmation or status sentence.",
        )
    acknowledgement = {"code": code.strip(), "message": message.strip()}
    acknowledgement.update(details)
    return acknowledgement


def build_dialogue_state(
    *,
    date,
    timezone,
    questions_version,
    phases,
    done,
    next_info=None,
    phase_scope=None,
    counts=None,
    warnings=None,
    registry=None,
):
    """Build the machine-readable dialogue state from position + registry.

    `phases` is the scheduled phase list from the runner; `done` is the
    logged-key map from the answers file (completed or skipped); `next_info`
    is flow_runner's next_question() result. Nothing is persisted here: state
    is derived from the answers file every time.
    """
    if registry is not None:
        canonical = canonical_question_map(registry)
        for phase in phases:
            for question in phase.get("questions", []):
                key = question["key"]
                if key not in canonical:
                    raise DialogueStateError(
                        f"runner question key {key!r} is missing from the registry.",
                        "dialogue state must be derived from the canonical registry.",
                        "restore ssot/registry.json or reload the runner from the same bundle.",
                    )
                verify_exact_question(key, question["question"], registry)

    phase_states = []
    completed_keys = []
    remaining_keys = []
    total_questions = 0
    for phase in phases:
        questions = phase.get("questions", [])
        total_questions += len(questions)
        phase_done = [q["key"] for q in questions if q["key"] in done]
        phase_remaining = [q["key"] for q in questions if q["key"] not in done]
        completed_keys.extend(phase_done)
        remaining_keys.extend(phase_remaining)
        phase_states.append(
            {
                "phase": phase["phase"],
                "label": phase.get("label", phase["phase"]),
                "completed": len(phase_done),
                "total": len(questions),
                "done": phase_done,
                "remaining": phase_remaining,
                "complete": not phase_remaining,
            }
        )

    if phase_scope is not None and not any(
        p["phase"] == phase_scope for p in phase_states
    ):
        raise DialogueStateError(
            f"unknown phase scope {phase_scope!r}.",
            "phase-scoped state must name a real registry phase.",
            "use one of: " + ", ".join(p["phase"] for p in phases) + ".",
        )

    answered_keys = [
        key for key in completed_keys if not (done.get(key) or {}).get("skipped")
    ]
    skipped_keys = [
        key for key in completed_keys if (done.get(key) or {}).get("skipped")
    ]

    current = None
    if next_info and next_info.get("next_key"):
        key = next_info["next_key"]
        if registry is not None:
            canonical = canonical_question_map(registry)
            if key not in canonical:
                raise DialogueStateError(
                    f"next question key {key!r} is missing from the registry.",
                    "dialogue state only addresses canonical registry questions.",
                    "restore ssot/registry.json or the answers file position.",
                )
            if next_info.get("next_id") != canonical[key]["id"]:
                raise DialogueStateError(
                    f"next question id {next_info.get('next_id')!r} does not match "
                    f"registry id {canonical[key]['id']!r} for {key!r}.",
                    "ids and keys must stay bound to the same canonical question.",
                    "repair the runner/registry pair so ids derive from ssot/registry.json.",
                )
            verify_exact_question(key, next_info.get("next_question"), registry)
        current = {
            "id": next_info.get("next_id"),
            "key": key,
            "phase": next_info.get("phase"),
            "phase_label": next_info.get("phase_label"),
            "question": next_info.get("next_question"),
            "scheduled": next_info.get("scheduled"),
        }
        if "slot_progress" in next_info and next_info["slot_progress"] is not None:
            current["slot_progress"] = next_info["slot_progress"]

    percent_complete = (
        round(len(completed_keys) / total_questions, 4) if total_questions else 1.0
    )
    state = {
        "state_version": DIALOGUE_STATE_VERSION,
        "date": date,
        "timezone": timezone,
        "questions_version": questions_version,
        "completed_questions": len(completed_keys),
        "total_questions": total_questions,
        "remaining_questions": len(remaining_keys),
        "answered_questions": len(answered_keys),
        "skipped_questions": len(skipped_keys),
        "percent_complete": percent_complete,
        "day_complete": not remaining_keys,
        "completed_keys": completed_keys,
        "remaining_keys": remaining_keys,
        "phases": phase_states,
        "current": current,
        "phase_scope": phase_scope,
        "warnings": list(warnings or []),
    }
    if counts is not None:
        state["registry_counts"] = counts
    return state


def question_action(
    registry,
    key,
    *,
    scheduled=None,
    slot_progress=None,
    action_type="ask",
    phase=None,
    phase_label=None,
):
    """Build one next action for a registry question, verifying exact wording."""
    if action_type not in ("ask", "log"):
        raise DialogueStateError(
            f"invalid question action type {action_type!r}.",
            "question actions are either ask or log.",
            "use ask for a question/remaining parts or log for a complete slot answer.",
        )
    canonical = canonical_question_map(registry)
    if key not in canonical:
        raise DialogueStateError(
            f"question key {key!r} is not in the canonical registry.",
            "the dialogue composer may only emit canonical registry questions.",
            "use a key from ssot/registry.json.",
        )
    info = canonical[key]
    action = {
        "type": action_type,
        "id": info["id"],
        "key": info["key"],
        "phase": phase if phase is not None else info["phase"],
        "phase_label": phase_label if phase_label is not None else info["phase_label"],
        "question": verify_exact_question(key, info["question"], registry),
        "scheduled": scheduled,
    }
    if slot_progress is not None:
        action["slot_progress"] = slot_progress
        if action_type == "ask":
            action["ask_for"] = slot_progress.get("remaining_text")
    if action_type == "log":
        action["instruction"] = f"--log {key} to complete"
    return action


def next_action_from_state(state, *, registry=None, force_type=None):
    """Derive exactly one next action from dialogue state."""
    current = state.get("current")
    if not current:
        if state.get("day_complete"):
            return {
                "type": "complete",
                "message": loader.load_config().replies.day_complete_counted.format(
                    date=state["date"], total=state["total_questions"]),
            }
        phase_scope = state.get("phase_scope")
        if phase_scope:
            phase_state = next(
                (p for p in state.get("phases", []) if p["phase"] == phase_scope),
                None,
            )
            label = phase_state["label"] if phase_state else phase_scope
            return {
                "type": "phase_complete",
                "phase": phase_scope,
                "phase_label": label,
                "message": loader.load_config().replies.scope_complete.format(
                    label=label, date=state["date"]),
            }
        raise DialogueStateError(
            f"dialogue state for {state.get('date')} has no current question but "
            "the day is not complete.",
            "every open day needs one exact next question to ask.",
            "rebuild dialogue state from the answers file and registry.",
        )

    if force_type not in (None, "ask", "log"):
        raise DialogueStateError(
            f"invalid forced action type {force_type!r}.",
            "a current question can only be asked or logged.",
            "use ask, log, or no override.",
        )
    action_type = force_type or "ask"
    if registry is not None:
        verify_exact_question(current["key"], current.get("question"), registry)
    action = {
        "type": action_type,
        "id": current.get("id"),
        "key": current["key"],
        "phase": current.get("phase"),
        "phase_label": current.get("phase_label"),
        "question": current.get("question"),
        "scheduled": current.get("scheduled"),
    }
    if current.get("slot_progress") is not None:
        action["slot_progress"] = current["slot_progress"]
        if action_type == "ask":
            action["ask_for"] = current["slot_progress"].get("remaining_text")
    if action_type == "log":
        action["instruction"] = f"--log {current['key']} to complete"
    return action


def validate_turn_envelope(envelope, *, registry=None):
    """Fail closed unless every envelope outcome has ack, progress, one action."""
    if not isinstance(envelope, dict):
        raise DialogueStateError(
            "turn envelope is not a JSON object.",
            "the runner emits machine-readable envelopes.",
            "compose the envelope with compose_turn_envelope().",
        )
    missing = [field for field in REQUIRED_ENVELOPE_FIELDS if field not in envelope]
    if missing:
        raise DialogueStateError(
            f"turn envelope is missing required fields: {', '.join(missing)}.",
            "every turn outcome carries acknowledgement, progress, and one next action.",
            "compose the envelope with compose_turn_envelope().",
        )
    expected_provenance = loader.load_config().wording.provenance
    if envelope["provenance"] != expected_provenance:
        raise DialogueStateError(
            f"unknown provenance {envelope['provenance']!r}.",
            "framework turns carry the configured provenance mark.",
            "compose the envelope with compose_turn_envelope().",
        )
    if envelope["turn"] not in TURN_TYPES:
        raise DialogueStateError(
            f"unknown turn type {envelope['turn']!r}.",
            "turn types map one-to-one to runner modes.",
            "use one of: " + ", ".join(TURN_TYPES) + ".",
        )
    if not isinstance(envelope["outcome"], str) or not envelope["outcome"].strip():
        raise DialogueStateError(
            "turn envelope outcome must be a non-empty string.",
            "outcome names the specific result of the turn.",
            "pass a stable outcome code such as answer_logged.",
        )
    ack = envelope["acknowledgement"]
    if (
        not isinstance(ack, dict)
        or not isinstance(ack.get("code"), str)
        or not ack["code"].strip()
        or not isinstance(ack.get("message"), str)
        or not ack["message"].strip()
    ):
        raise DialogueStateError(
            "turn envelope acknowledgement needs non-empty code and message.",
            "every turn outcome must acknowledge what happened.",
            "use make_acknowledgement(code, message).",
        )
    progress = envelope["progress"]
    if not isinstance(progress, dict):
        raise DialogueStateError(
            "turn envelope progress must be an object.",
            "every turn outcome reports machine-readable progress.",
            "derive progress from dialogue_state.",
        )
    missing_progress = [f for f in REQUIRED_PROGRESS_FIELDS if f not in progress]
    if missing_progress:
        raise DialogueStateError(
            f"turn envelope progress is missing: {', '.join(missing_progress)}.",
            "every turn outcome reports the full progress counts.",
            "derive progress from dialogue_state.",
        )
    completed = progress["completed_questions"]
    total = progress["total_questions"]
    remaining = progress["remaining_questions"]
    if not all(isinstance(v, int) and v >= 0 for v in (completed, total, remaining)):
        raise DialogueStateError(
            "turn envelope progress counts must be non-negative integers.",
            "progress counts are derived from registry and answers.",
            "rebuild dialogue state from the answers file.",
        )
    if completed + remaining != total:
        raise DialogueStateError(
            f"progress counts do not add up: {completed} + {remaining} != {total}.",
            "completed plus remaining must equal the registry total.",
            "rebuild dialogue state from the answers file and registry.",
        )
    action = envelope["next_action"]
    if not isinstance(action, dict) or not isinstance(action.get("type"), str):
        raise DialogueStateError(
            "turn envelope must carry exactly one next_action object.",
            "a turn may only direct one next action.",
            "compose next_action as a single object with a type.",
        )
    if action["type"] not in ACTION_TYPES:
        raise DialogueStateError(
            f"unknown next_action type {action['type']!r}.",
            "the action vocabulary is closed for machine consumers.",
            "use one of: " + ", ".join(ACTION_TYPES) + ".",
        )
    if action["type"] in ("crisis", "paused") and not str(action.get("message") or "").strip():
        raise DialogueStateError(
            f"{action['type']} next_action has no message.",
            "the next action needs its line, so the host has words to say.",
            "build the action with crisis.action() or pause.action().",
        )
    if action["type"] in ("ask", "log"):
        for field in ("id", "key", "question"):
            if not isinstance(action.get(field), str) or not action[field].strip():
                raise DialogueStateError(
                    f"next_action {action['type']} is missing {field}.",
                    "question actions must name the exact registry question.",
                    "use question_action() so wording and ids come from ssot/registry.json.",
                )
        if registry is not None:
            verify_exact_question(action["key"], action["question"], registry)
    state = envelope["dialogue_state"]
    if not isinstance(state, dict):
        raise DialogueStateError(
            "turn envelope dialogue_state must be an object.",
            "envelopes emit turn data through dialogue state.",
            "build dialogue_state with build_dialogue_state().",
        )
    if registry is not None:
        current = state.get("current")
        if current:
            verify_exact_question(current["key"], current.get("question"), registry)
    return True


def compose_turn_envelope(
    *,
    turn,
    outcome,
    dialogue_state,
    acknowledgement,
    slot_progress=None,
    next_action=None,
    next_action_type=None,
    registry=None,
):
    """Compose one turn envelope from a dialogue state and outcome.

    Existing runner outputs remain unchanged; callers attach the returned
    envelope alongside their legacy fields.
    """
    if next_action is None:
        action = next_action_from_state(
            dialogue_state, registry=registry, force_type=next_action_type
        )
        if slot_progress is not None:
            action = dict(action)
            action["slot_progress"] = slot_progress
            if action["type"] == "ask":
                action["ask_for"] = slot_progress.get("remaining_text")
    else:
        action = dict(next_action)

    if isinstance(acknowledgement, str):
        ack = make_acknowledgement("acknowledged", acknowledgement)
    else:
        ack = dict(acknowledgement)

    progress = {
        "date": dialogue_state["date"],
        "completed_questions": dialogue_state["completed_questions"],
        "total_questions": dialogue_state["total_questions"],
        "remaining_questions": dialogue_state["remaining_questions"],
        "answered_questions": dialogue_state["answered_questions"],
        "skipped_questions": dialogue_state["skipped_questions"],
        "day_complete": dialogue_state["day_complete"],
        "percent_complete": dialogue_state["percent_complete"],
    }
    current = dialogue_state.get("current")
    if current:
        progress["current_key"] = current["key"]
        progress["current_id"] = current["id"]
        progress["current_phase"] = current["phase"]
    if slot_progress is not None:
        progress["slot_progress"] = slot_progress
        progress["slot_key"] = action.get("key") or (
            current["key"] if current else None
        )

    envelope = {
        "envelope_version": TURN_ENVELOPE_VERSION,
        "turn": turn,
        "outcome": outcome,
        "acknowledgement": ack,
        "progress": progress,
        "next_action": action,
        "dialogue_state": dialogue_state,
        "provenance": loader.load_config().wording.provenance,
    }
    validate_turn_envelope(envelope, registry=registry)
    return envelope


def registry_wording_report(registry=None):
    """Verify every registry question binds exactly; return a check report."""
    if registry is None:
        registry = registry_mod.load_registry(HERE)
    canonical = canonical_question_map(registry)
    bindings = {}
    for key, info in canonical.items():
        question_sha = question_sha256(registry, key)
        verify_exact_question(key, info["question"], registry)
        bindings[key] = {
            "id": info["id"],
            "phase": info["phase"],
            "question_sha256": question_sha,
        }
    return {
        "ok": True,
        "dialogue_state_version": DIALOGUE_STATE_VERSION,
        "turn_envelope_version": TURN_ENVELOPE_VERSION,
        "question_count": len(canonical),
        "exact_registry_match": True,
        "bindings": bindings,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify exact registry wording bindings and print a report",
    )
    args = parser.parse_args(argv)
    try:
        report = registry_wording_report()
    except (registry_mod.RegistryError, DialogueStateError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    if args.check:
        print(json.dumps(report, indent=2))
        return 0
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
