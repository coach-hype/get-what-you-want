#!/usr/bin/env python3
"""NAME
  flow/capacity.py: the person's chosen capacity mode for the rest of the day.

PURPOSE
  What this is: the saved mode (FULL, LIGHT, MINIMUM or REST), the step-down
  offer rules, and the return to the default mode on a new day.
  Why it exists: on a low day the assistant talks less and waits longer, and
  the person chooses whether to step down.
  Benefits: the mode ends by itself at the next day, reads never create a
  database file, and every offer and cut-off comes from the SSOT.

USAGE
  python3 flow/capacity.py [--answers-dir DIR] current
  python3 flow/capacity.py [--answers-dir DIR] offer --state STATE_ID --confidence C
  python3 flow/capacity.py [--answers-dir DIR] set --mode MODE --confirmed yes [--reason R]
  Every command prints JSON. Defaults, offers and the step map come from
  ssot/config.example.json through ssot/loader.py.

RECOMMENDED NEXT STEP
  Run: python3 flow/capacity.py current
"""
import argparse
import json
import sys
from datetime import date as Date
from datetime import datetime, time as Time
from pathlib import Path
from typing import get_args
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import clock  # noqa: E402
import reply_obligations as ro  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402
from ssot.models import CapacityMode, CapacityStateRow  # noqa: E402

DEFAULT_REASON = "offer_accepted"
NEW_DAY_REASON = "new_day"


class CapacityError(store.StoreError):
    """Fail-closed capacity error naming what failed, why, and the one fix."""


def _timezone():
    return ZoneInfo(loader.load_config().timezone)


def _now_dt(now=None):
    """Return an aware datetime in the configured timezone."""
    tz = _timezone()
    if now is None:
        return clock.now(tz)
    if isinstance(now, str):
        try:
            now = datetime.fromisoformat(now)
        except ValueError as exc:
            raise CapacityError(
                f"now {now!r} is not an ISO-8601 time.",
                "the mode is kept for one local day.",
                "pass now as an ISO-8601 timestamp with an offset.",
            ) from exc
    if isinstance(now, Date) and not isinstance(now, datetime):
        now = datetime.combine(now, Time.min)
    if not isinstance(now, datetime):
        raise CapacityError(
            f"now {now!r} is not a time.",
            "the mode is kept for one local day.",
            "pass now as an ISO-8601 timestamp with an offset.",
        )
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    return now.astimezone(tz)


def _local_date(value, tz):
    """Return the local calendar date of a saved ISO-8601 time, or None."""
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed.astimezone(tz).date()


def _read_row(answers_dir):
    """Read the saved row without creating or writing the database."""
    if not store.database_path(answers_dir).exists():
        return None
    try:
        with store.read_only(answers_dir) as conn:
            row = conn.execute(
                "SELECT mode, updated_at, trigger_reason "
                "FROM capacity_state WHERE id = 1"
            ).fetchone()
    except Exception:
        return None
    if row is None:
        return None
    return CapacityStateRow(**dict(row))


def current(answers_dir, now=None):
    """Return the saved mode for today, or the SSOT default mode."""
    config = loader.load_config()
    default = config.capacity.default_mode
    row = _read_row(answers_dir)
    if row is None:
        return default
    now_dt = _now_dt(now)
    saved_date = _local_date(row.updated_at, _timezone())
    if saved_date is not None and saved_date < now_dt.date():
        return default
    return row.mode


def offer(answers_dir, state, confidence, now=None):
    """Return the offer text and target mode when one fits, else None."""
    config = loader.load_config()
    state_ids = [item.state_id for item in config.playbook.states]
    if state not in state_ids:
        raise CapacityError(
            f"unknown state id {state!r}.",
            "offers come from the playbook's states.",
            f"use one of: {', '.join(state_ids)}.",
        )
    if (isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not 0 <= confidence <= 1):
        raise CapacityError(
            f"confidence {confidence!r} is outside 0 to 1.",
            "a confidence is a fraction between zero and one.",
            "pass --confidence as a number from 0 to 1.",
        )
    cutoff = config.capacity.confidence_cutoff
    if confidence < cutoff:
        return None
    mode = current(answers_dir, now=now)
    for step in config.capacity.step_down:
        if step.state == state and step.from_mode == mode:
            text = config.capacity.offers[f"{state}.{step.to_mode}"]
            return {"offer": text, "mode": step.to_mode}
    return None


def set_mode(answers_dir, mode, confirmed, reason=DEFAULT_REASON, now=None):
    """Save the mode only after a yes; REST only for the person's own ask."""
    allowed = get_args(CapacityMode)
    if mode not in allowed:
        raise CapacityError(
            f"unknown capacity mode {mode!r}.",
            "a mode shortens the assistant's own talk and lengthens the wait.",
            f"use one of: {', '.join(allowed)}.",
        )
    if confirmed != "yes":
        raise CapacityError(
            "the capacity mode was not confirmed.",
            "the person always chooses the mode.",
            "ask the person, then pass --confirmed yes.",
        )
    config = loader.load_config()
    owner_mode = config.capacity.owner_only_mode
    if mode == owner_mode and reason != config.capacity.owner_reason:
        raise CapacityError(
            f"{mode} is set only when the person asks for rest.",
            "rest is the person's own choice, not a suggestion.",
            "set it only when the person asks for rest in their own words.",
        )
    if not isinstance(reason, str) or not reason.strip():
        raise CapacityError(
            "the reason for the mode change is empty.",
            "every saved mode names why it changed.",
            "pass a short --reason or leave the default.",
        )
    now_dt = _now_dt(now)
    row = CapacityStateRow(
        mode=mode,
        updated_at=now_dt.isoformat(),
        trigger_reason=reason,
    )
    with store.connect(answers_dir) as conn, store.transaction(conn):
        conn.execute(
            "INSERT INTO capacity_state (id, mode, updated_at, trigger_reason) "
            "VALUES (1, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET mode = excluded.mode, "
            "updated_at = excluded.updated_at, "
            "trigger_reason = excluded.trigger_reason",
            (row.mode, row.updated_at, row.trigger_reason),
        )
    return row


def start_of_day(answers_dir, now=None):
    """Return an earlier day's row to the default mode, with reason new_day."""
    if not store.database_path(answers_dir).exists():
        return False
    row = _read_row(answers_dir)
    if row is None:
        return False
    now_dt = _now_dt(now)
    saved_date = _local_date(row.updated_at, _timezone())
    if saved_date is None or saved_date >= now_dt.date():
        return False
    default = loader.load_config().capacity.default_mode
    set_mode(answers_dir, default, "yes", NEW_DAY_REASON, now=now_dt)
    return True


def main(argv=None) -> int:
    """Run one command and print its JSON."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers-dir", help="answers folder (default: configured)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("current", help="print the current capacity mode")
    one = commands.add_parser("offer", help="return a fitting step-down offer")
    one.add_argument("--state", required=True)
    one.add_argument("--confidence", required=True, type=float)
    one = commands.add_parser("set", help="save a confirmed capacity mode")
    one.add_argument("--mode", required=True)
    one.add_argument("--confirmed", default="")
    one.add_argument("--reason", default=DEFAULT_REASON)
    args = parser.parse_args(argv)
    try:
        folder = ro.resolve_answers_dir(args.answers_dir)
        if args.command == "current":
            out = {
                "ok": True,
                "command": "current",
                "mode": current(folder),
                "next_step": "Use this mode when choosing how much the assistant says.",
            }
        elif args.command == "offer":
            result = offer(folder, args.state, args.confidence)
            if result is None:
                out = {
                    "ok": True,
                    "command": "offer",
                    "offer": None,
                    "mode": None,
                    "next_step": "No step-down offer fits; keep the current mode.",
                }
            else:
                out = {
                    "ok": True,
                    "command": "offer",
                    "offer": result["offer"],
                    "mode": result["mode"],
                    "next_step": (
                        "Say the offer and wait for the person's yes, then run "
                        f"python3 flow/capacity.py set --mode {result['mode']} "
                        "--confirmed yes"
                    ),
                }
        else:
            row = set_mode(folder, args.mode, args.confirmed, args.reason)
            out = {
                "ok": True,
                "command": "set",
                "mode": row.mode,
                "updated_at": row.updated_at,
                "trigger_reason": row.trigger_reason,
                "next_step": "Run python3 flow/capacity.py current to confirm the saved mode.",
            }
    except (CapacityError, store.StoreError, loader.SsotError,
            ro.ObligationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(
            f"REFUSED: the capacity mode could not be used ({exc}). "
            "Why: the answers folder or store could not be read. "
            "Fix: check the answers folder and run python3 flow/capacity.py current.",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
