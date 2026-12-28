#!/usr/bin/env python3
"""Canonical registry and configuration loader for Get What You Want.

What this is: the shared helpers over the question registry
(ssot/registry.json) and runtime configuration (root config.json when present,
else ssot/config.example.json). ssot/loader.py opens and validates both files;
this module turns them into the plain dicts, schedule labels, and derived
question/slot counts the rest of the bundle uses.

Why it exists: question wording, ids, keys, slots, and order are registry
content; when questions happen and which timezone dates/timestamps use are
configuration content. Keeping them separate prevents timezone or check-in
time changes from drifting into question strings, and lets every tool derive
counts from one authority.

How to use:
  python3 flow/registry.py            print derived counts and verify them
                                 against the registry's approved totals
  from registry import load_registry, load_config, schedule_config
Next step: to change a value, edit the file in ssot/ and run python3 flow/registry.py.
Needs: Python 3 and requirements.txt.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (BASE_DIR / "flow", BASE_DIR):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
from ssot import loader  # noqa: E402

REGISTRY_FILENAME = loader.REGISTRY_FILE
CONFIG_ENV = loader.CONFIG_ENV
RegistryError = loader.SsotError


def load_registry(base_dir=None):
    """Load the validated question registry as plain JSON data."""
    return _plain(loader.load_registry(Path(base_dir) if base_dir else None))


def _plain(model):
    """Return a loaded SSOT model in the JSON shape callers already read."""
    return model.model_dump(mode="json", by_alias=True, exclude_unset=True)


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
    """Load the active configuration and say which file it came from.

    Precedence lives in ssot/loader.py: explicit config_path, then
    GET_WHAT_YOU_WANT_CONFIG, then root config.json, then the shipped example.
    Returns (config_dict, path).
    """
    root = Path(base_dir) if base_dir else None
    path = loader.config_path(config_path, root)
    return _plain(loader.load_config(path, root)), path


def _config_model(config):
    """Validate a configuration dict a caller already holds."""
    return loader.parse_config(json.dumps(config))


def timezone_name(config):
    """Return a validated IANA timezone name from configuration."""
    return _config_model(config).timezone


def timezone_label(config):
    """Short display label for schedule strings; falls back to the IANA name."""
    model = _config_model(config)
    return (model.timezone_label or "").strip() or model.timezone


def endpoint_silence_ms(config):
    """Return the base silence, in milliseconds, that ends a spoken turn."""
    return _config_model(config).endpointing.base_ms


def schedule_config(config, registry):
    """Validate config schedule content and derive schedule labels.

    Question content no longer carries scheduled strings. This returns the
    schedule times keyed to registry phases/questions plus the human labels
    used in --next/--status and answer headers.
    """
    model = _config_model(config)
    tz_name = model.timezone
    tz_label = timezone_label(config)
    schedule = model.schedule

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
            "restore the daytime phase in ssot/registry.json and re-run.",
        )
    expected_keys = [q["key"] for q in daytime_questions]

    raw_daytime = schedule.daytime_check_ins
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
        daytime_pairs = [(key, raw_daytime[key]) for key in expected_keys]
    else:
        if len(raw_daytime) != len(expected_keys):
            raise RegistryError(
                f"config schedule.daytime_check_ins must list exactly {len(expected_keys)} "
                f"HH:MM times, got {len(raw_daytime)}.",
                "there is one configured check-in time per registry daytime question.",
                f"list {len(expected_keys)} times in order and re-run.",
            )
        daytime_pairs = []
        for idx, (entry, key) in enumerate(zip(raw_daytime, expected_keys)):
            entry_key = getattr(entry, "key", None)
            if entry_key and entry_key != key:
                raise RegistryError(
                    f"config schedule.daytime_check_ins[{idx}] key {entry_key!r} "
                    f"does not match registry order key {key!r}.",
                    "daytime schedule keys must align with registry daytime order.",
                    "fix the key or reorder the entries and re-run.",
                )
            daytime_pairs.append((key, getattr(entry, "time", entry)))

    morning = schedule.morning_excavation or "first_thing"
    if morning == "first_thing":
        morning_label = f"first thing {tz_label}"
    else:
        morning_label = f"{morning} {tz_label}"
    night_before = schedule.night_before
    evening_after = schedule.evening_synthesis_after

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
        "registry": str(loader.ssot_paths()[loader.REGISTRY_FILE]),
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
