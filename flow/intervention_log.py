#!/usr/bin/env python3
"""NAME
  flow/intervention_log.py: the record of which help was offered and what followed.

PURPOSE
  What this is: the one writer and reader for validated help events, kept in
  the local store beside the answers files.
  Why it exists: what helped on a low day can be seen later without asking the
  person to remember.
  Benefits: one validated event per yes, counts by state, intervention, slot
  and outcome, and no undecided fields.

USAGE
  python3 flow/intervention_log.py [--answers-dir DIR] record --state S \\
    --intervention-id I --response R --outcome O --checkin-slot N \\
    [--confidence C] --confirmed yes
  python3 flow/intervention_log.py [--answers-dir DIR] summary
  Every command prints JSON. States and intervention ids come from
  ssot/config.example.json through ssot/loader.py.

RECOMMENDED NEXT STEP
  Run: python3 flow/intervention_log.py summary
"""
import argparse
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import capacity  # noqa: E402
import clock  # noqa: E402
import reply_obligations as ro  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from ssot.models import InterventionTelemetryEvent  # noqa: E402

EVENT_COLUMNS = (
    "event_id, timestamp, checkin_slot, detected_state, confidence_score, "
    "intervention_id, user_response, execution_outcome, capacity_mode_at_event"
)


class InterventionLogError(store.StoreError):
    """Fail-closed telemetry error naming what failed, why, and the one fix."""


def _now_dt(now=None):
    """Return an aware datetime in the configured timezone."""
    tz = ZoneInfo(loader.load_config().timezone)
    if now is None:
        return clock.now(tz).replace(microsecond=0)
    if isinstance(now, str):
        try:
            now = datetime.fromisoformat(now)
        except ValueError as exc:
            raise InterventionLogError(
                f"now {now!r} is not an ISO-8601 time.",
                "every event is stamped with a real local time.",
                "pass now as an ISO-8601 timestamp with an offset.",
            ) from exc
    if not isinstance(now, datetime):
        raise InterventionLogError(
            f"now {now!r} is not a time.",
            "every event is stamped with a real local time.",
            "pass now as an ISO-8601 timestamp with an offset.",
        )
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    return now.astimezone(tz)


def record(answers_dir, state, intervention_id, response, outcome,
           checkin_slot, confidence=None, confirmed=None, now=None):
    """Validate and save one help event after the person's yes."""
    if confirmed != "yes":
        raise InterventionLogError(
            "the help event was not confirmed.",
            "nothing is logged without the person's yes.",
            "ask the person, then pass --confirmed yes.",
        )
    config = loader.load_config()
    state_ids = [item.state_id for item in config.playbook.states]
    if state not in state_ids:
        raise InterventionLogError(
            f"unknown state id {state!r}.",
            "states come from the playbook.",
            f"use one of: {', '.join(state_ids)}.",
        )
    intervention_ids = [item.id for item in config.playbook.interventions]
    if intervention_id not in intervention_ids:
        raise InterventionLogError(
            f"unknown intervention id {intervention_id!r}.",
            "interventions come from the playbook.",
            f"use one of: {', '.join(intervention_ids)}.",
        )
    now_dt = _now_dt(now)
    mode = capacity.current(answers_dir, now=now_dt)
    try:
        event = InterventionTelemetryEvent(
            event_id=str(uuid.uuid4()),
            timestamp=now_dt.isoformat(),
            checkin_slot=checkin_slot,
            detected_state=state,
            confidence_score=confidence,
            intervention_id=intervention_id,
            user_response=response,
            execution_outcome=outcome,
            capacity_mode_at_event=mode,
        )
    except ValidationError as exc:
        detail = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']) or 'event'}: "
            f"{error['msg']}"
            for error in exc.errors()
        )
        raise InterventionLogError(
            f"the help event is not valid ({detail}).",
            "every field has one allowed type and range.",
            "fix the named field and pass --confirmed yes again.",
        ) from exc
    with store.connect(answers_dir) as conn, store.transaction(conn):
        conn.execute(
            f"INSERT INTO intervention_events ({EVENT_COLUMNS}) VALUES "
            "(:event_id, :timestamp, :checkin_slot, :detected_state, "
            ":confidence_score, :intervention_id, :user_response, "
            ":execution_outcome, :capacity_mode_at_event)",
            event.model_dump(),
        )
    return event


def summary(answers_dir):
    """Return counts by state, intervention, slot and outcome from SQL."""
    empty = {"by_state": {}, "by_intervention": {}, "by_slot": {},
             "by_outcome": {}}
    if not store.database_path(answers_dir).exists():
        return empty
    queries = {
        "by_state": (
            "SELECT detected_state AS name, COUNT(*) AS count "
            "FROM intervention_events GROUP BY detected_state "
            "ORDER BY detected_state"
        ),
        "by_intervention": (
            "SELECT intervention_id AS name, COUNT(*) AS count "
            "FROM intervention_events GROUP BY intervention_id "
            "ORDER BY intervention_id"
        ),
        "by_slot": (
            "SELECT checkin_slot AS name, COUNT(*) AS count "
            "FROM intervention_events GROUP BY checkin_slot "
            "ORDER BY checkin_slot"
        ),
        "by_outcome": (
            "SELECT execution_outcome AS name, COUNT(*) AS count "
            "FROM intervention_events GROUP BY execution_outcome "
            "ORDER BY execution_outcome"
        ),
    }
    try:
        with store.read_only(answers_dir) as conn:
            return {
                key: {str(row["name"]): row["count"]
                      for row in conn.execute(sql)}
                for key, sql in queries.items()
            }
    except Exception:
        return empty


def main(argv=None) -> int:
    """Run one command and print its JSON."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers-dir", help="answers folder (default: configured)")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("record", help="save one confirmed help event")
    one.add_argument("--state", required=True)
    one.add_argument("--intervention-id", required=True)
    one.add_argument("--response", required=True)
    one.add_argument("--outcome", required=True)
    one.add_argument("--checkin-slot", required=True, type=int)
    one.add_argument("--confidence", type=float)
    one.add_argument("--confirmed", default="")
    commands.add_parser("summary", help="count events by state, intervention, slot and outcome")
    args = parser.parse_args(argv)
    try:
        folder = ro.resolve_answers_dir(args.answers_dir)
        if args.command == "record":
            event = record(
                folder,
                args.state,
                args.intervention_id,
                args.response,
                args.outcome,
                args.checkin_slot,
                confidence=args.confidence,
                confirmed=args.confirmed,
            )
            out = {
                "ok": True,
                "command": "record",
                "event": event.model_dump(),
                "next_step": "Run python3 flow/intervention_log.py summary to see what helped.",
            }
        else:
            out = {
                "ok": True,
                "command": "summary",
                **summary(folder),
                "next_step": "Read the counts to see which help is chosen most.",
            }
    except (InterventionLogError, store.StoreError, loader.SsotError,
            ro.ObligationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(
            f"REFUSED: the help log could not be used ({exc}). "
            "Why: the answers folder or store could not be read. "
            "Fix: check the answers folder and run python3 flow/intervention_log.py summary.",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(
            f"REFUSED: the help log could not be used ({exc}). "
            "Why: the store could not be read or written. "
            "Fix: check the answers folder and run python3 flow/intervention_log.py summary.",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
