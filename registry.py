#!/usr/bin/env python3
"""Canonical registry and configuration loader for Get What You Want.

What this is: the one place that loads the question registry
(registry.json) and runtime configuration (config.json when present, else
config.example.json), validates the schedule and timezone, and derives
question/slot counts from the registry instead of hardcoding them.

Why it exists: question wording, ids, keys, slots, and order are registry
content; when questions happen and which timezone dates/timestamps use are
configuration content. Keeping them separate prevents timezone or check-in
time changes from drifting into question strings, and lets every tool derive
counts from one authority.

How to use:
  python3 registry.py            print derived counts and verify them
                                 against the registry's approved totals
  from registry import load_registry, load_config, schedule_config
Portable: Python 3 stdlib only.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

BASE_DIR = Path(__file__).resolve().parent
REGISTRY_FILENAME = "registry.json"
LEGACY_QUESTIONS_FILENAME = "questions.json"
CONFIG_ENV = "GET_WHAT_YOU_WANT_CONFIG"
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class RegistryError(Exception):
    """Fail-closed error naming what failed, why, and the one fix."""

    def __init__(self, message, why, fix):
        super().__init__(f"{message} Why: {why} Fix: {fix}")


def _read_json(path, what, fix):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RegistryError(
            f"{what} not found: {path}.",
            f"{what} is canonical state and will not be guessed.",
            fix,
        )
    except (OSError, json.JSONDecodeError) as e:
        raise RegistryError(
            f"cannot read {what} {path} (error: {e}).",
            f"a malformed {what} would make the flow drift or fail open.",
            fix,
        )


def load_registry(base_dir=None):
    """Load and structurally validate the canonical question registry."""
    base = Path(base_dir) if base_dir else BASE_DIR
    path = base / REGISTRY_FILENAME
    registry = _read_json(
        path,
        "canonical registry",
        f"restore {REGISTRY_FILENAME} next to the runner and re-run.",
    )
    if not isinstance(registry, dict) or not isinstance(registry.get("phases"), list):
        raise RegistryError(
            f"registry {path} has no phases list.",
            "the runner asks only from the canonical registry, never from memory.",
            f"restore a valid {REGISTRY_FILENAME} and re-run.",
        )
    seen_keys = set()
    seen_ids = set()
    for phase in registry["phases"]:
        if not isinstance(phase, dict) or not phase.get("phase") or not isinstance(
            phase.get("questions"), list
        ):
            raise RegistryError(
                f"registry {path} has a malformed phase entry.",
                "every phase needs a phase id and a questions list.",
                f"repair {REGISTRY_FILENAME} and re-run.",
            )
        for q in phase["questions"]:
            if not all(isinstance(q.get(f), str) and q.get(f) for f in ("id", "key", "question")):
                raise RegistryError(
                    f"registry {path} question in {phase['phase']} is missing id/key/question.",
                    "question rows need a stable id, canonical key, and exact wording.",
                    f"repair {REGISTRY_FILENAME} and re-run.",
                )
            if q["key"] in seen_keys:
                raise RegistryError(
                    f"registry {path} repeats question key {q['key']!r}.",
                    "duplicate keys make answers ambiguous.",
                    f"give every question a unique key in {REGISTRY_FILENAME}.",
                )
            if q["id"] in seen_ids:
                raise RegistryError(
                    f"registry {path} repeats question id {q['id']!r}.",
                    "duplicate ids make answer headers ambiguous.",
                    f"give every question a unique id in {REGISTRY_FILENAME}.",
                )
            seen_keys.add(q["key"])
            seen_ids.add(q["id"])
            for slot in q.get("slots", []) or []:
                if not isinstance(slot, dict) or not slot.get("name"):
                    raise RegistryError(
                        f"registry {path} question {q['key']} has a malformed slot.",
                        "slots need name, label, min, and max.",
                        f"repair the slots for {q['key']} in {REGISTRY_FILENAME}.",
                    )
                if not isinstance(slot.get("min"), int) or not isinstance(slot.get("max"), int):
                    raise RegistryError(
                        f"registry {path} slot {slot.get('name')!r} on {q['key']} needs integer min/max.",
                        "slot completeness is checked against min/max counts.",
                        f"repair the slot counts for {q['key']} in {REGISTRY_FILENAME}.",
                    )
    return registry


def derive_counts(registry):
    """Derive question and slot totals from the registry (never hardcoded)."""
    phases = {}
    slot_questions = 0
    slots = 0
    slot_min_total = 0
    slot_max_total = 0
    questions = 0
    for phase in registry["phases"]:
        qs = phase["questions"]
        phases[phase["phase"]] = len(qs)
        questions += len(qs)
        for q in qs:
            q_slots = q.get("slots") or []
            if q_slots:
                slot_questions += 1
                slots += len(q_slots)
                slot_min_total += sum(s["min"] for s in q_slots)
                slot_max_total += sum(s["max"] for s in q_slots)
    return {
        "questions": questions,
        "phases": phases,
        "slot_questions": slot_questions,
        "slots": slots,
        "slot_min_total": slot_min_total,
        "slot_max_total": slot_max_total,
    }


def verify_approved_totals(registry):
    """Compare derived counts with the registry's approved totals."""
    derived = derive_counts(registry)
    approved = registry.get("approved_totals") or {}
    mismatches = []
    for key, expected in approved.items():
        actual = derived.get(key)
        if actual != expected:
            mismatches.append({"field": key, "approved": expected, "derived": actual})
    return (
        bool(approved) and not mismatches,
        derived,
        approved,
        mismatches,
    )


def load_config(base_dir=None, config_path=None):
    """Load config.json when present, else config.example.json.

    Precedence: explicit config_path, then GET_WHAT_YOU_WANT_CONFIG, then
    config.json, then config.example.json, all under base_dir.
    Returns (config_dict, path).
    """
    base = Path(base_dir) if base_dir else BASE_DIR
    if config_path:
        path = Path(config_path).expanduser()
    else:
        env_path = os.environ.get(CONFIG_ENV)
        if env_path:
            path = Path(env_path).expanduser()
        elif (base / "config.json").exists():
            path = base / "config.json"
        else:
            path = base / "config.example.json"
    config = _read_json(
        path,
        "configuration",
        "copy config.example.json to config.json, edit it, or restore "
        "config.example.json, then re-run.",
    )
    if not isinstance(config, dict):
        raise RegistryError(
            f"configuration {path} is not a JSON object.",
            "configuration must hold timezone, schedule, and paths as named fields.",
            "repair the JSON object and re-run.",
        )
    return config, path


def timezone_name(config):
    """Return a validated IANA timezone name from configuration."""
    tz_name = config.get("timezone")
    if not isinstance(tz_name, str) or not tz_name.strip():
        raise RegistryError(
            "configuration has no timezone.",
            "dates, timestamps, and schedule labels must not assume a fixed zone.",
            'set "timezone" to an IANA name like "Europe/London" in config and re-run.',
        )
    tz_name = tz_name.strip()
    try:
        ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as e:
        raise RegistryError(
            f"config timezone {tz_name!r} is not a known IANA timezone ({e}).",
            "schedule entries and answer timestamps must use the person's real timezone.",
            'set "timezone" to an IANA name like "Europe/London" and re-run.',
        )
    return tz_name


def timezone_label(config):
    """Short display label for schedule strings; falls back to the IANA name."""
    label = config.get("timezone_label")
    if isinstance(label, str) and label.strip():
        return label.strip()
    return timezone_name(config)


def _check_time(value, field):
    if not isinstance(value, str) or not TIME_RE.match(value):
        raise RegistryError(
            f"config field {field} must be HH:MM 24h, got {value!r}.",
            "schedule times and cron expressions are built from these values.",
            f'set {field} to a time like "09:00" and re-run.',
        )
    return value


def schedule_config(config, registry):
    """Validate config schedule content and derive schedule labels.

    Question content no longer carries scheduled strings. This returns the
    schedule times keyed to registry phases/questions plus the human labels
    used in --next/--status and answer headers.
    """
    tz_name = timezone_name(config)
    tz_label = timezone_label(config)
    schedule = config.get("schedule")
    if not isinstance(schedule, dict):
        raise RegistryError(
            "configuration has no schedule object.",
            "schedule times live in configuration, not in question content.",
            'add a "schedule" object like config.example.json and re-run.',
        )

    daytime_questions = []
    phase_labels = {}
    for phase in registry["phases"]:
        phase_labels[phase["phase"]] = phase.get("label", phase["phase"])
        if phase["phase"] == "daytime":
            daytime_questions = phase["questions"]
    if not daytime_questions:
        raise RegistryError(
            "registry has no daytime phase questions to schedule.",
            "config daytime check-ins map to the daytime questions in canonical order.",
            "restore the daytime phase in registry.json and re-run.",
        )
    expected_keys = [q["key"] for q in daytime_questions]

    raw_daytime = schedule.get("daytime_check_ins")
    if isinstance(raw_daytime, dict):
        missing = [k for k in expected_keys if k not in raw_daytime]
        extra = [k for k in raw_daytime if k not in expected_keys]
        if missing or extra:
            raise RegistryError(
                f"config schedule.daytime_check_ins keys do not match registry daytime keys "
                f"(missing={missing}, extra={extra}).",
                "every timed daytime question needs exactly one configured time.",
                "map each registry daytime key to one HH:MM value and re-run.",
            )
        daytime_pairs = [(k, _check_time(raw_daytime[k], f"schedule.daytime_check_ins[{k}]"))
                         for k in expected_keys]
    elif isinstance(raw_daytime, list):
        if len(raw_daytime) != len(expected_keys):
            raise RegistryError(
                f"config schedule.daytime_check_ins must list exactly {len(expected_keys)} "
                f"HH:MM times, got {raw_daytime!r}.",
                "there is one configured check-in time per registry daytime question.",
                f"list {len(expected_keys)} times in order and re-run.",
            )
        daytime_pairs = []
        for idx, (entry, key) in enumerate(zip(raw_daytime, expected_keys)):
            if isinstance(entry, dict):
                entry_key = entry.get("key")
                if entry_key and entry_key != key:
                    raise RegistryError(
                        f"config schedule.daytime_check_ins[{idx}] key {entry_key!r} "
                        f"does not match registry order key {key!r}.",
                        "daytime schedule keys must align with registry daytime order.",
                        "fix the key or reorder the entries and re-run.",
                    )
                daytime_pairs.append(
                    (key, _check_time(entry.get("time"), f"schedule.daytime_check_ins[{idx}].time"))
                )
            else:
                daytime_pairs.append(
                    (key, _check_time(entry, f"schedule.daytime_check_ins[{idx}]"))
                )
    else:
        raise RegistryError(
            "config schedule.daytime_check_ins must be a list or key map.",
            "there is one configured check-in time per registry daytime question.",
            "add the daytime check-in times to config and re-run.",
        )

    morning_raw = schedule.get("morning_excavation")
    if morning_raw in (None, "first_thing"):
        morning = "first_thing"
        morning_label = f"first thing {tz_label}"
    else:
        morning = _check_time(morning_raw, "schedule.morning_excavation")
        morning_label = f"{morning} {tz_label}"

    night_before = _check_time(schedule.get("night_before"), "schedule.night_before")
    evening_after = _check_time(
        schedule.get("evening_synthesis_after"), "schedule.evening_synthesis_after"
    )

    phase_scheduled = {}
    for phase in registry["phases"]:
        pid = phase["phase"]
        if pid == "morning_excavation":
            phase_scheduled[pid] = morning_label
        elif pid == "daytime":
            phase_scheduled[pid] = f"timed {tz_label}, one at a time"
        elif pid == "night_before":
            phase_scheduled[pid] = (
                f"{night_before} {tz_label}, plan_date = tomorrow {tz_label}"
            )
        elif pid == "evening_synthesis":
            phase_scheduled[pid] = f"after {evening_after} {tz_label}"
        else:
            phase_scheduled[pid] = phase.get("scheduled", "")

    question_scheduled = {}
    daytime_by_key = {}
    for key, hhmm in daytime_pairs:
        daytime_by_key[key] = hhmm
        question_scheduled[key] = f"{hhmm} {tz_label}"

    return {
        "timezone": tz_name,
        "timezone_label": tz_label,
        "morning_excavation": morning,
        "daytime_check_ins": [hhmm for _, hhmm in daytime_pairs],
        "daytime_by_key": daytime_by_key,
        "night_before": night_before,
        "evening_synthesis_after": evening_after,
        "phase_scheduled": phase_scheduled,
        "question_scheduled": question_scheduled,
    }


def phases_with_schedule(registry, schedule):
    """Return registry phases with derived schedule labels attached for output."""
    phases = copy.deepcopy(registry["phases"])
    for phase in phases:
        pid = phase["phase"]
        phase["scheduled"] = schedule["phase_scheduled"].get(pid, "")
        for q in phase["questions"]:
            q["scheduled"] = schedule["question_scheduled"].get(q["key"])
    return phases


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        registry = load_registry(BASE_DIR)
        config, config_path = load_config(BASE_DIR)
        schedule = schedule_config(config, registry)
    except RegistryError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 1
    ok, derived, approved, mismatches = verify_approved_totals(registry)
    output = {
        "registry": str(BASE_DIR / REGISTRY_FILENAME),
        "config": str(config_path),
        "timezone": schedule["timezone"],
        "derived_counts": derived,
        "approved_totals": approved,
        "approved_totals_match": ok,
        "mismatches": mismatches,
    }
    print(json.dumps(output, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
