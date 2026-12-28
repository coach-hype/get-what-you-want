#!/usr/bin/env python3
"""Deterministic baseline metrics for the Get What You Want dialogue flow.

What this is: extracts ordered synthetic dialogue events from answers-file
fixtures, then computes the baseline turn and dead-air metrics defined in
baseline/README.md.

Why it exists: the dialogue remediation build needs a reproducible "before"
measurement. These metrics describe the current flow (answers-file format and
questions.json schedule) and must not change when dialogue behavior changes.

Safety: this tool reads only ssot/registry.json (the wording/order SSOT) and the
frozen baseline schedule snapshot (historical fixture labels, independent of
personal runtime config) plus the fixture paths explicitly passed on the
command line. It never reads the live
answers directory, never consults GET_WHAT_YOU_WANT_ANSWERS_DIR, and never
imports flow_runner.py. All committed fixtures are synthetic.

How to use:
  python3 baseline/measure.py
  python3 baseline/measure.py --fixtures baseline/fixtures --check baseline/expected/baseline-metrics.json
  python3 baseline/measure.py --fixtures baseline/fixtures --output baseline/expected/baseline-metrics.json
Portable: Python 3 + requirements.txt.
One next step: run `bash scripts/check-baseline.sh`.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
for _folder in (REPO_ROOT / "flow", REPO_ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import registry as registry_mod  # noqa: E402

BASELINE_SCHEDULE_PATH = HERE / "schedule-baseline.json"
DEFAULT_FIXTURES = HERE / "fixtures"
DEFAULT_EXPECTED = HERE / "expected" / "baseline-metrics.json"

SCHEMA_VERSION = "1.0.0"
TURN_METRICS_VERSION = "1.0.0"
DEAD_AIR_METRICS_VERSION = "1.0.0"

EVENT_FIELDS = [
    "fixture",
    "event_index",
    "date",
    "phase",
    "question_id",
    "question_key",
    "event_type",
    "slot",
    "scheduled",
    "scheduled_et",
    "actual_et",
    "late",
    "skipped",
]

DATE_HEADER_RE = re.compile(r"^# Answers (\d{4}-\d{2}-\d{2})\s*$")
LOG_HEADER_RE = re.compile(r"^### (\S+) (\S+) — (.+)$")
LOG_REST_RE = re.compile(r"^scheduled (.*), actual (.+?)(?:\s+\(late\))?$")
PARTIAL_HEADER_RE = re.compile(
    r"^#### partial (\S+) (\S+) slot=(\S+) — actual (.+?)(?:\s+\(late\))?$"
)
NUDGE_HEADER_RE = re.compile(r"^#### nudge (\S+) — (.+?)(?:\s+\(late\))?$")
CLOCK_RE = re.compile(r"(?<!\d)([01]\d|2[0-3]):([0-5]\d)(?!\d)")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
LEGACY_ZONE_TOKEN_RE = re.compile(r"^[A-Za-z]{2,6}\.?$")


def load_question_index():
    """Build question/phase lookup from registry + frozen baseline schedule.

    The baseline is a historical measurement; it intentionally does not read
    live config so personal timezone or check-in-time changes cannot alter
    committed fixture metrics.
    """
    registry = registry_mod.load_registry(REPO_ROOT)
    schedule = json.loads(BASELINE_SCHEDULE_PATH.read_text(encoding="utf-8"))
    data = {"phases": registry_mod.phases_with_schedule(registry, schedule)}
    by_key = {}
    for phase in data["phases"]:
        for q in phase["questions"]:
            by_key[q["key"]] = {
                "id": q["id"],
                "key": q["key"],
                "phase": phase["phase"],
                "scheduled": q.get("scheduled") or phase.get("scheduled", ""),
            }
    legacy_ids = {
        f"Q{i + 1}": q["id"]
        for i, q in enumerate(data["phases"][0]["questions"])
    }
    return by_key, legacy_ids


QUESTION_BY_KEY, LEGACY_IDS = load_question_index()


def parse_actual_clock(text, label, source, lineno):
    """Extract HH:MM from a legacy HH:MM header or a new ISO timestamp header."""
    value = (text or "").strip()
    if value.endswith("(late)"):
        value = value[:-6].strip()
    parts = value.split()
    if not parts:
        raise ValueError(f"{source}:{lineno}: missing {label}")
    if TIME_RE.match(parts[0]) and len(parts) in (1, 2):
        if len(parts) == 2 and not LEGACY_ZONE_TOKEN_RE.match(parts[1]):
            raise ValueError(
                f"{source}:{lineno}: malformed {label} zone marker {parts[1]!r}"
            )
        return validate_time(parts[0], label, source, lineno)
    try:
        parsed = datetime.fromisoformat(parts[0])
    except ValueError:
        raise ValueError(
            f"{source}:{lineno}: {label} must be HH:MM or ISO-8601 timestamp, got {value!r}"
        )
    return validate_time(parsed.strftime("%H:%M"), label, source, lineno)


def scheduled_clock(scheduled_text):
    """Schedule anchor HH:MM from a questions.json schedule label, or None."""
    match = CLOCK_RE.search(scheduled_text or "")
    return match.group(0) if match else None


def validate_time(value, label, source, lineno):
    if not TIME_RE.match(value or ""):
        raise ValueError(
            f"{source}:{lineno}: {label} must be HH:MM 24h, got {value!r}"
        )
    return value


def resolve_question(question_id, key, source, lineno):
    info = QUESTION_BY_KEY.get(key)
    if not info:
        raise ValueError(f"{source}:{lineno}: unknown question key {key!r}")
    real_id = LEGACY_IDS.get(question_id, question_id)
    if real_id != info["id"]:
        raise ValueError(
            f"{source}:{lineno}: header id/key mismatch: {question_id} with "
            f"{key!r} (expected {info['id']})"
        )
    return info


def extract_events(text, source_name):
    """Parse one synthetic answers fixture into ordered event dicts."""
    date = None
    events = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if date is None and line.startswith("# "):
            match = DATE_HEADER_RE.match(line)
            if not match:
                raise ValueError(
                    f"{source_name}:{lineno}: invalid answers date header {line!r}"
                )
            raw_date = match.group(1)
            try:
                datetime.strptime(raw_date, "%Y-%m-%d")
            except ValueError:
                raise ValueError(
                    f"{source_name}:{lineno}: invalid calendar date {raw_date!r}"
                )
            date = raw_date
            continue

        if date is None and line.startswith(("### ", "#### ")):
            raise ValueError(
                f"{source_name}:{lineno}: event before '# Answers YYYY-MM-DD' header"
            )

        if line.startswith("#### partial "):
            match = PARTIAL_HEADER_RE.match(line)
            if not match:
                raise ValueError(
                    f"{source_name}:{lineno}: malformed partial header {line!r}"
                )
            qid, key, slot = match.group(1), match.group(2), match.group(3)
            late = line.rstrip().endswith("(late)")
            actual_text = line.split(" — actual ", 1)[1]
            if late:
                actual_text = actual_text[:-6].strip()
            actual = parse_actual_clock(
                actual_text, "actual time", source_name, lineno
            )
            info = resolve_question(qid, key, source_name, lineno)
            events.append(
                _event(
                    events, source_name, date, info, "partial", slot,
                    actual, late, False,
                )
            )
            continue

        if line.startswith("#### nudge "):
            match = NUDGE_HEADER_RE.match(line)
            if not match:
                raise ValueError(
                    f"{source_name}:{lineno}: malformed nudge header {line!r}"
                )
            key = match.group(1)
            actual = parse_actual_clock(
                match.group(2), "nudge time", source_name, lineno
            )
            info = QUESTION_BY_KEY.get(key)
            if not info:
                raise ValueError(
                    f"{source_name}:{lineno}: nudge for unknown question key {key!r}"
                )
            info = resolve_question(info["id"], key, source_name, lineno)
            events.append(
                _event(
                    events, source_name, date, info, "nudge", None,
                    actual, False, False,
                )
            )
            continue

        if line.startswith("### "):
            match = LOG_HEADER_RE.match(line)
            if not match:
                raise ValueError(
                    f"{source_name}:{lineno}: malformed answer header {line!r}"
                )
            qid, key, rest = match.group(1), match.group(2), match.group(3)
            info = resolve_question(qid, key, source_name, lineno)
            if rest.lower().startswith("skipped"):
                events.append(
                    _event(
                        events, source_name, date, info, "skip", None,
                        None, False, True,
                    )
                )
                continue
            rest_match = LOG_REST_RE.match(rest)
            if not rest_match:
                raise ValueError(
                    f"{source_name}:{lineno}: malformed answer header tail {rest!r}"
                )
            late = rest.rstrip().endswith("(late)")
            actual_text = rest_match.group(2)
            if actual_text.endswith("(late)"):
                actual_text = actual_text[:-6].strip()
            actual = parse_actual_clock(
                actual_text, "actual time", source_name, lineno
            )
            events.append(
                _event(
                    events, source_name, date, info, "log", None,
                    actual, late, False,
                )
            )
            continue

    if date is None:
        raise ValueError(f"{source_name}: missing '# Answers YYYY-MM-DD' header")
    if not events:
        raise ValueError(f"{source_name}: no dialogue events found")
    return date, events


def _event(events, source_name, date, info, event_type, slot, actual, late, skipped):
    return {
        "fixture": source_name,
        "event_index": len(events) + 1,
        "date": date,
        "phase": info["phase"],
        "question_id": info["id"],
        "question_key": info["key"],
        "event_type": event_type,
        "slot": slot,
        "scheduled": info["scheduled"],
        "scheduled_et": scheduled_clock(info["scheduled"]),
        "actual_et": actual,
        "late": bool(late),
        "skipped": bool(skipped),
    }


def _minutes(hhmm):
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def _ratio(numerator, denominator):
    if not denominator:
        return None
    return round(numerator / denominator, 4)


def _max_or_none(values):
    return max(values) if values else None


def compute_metrics(events):
    """Compute documented turn and dead-air metrics for one fixture."""
    by_question = {}
    for event in events:
        by_question.setdefault(event["question_key"], []).append(event)

    event_counts = {"partial": 0, "log": 0, "skip": 0, "nudge": 0}
    turns_by_question = {}
    for key in sorted(by_question):
        counts = {"partial": 0, "log": 0, "skip": 0, "nudge": 0}
        for event in by_question[key]:
            counts[event["event_type"]] += 1
            event_counts[event["event_type"]] += 1
        turns_by_question[key] = {
            "partial": counts["partial"],
            "log": counts["log"],
            "skip": counts["skip"],
            "nudge": counts["nudge"],
            "total": sum(counts.values()),
            "answer_turns": counts["partial"] + counts["log"],
        }

    completed_keys = sorted(
        key for key in by_question
        if any(e["event_type"] == "log" for e in by_question[key])
    )
    skipped_only_keys = sorted(
        key for key in by_question
        if any(e["event_type"] == "skip" for e in by_question[key])
        and key not in completed_keys
    )
    answer_turns_completed = sum(
        turns_by_question[key]["answer_turns"] for key in completed_keys
    )
    events_completed = sum(
        turns_by_question[key]["total"] for key in completed_keys
    )
    answer_turns_values = [
        turns_by_question[key]["answer_turns"] for key in completed_keys
    ]
    events_values = [turns_by_question[key]["total"] for key in completed_keys]

    turns = {
        "total_events": len(events),
        "partial_events": event_counts["partial"],
        "log_events": event_counts["log"],
        "skip_events": event_counts["skip"],
        "nudge_events": event_counts["nudge"],
        "answer_events": event_counts["partial"] + event_counts["log"],
        "touched_questions": len(by_question),
        "completed_questions": len(completed_keys),
        "skipped_only_questions": len(skipped_only_keys),
        "completed_question_keys": completed_keys,
        "skipped_only_question_keys": skipped_only_keys,
        "answer_turns_on_completed_questions": answer_turns_completed,
        "events_on_completed_questions": events_completed,
        "answer_turns_mean_per_completed_question": _ratio(
            answer_turns_completed, len(completed_keys)
        ),
        "answer_turns_max_per_completed_question": _max_or_none(
            answer_turns_values
        ),
        "events_mean_per_completed_question": _ratio(
            events_completed, len(completed_keys)
        ),
        "events_max_per_completed_question": _max_or_none(events_values),
        "turns_by_question": turns_by_question,
    }

    timed_keys = sorted(
        key for key in by_question
        if any(e["scheduled_et"] is not None for e in by_question[key])
    )
    delays = {}
    unanswered = []
    late_keys = []
    for key in timed_keys:
        logs = [e for e in by_question[key] if e["event_type"] == "log"]
        if len(logs) > 1:
            raise ValueError(f"duplicate log events for {key}; baseline needs one")
        if not logs:
            delays[key] = None
            unanswered.append(key)
            continue
        scheduled = logs[0]["scheduled_et"]
        actual = logs[0]["actual_et"]
        delay = max(0, _minutes(actual) - _minutes(scheduled))
        delays[key] = delay
        if delay > 0:
            late_keys.append(key)

    answered_delays = [
        delay for delay in delays.values() if delay is not None
    ]
    nudge_delays = {}
    for key in sorted(by_question):
        nudges = [e for e in by_question[key] if e["event_type"] == "nudge"]
        logs = [e for e in by_question[key] if e["event_type"] == "log"]
        if nudges and logs:
            nudge_time = nudges[0]["actual_et"]
            log_time = logs[0]["actual_et"]
            if nudge_time and log_time:
                nudge_delays[key] = max(
                    0, _minutes(log_time) - _minutes(nudge_time)
                )
    nudge_values = [nudge_delays[key] for key in sorted(nudge_delays)]

    dead_air = {
        "timed_questions_touched": len(timed_keys),
        "timed_questions_answered": len(answered_delays),
        "timed_questions_unanswered": len(unanswered),
        "unanswered_timed_question_keys": sorted(unanswered),
        "late_timed_answers": len(late_keys),
        "late_timed_question_keys": sorted(late_keys),
        "on_time_timed_answers": len(answered_delays) - len(late_keys),
        "dead_air_minutes_total": sum(answered_delays),
        "dead_air_minutes_mean": _ratio(
            sum(answered_delays), len(answered_delays)
        ),
        "dead_air_minutes_max": _max_or_none(answered_delays),
        "dead_air_minutes_by_question": {
            key: delays[key] for key in sorted(delays)
        },
        "nudge_to_log_minutes_total": sum(nudge_values),
        "nudge_to_log_minutes_mean": _ratio(
            sum(nudge_values), len(nudge_values)
        ),
        "nudge_to_log_minutes_max": _max_or_none(nudge_values),
        "nudge_to_log_minutes_by_question": {
            key: nudge_delays[key] for key in sorted(nudge_delays)
        },
    }
    return {"turns": turns, "dead_air": dead_air}


def aggregate_metrics(per_fixture):
    """Aggregate per-fixture metrics without path-dependent inputs."""
    turns_list = [m["turns"] for m in per_fixture]
    air_list = [m["dead_air"] for m in per_fixture]

    completed = sum(t["completed_questions"] for t in turns_list)
    answer_turns_completed = sum(
        t["answer_turns_on_completed_questions"] for t in turns_list
    )
    events_completed = sum(t["events_on_completed_questions"] for t in turns_list)
    answer_maxima = [
        t["answer_turns_max_per_completed_question"] for t in turns_list
        if t["answer_turns_max_per_completed_question"] is not None
    ]
    events_maxima = [
        t["events_max_per_completed_question"] for t in turns_list
        if t["events_max_per_completed_question"] is not None
    ]

    answered = sum(a["timed_questions_answered"] for a in air_list)
    dead_total = sum(a["dead_air_minutes_total"] for a in air_list)
    nudge_total = sum(a["nudge_to_log_minutes_total"] for a in air_list)
    nudge_pairs = sum(len(a["nudge_to_log_minutes_by_question"]) for a in air_list)
    dead_maxima = [
        a["dead_air_minutes_max"] for a in air_list
        if a["dead_air_minutes_max"] is not None
    ]
    nudge_maxima = [
        a["nudge_to_log_minutes_max"] for a in air_list
        if a["nudge_to_log_minutes_max"] is not None
    ]

    turns = {
        "total_events": sum(t["total_events"] for t in turns_list),
        "partial_events": sum(t["partial_events"] for t in turns_list),
        "log_events": sum(t["log_events"] for t in turns_list),
        "skip_events": sum(t["skip_events"] for t in turns_list),
        "nudge_events": sum(t["nudge_events"] for t in turns_list),
        "answer_events": sum(t["answer_events"] for t in turns_list),
        "touched_questions": sum(t["touched_questions"] for t in turns_list),
        "completed_questions": completed,
        "skipped_only_questions": sum(
            t["skipped_only_questions"] for t in turns_list
        ),
        "answer_turns_on_completed_questions": answer_turns_completed,
        "events_on_completed_questions": events_completed,
        "answer_turns_mean_per_completed_question": _ratio(
            answer_turns_completed, completed
        ),
        "answer_turns_max_per_completed_question": _max_or_none(answer_maxima),
        "events_mean_per_completed_question": _ratio(
            events_completed, completed
        ),
        "events_max_per_completed_question": _max_or_none(events_maxima),
    }
    dead_air = {
        "timed_questions_touched": sum(
            a["timed_questions_touched"] for a in air_list
        ),
        "timed_questions_answered": answered,
        "timed_questions_unanswered": sum(
            a["timed_questions_unanswered"] for a in air_list
        ),
        "late_timed_answers": sum(a["late_timed_answers"] for a in air_list),
        "on_time_timed_answers": sum(a["on_time_timed_answers"] for a in air_list),
        "dead_air_minutes_total": dead_total,
        "dead_air_minutes_mean": _ratio(dead_total, answered),
        "dead_air_minutes_max": _max_or_none(dead_maxima),
        "nudge_to_log_minutes_total": nudge_total,
        "nudge_to_log_minutes_mean": _ratio(nudge_total, nudge_pairs),
        "nudge_to_log_minutes_max": _max_or_none(nudge_maxima),
    }
    return {
        "fixture_count": len(per_fixture),
        "turns": turns,
        "dead_air": dead_air,
    }


def resolve_fixtures(args):
    paths = []
    for raw in args or [str(DEFAULT_FIXTURES)]:
        path = Path(raw)
        if path.is_dir():
            found = sorted(path.glob("*.md"))
            if not found:
                raise ValueError(f"no fixture .md files in directory {path}")
            paths.extend(found)
        elif path.is_file():
            paths.append(path)
        else:
            raise ValueError(f"fixture path not found: {path}")
    if not paths:
        raise ValueError("no fixture files resolved")
    names = [p.name for p in paths]
    if len(set(names)) != len(names):
        raise ValueError("fixture file basenames must be unique")
    return paths


def build_report(fixture_paths):
    """Build the deterministic report for explicit fixture paths only."""
    fixtures = []
    for path in fixture_paths:
        text = path.read_text(encoding="utf-8")
        date, events = extract_events(text, path.name)
        fixtures.append(
            {
                "name": path.name,
                "date": date,
                "events": events,
                "metrics": compute_metrics(events),
            }
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "turn_metrics_version": TURN_METRICS_VERSION,
        "dead_air_metrics_version": DEAD_AIR_METRICS_VERSION,
        "event_fields": EVENT_FIELDS,
        "fixtures": fixtures,
        "aggregate": aggregate_metrics(
            [fixture["metrics"] for fixture in fixtures]
        ),
    }


def canonical_json(report):
    return json.dumps(report, indent=2, sort_keys=True) + "\n"


def check_against(report, expected_path):
    expected_text = Path(expected_path).read_text(encoding="utf-8")
    actual_text = canonical_json(report)
    if actual_text == expected_text:
        return True, None
    diff = "".join(
        difflib.unified_diff(
            expected_text.splitlines(keepends=True),
            actual_text.splitlines(keepends=True),
            fromfile=str(expected_path),
            tofile="measured",
        )
    )
    return False, diff


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--fixtures",
        nargs="+",
        help="fixture files or directories (default: baseline/fixtures)",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--output",
        help="write canonical report JSON to this path",
    )
    group.add_argument(
        "--check",
        help="compare canonical report JSON with this expected snapshot",
    )
    args = parser.parse_args(argv)

    try:
        paths = resolve_fixtures(args.fixtures)
        report = build_report(paths)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    text = canonical_json(report)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")
        print(f"wrote {out_path} ({len(text.encode('utf-8'))} bytes)")
        return 0

    if args.check:
        ok, diff = check_against(report, args.check)
        if not ok:
            print(diff, file=sys.stderr, end="")
            print(
                "FAIL: baseline metrics do not reproduce the committed snapshot",
                file=sys.stderr,
            )
            return 1
        print(
            "PASS: baseline metrics reproduce "
            f"{args.check} exactly across {len(paths)} synthetic fixture(s)"
        )
        print(json.dumps(report["aggregate"], indent=2, sort_keys=True))
        return 0

    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
