#!/usr/bin/env python3
"""NAME
  flow/micro_sequence.py: one tiny step at a time from a stuck moment or stalled item.

PURPOSE
  What this is: the deterministic trigger check, plan validator, single-step
  speaker, and honest-start win for micro-sequencing.
  Why it exists: a stalled item or a stuck moment calls for one small offer
  and one physical step, not a reminder or a whole plan.
  Benefits: one offer at an existing check-in, a plan the host model proposes
  and code checks, one spoken step, and a full win for starting.
  No model calls happen here; every spoken line and limit comes from the SSOT.

USAGE
  python3 flow/micro_sequence.py [--answers-dir DIR] evaluate --date D --question-key K
      [--text-file FILE] [--latency-ms N]
      [--dictation-seconds A --expected-seconds B] [--quadrant Q] [--item-id ID]
  python3 flow/micro_sequence.py [--answers-dir DIR] respond --date D --question-key K --decision yes|no
  python3 flow/micro_sequence.py [--answers-dir DIR] plan --goal TEXT --steps-file FILE [--item-id ID] --confirmed yes
  python3 flow/micro_sequence.py [--answers-dir DIR] next --plan-id P
  python3 flow/micro_sequence.py [--answers-dir DIR] done --plan-id P
  Every command prints one JSON object with ok, command, its data, and
  next_step.

RECOMMENDED NEXT STEP
  Run: python3 flow/micro_sequence.py evaluate --date DATE --question-key KEY
"""
import argparse
import json
import re
import sys
from datetime import date as Date
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import capacity  # noqa: E402
import clock  # noqa: E402
import commitment_ledger  # noqa: E402
import playbook  # noqa: E402
import reply_obligations as ro  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402


class MicroSequenceError(store.StoreError):
    """Fail-closed micro sequence error naming what failed, why, and one fix."""


def _check_date(date):
    try:
        valid = Date.fromisoformat(date).isoformat() == date
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise MicroSequenceError(
            f"date {date!r} is not YYYY-MM-DD.",
            "a check-in date is a calendar date.",
            "pass --date as YYYY-MM-DD.",
        )
    return date


def _now_dt(now=None):
    tz = ZoneInfo(loader.load_config().timezone)
    if now is None:
        return clock.now(tz).replace(microsecond=0)
    if isinstance(now, str):
        try:
            now = datetime.fromisoformat(now)
        except ValueError as exc:
            raise MicroSequenceError(
                f"now {now!r} is not an ISO-8601 time.",
                "saved times carry an offset.",
                "pass now as an ISO-8601 timestamp with an offset.",
            ) from exc
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    return now


def _plain(text):
    """Lower-case text with straight quotes and one space between words."""
    return playbook.crisis.plain(str(text))


def _phase_say(micro):
    return f"{micro.phase_lines.intercept} {micro.phase_lines.shrink}"


def _intercept_result(state, micro):
    """Return the deterministic policy result for one emotion intercept state."""
    result = {
        "ok": True,
        "command": "evaluate",
        "state_id": state.state_id,
        "state_name": state.state_name,
        "playbook_state_id": state.playbook_state_id,
        "capacity_modes": list(state.capacity_modes),
        "prompt_style": state.prompt_style,
        "suppress_prompts_hours": state.suppress_prompts_hours,
        "zero_debt": state.zero_debt,
        "optional_cyclic_sigh": state.optional_cyclic_sigh,
        "vent_vault": state.vent_vault,
        "clean_slate_hours": state.clean_slate_hours,
        "productivity_coaching": state.productivity_coaching,
        "intervention_id": state.intervention_id,
        "first_move_minutes": state.first_move_minutes,
    }
    if state.prompt_style == "micro_step":
        minutes = state.first_move_minutes or micro.min_step_minutes
        result["trigger"] = "verbal_cue"
        result["say"] = _phase_say(micro)
        result["intervention_id"] = micro.intervention_id
        result["next_step"] = (
            "Say these lines and ask for one "
            f"{minutes}-minute physical first step.")
    else:
        result["trigger"] = "playbook_state"
        result["next_step"] = (
            "Run python3 flow/playbook.py block --state "
            f"{state.playbook_state_id} --text-file FILE and make one offer "
            "from it.")
        if state.prompt_style == "suppressed":
            result["next_step"] += (
                " Ask nothing else in this chat unless they do. The next "
                "scheduled check-in still comes, so do not promise silence.")
    return result


def _emotion_intercept(config, text):
    """Return the first intercepted state whose cue pattern matches text."""
    cleaned = _plain(text)
    for state in config.emotion_intercept.states:
        if any(re.search(pattern, cleaned, re.IGNORECASE)
               for pattern in state.patterns):
            return state
    return None


def _known_item(answers_dir, item_id):
    for item in commitment_ledger.list_items(answers_dir)["items"]:
        if item["id"] == item_id:
            return item
    raise MicroSequenceError(
        f"no commitment item with id {item_id!r}.",
        "item ids come from the ledger.",
        "run python3 flow/commitment_ledger.py list to see item ids.",
    )


def evaluate(answers_dir, date, question_key, *, text=None, latency_ms=None,
             dictation_seconds=None, expected_seconds=None, quadrant=None,
             item_id=None, now=None):
    """Check the triggers in order and return the first one that fires."""
    _check_date(date)
    if not isinstance(question_key, str) or not question_key.strip():
        raise MicroSequenceError(
            "the question key is empty.",
            "an offer belongs to one check-in question.",
            "pass --question-key with the check-in key.",
        )
    config = loader.load_config()
    micro = config.micro_sequence
    book = config.playbook
    if text and playbook.has_crisis_phrase(text):
        return {
            "ok": True,
            "command": "evaluate",
            "kind": "crisis",
            "say": book.crisis_protocol,
            "next_step": ("Give this reply now and stop coaching until the "
                          "person is safe."),
        }
    now_dt = _now_dt(now)
    now_iso = now_dt.isoformat()

    stalled = commitment_ledger.stalled(answers_dir, now=now_dt)
    if stalled["items"]:
        with store.connect(answers_dir) as conn:
            offered = conn.execute(
                "SELECT id FROM micro_offers WHERE date = ? AND question_key = ?",
                (date, question_key),
            ).fetchone()
        if offered is None:
            item = stalled["items"][0]
            with store.connect(answers_dir) as conn, store.transaction(conn):
                conn.execute(
                    "INSERT INTO micro_offers "
                    "(item_id, date, question_key, response, offered_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (item["id"], date, question_key, "waiting", now_iso),
                )
            return {
                "ok": True,
                "command": "evaluate",
                "trigger": "dropped_commitment",
                "say": micro.offer_line.replace("{item}", item["text"]),
                "intervention_id": micro.intervention_id,
                "item_id": item["id"],
                "next_step": ("Make this one offer and wait for the person's "
                              "yes or no."),
            }

    if text:
        cleaned = _plain(text)
        intercepted = _emotion_intercept(config, text)
        if intercepted is not None:
            return _intercept_result(intercepted, micro)
        for cue in micro.playbook_cues:
            if any(re.search(p, cleaned, re.IGNORECASE) for p in cue.patterns):
                return {
                    "ok": True,
                    "command": "evaluate",
                    "trigger": "playbook_state",
                    "state_id": cue.state_id,
                    "next_step": ("Run python3 flow/playbook.py block --state "
                                  f"{cue.state_id} --text-file FILE and make "
                                  "one offer from it."),
                }
        for pattern in micro.trigger_patterns:
            if re.search(pattern, cleaned, re.IGNORECASE):
                return {
                    "ok": True,
                    "command": "evaluate",
                    "trigger": "verbal_cue",
                    "say": _phase_say(micro),
                    "intervention_id": micro.intervention_id,
                    "next_step": ("Say these lines and ask for one small "
                                  "physical first step."),
                }

    if latency_ms is not None and float(latency_ms) > micro.latency_trigger_ms:
        return {
            "ok": True,
            "command": "evaluate",
            "trigger": "latency",
            "say": _phase_say(micro),
            "intervention_id": micro.intervention_id,
            "next_step": ("Say these lines and ask for one small physical "
                          "first step."),
        }

    if dictation_seconds is not None or expected_seconds is not None:
        if dictation_seconds is None or expected_seconds is None:
            raise MicroSequenceError(
                "the stall ratio needs both --dictation-seconds and "
                "--expected-seconds.",
                "a ratio compares two measured spans.",
                "pass both --dictation-seconds and --expected-seconds.",
            )
        if float(expected_seconds) <= 0:
            raise MicroSequenceError(
                f"expected seconds {expected_seconds!r} is not positive.",
                "a ratio compares against a positive baseline.",
                "pass --expected-seconds above zero.",
            )
        if (float(dictation_seconds) / float(expected_seconds)
                >= micro.stall_ratio_trigger):
            return {
                "ok": True,
                "command": "evaluate",
                "trigger": "stall_ratio",
                "say": _phase_say(micro),
                "intervention_id": micro.intervention_id,
                "next_step": ("Say these lines and ask for one small physical "
                              "first step."),
            }

    quadrant_value = micro.no_quadrant if quadrant is None else quadrant
    mode = capacity.current(answers_dir, now=now_dt)
    quadrant_fits = (quadrant_value == micro.no_quadrant
                     or quadrant_value in micro.high_demand_quadrants)
    if mode in micro.low_capacity_modes and item_id and quadrant_fits:
        item = _known_item(answers_dir, item_id)
        return {
            "ok": True,
            "command": "evaluate",
            "trigger": "low_capacity",
            "say": micro.offer_line.replace("{item}", item["text"]),
            "intervention_id": micro.intervention_id,
            "item_id": item["id"],
            "next_step": ("Make this one offer and wait for the person's yes "
                          "or no."),
        }

    return {
        "ok": True,
        "command": "evaluate",
        "trigger": None,
        "next_step": "Say nothing extra; carry on with the check-in.",
    }


def respond(answers_dir, date, question_key, decision, now=None):
    """Record a yes or no to one check-in's offer and return one line."""
    _check_date(date)
    if decision not in ("yes", "no"):
        raise MicroSequenceError(
            f"decision {decision!r} is not yes or no.",
            "a reply is a clear yes or a clear no.",
            "pass --decision yes or --decision no.",
        )
    config = loader.load_config()
    offer = None
    with store.connect(answers_dir) as conn, store.transaction(conn):
        row = conn.execute(
            "SELECT id, item_id, offered_at FROM micro_offers "
            "WHERE date = ? AND question_key = ?",
            (date, question_key),
        ).fetchone()
        if row is not None:
            offer = row
            conn.execute(
                "UPDATE micro_offers SET response = ? WHERE id = ?",
                (decision, row["id"]),
            )
    if decision == "no":
        if offer is not None:
            try:
                import task_types
                task_types.drop(
                    answers_dir, offer["item_id"], "declined",
                    dropped_at=offer["offered_at"],
                )
            except Exception:
                pass
        return {
            "ok": True,
            "command": "respond",
            "say": config.playbook.decline_reply,
            "next_step": "Respect the no and wait for the next check-in.",
        }
    return {
        "ok": True,
        "command": "respond",
        "say": config.micro_sequence.phase_lines.shrink,
        "next_step": ("Ask for a small first step, then save the plan with "
                      "python3 flow/micro_sequence.py plan."),
    }


def _read_steps(steps_file):
    path = Path(steps_file)
    try:
        raw = path.read_text("utf-8")
    except OSError as exc:
        raise MicroSequenceError(
            f"cannot read steps file {path} ({exc}).",
            "a plan is a JSON list of steps written by the host model.",
            "pass a readable --steps-file.",
        ) from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise MicroSequenceError(
            f"steps file is not JSON ({exc}).",
            "a plan is a JSON list of steps written by the host model.",
            "write a JSON list of action and minutes objects to the file.",
        ) from exc
    if not isinstance(data, list):
        raise MicroSequenceError(
            "steps file is not a JSON list.",
            "a plan is a JSON list of action and minutes objects.",
            "write a JSON list of action and minutes objects to the file.",
        )
    return data


def plan(answers_dir, goal, steps_file, confirmed, item_id=None, now=None):
    """Validate a host-made plan, save it, and return only its first step."""
    config = loader.load_config()
    micro = config.micro_sequence
    if confirmed != "yes":
        raise MicroSequenceError(
            "the plan was not confirmed.",
            "the person always confirms a plan with a yes.",
            "ask the person, then pass --confirmed yes.",
        )
    if not isinstance(goal, str) or not goal.strip():
        raise MicroSequenceError(
            "the goal is empty.",
            "a plan names the goal it shrinks.",
            "pass --goal with the goal text.",
        )
    raw_steps = _read_steps(steps_file)
    if not micro.min_steps <= len(raw_steps) <= micro.max_steps:
        raise MicroSequenceError(
            f"the plan has {len(raw_steps)} steps; it takes "
            f"{micro.min_steps} to {micro.max_steps}.",
            "a tiny plan stays small enough to hold in mind.",
            f"write {micro.min_steps} to {micro.max_steps} steps in the steps "
            "file.",
        )
    steps = []
    for index, entry in enumerate(raw_steps, start=1):
        if not isinstance(entry, dict):
            raise MicroSequenceError(
                f"step {index} is not an object.",
                "each step carries an action and minutes.",
                'write each step as {"action": "..." , "minutes": N}.',
            )
        action = entry.get("action")
        minutes = entry.get("minutes")
        if not isinstance(action, str) or not action.strip():
            raise MicroSequenceError(
                f"step {index} has an empty action.",
                "every step is one small physical move.",
                "write a short action for every step.",
            )
        action = action.strip()
        if isinstance(minutes, bool) or not isinstance(minutes, int):
            raise MicroSequenceError(
                f'step "{action}" has minutes {minutes!r} that are not a '
                "whole number.",
                "minutes are whole minutes between the SSOT limits.",
                f'write a whole number of minutes for "{action}".',
            )
        if minutes > micro.max_step_minutes:
            raise MicroSequenceError(
                f'step "{action}" is {minutes} minutes, above the '
                f"{micro.max_step_minutes} minute ceiling.",
                "a step above the ceiling is too big to start.",
                f'split "{action}" into steps of at most '
                f"{micro.max_step_minutes} minutes.",
            )
        if minutes < micro.min_step_minutes:
            raise MicroSequenceError(
                f'step "{action}" is {minutes} minutes, below the '
                f"{micro.min_step_minutes} minute floor.",
                "a tiny step still has a minimum span.",
                f'give "{action}" at least {micro.min_step_minutes} minutes '
                "or merge it into another step.",
            )
        steps.append((action, minutes))
    now_iso = _now_dt(now).isoformat()
    with store.connect(answers_dir) as conn, store.transaction(conn):
        cursor = conn.execute(
            "INSERT INTO micro_plans (item_id, goal, state, created_at) "
            "VALUES (?, ?, ?, ?)",
            (item_id, goal.strip(), "active", now_iso),
        )
        plan_id = cursor.lastrowid
        for position, (action, minutes) in enumerate(steps, start=1):
            conn.execute(
                "INSERT INTO micro_steps "
                "(plan_id, position, action, minutes, done_at) "
                "VALUES (?, ?, ?, ?, NULL)",
                (plan_id, position, action, minutes),
            )
    first_action, first_minutes = steps[0]
    return {
        "ok": True,
        "command": "plan",
        "plan_id": plan_id,
        "step": {
            "position": 1,
            "action": first_action,
            "minutes": first_minutes,
        },
        "say": micro.phase_lines.confirm.replace("{step}", first_action),
        "next_step": ("Read only this first step, then run python3 "
                      f"flow/micro_sequence.py next --plan-id {plan_id} when the "
                      "person is ready."),
    }


def _plan_row(conn, plan_id):
    row = conn.execute(
        "SELECT id, item_id, goal, state FROM micro_plans WHERE id = ?",
        (plan_id,),
    ).fetchone()
    if row is None:
        raise MicroSequenceError(
            f"no micro plan with id {plan_id!r}.",
            "plan ids come from the plan command.",
            "run python3 flow/micro_sequence.py plan to make a plan.",
        )
    return row


def next_step(answers_dir, plan_id, now=None):
    """Return exactly one step: the first one not done."""
    micro = loader.load_config().micro_sequence
    with store.connect(answers_dir) as conn:
        _plan_row(conn, plan_id)
        row = conn.execute(
            "SELECT position, action, minutes FROM micro_steps "
            "WHERE plan_id = ? AND done_at IS NULL "
            "ORDER BY position LIMIT 1",
            (plan_id,),
        ).fetchone()
    if row is None:
        return {
            "ok": True,
            "command": "next",
            "plan_id": plan_id,
            "plan_complete": True,
            "next_step": "The plan is complete; no further step is offered.",
        }
    action = row["action"]
    return {
        "ok": True,
        "command": "next",
        "plan_id": plan_id,
        "step": {
            "position": row["position"],
            "action": action,
            "minutes": row["minutes"],
        },
        "say": micro.phase_lines.action_lock.replace("{step}", action),
        "next_step": "Offer only this step and wait for the person to finish it.",
    }


def done(answers_dir, plan_id, now=None):
    """Mark the current step done and return the next step or completion."""
    micro = loader.load_config().micro_sequence
    now_dt = _now_dt(now)
    now_iso = now_dt.isoformat()
    with store.connect(answers_dir) as conn, store.transaction(conn):
        plan_row = _plan_row(conn, plan_id)
        row = conn.execute(
            "SELECT position, action, minutes FROM micro_steps "
            "WHERE plan_id = ? AND done_at IS NULL "
            "ORDER BY position LIMIT 1",
            (plan_id,),
        ).fetchone()
        if row is None:
            return {
                "ok": True,
                "command": "done",
                "plan_id": plan_id,
                "plan_complete": True,
                "next_step": "The plan is already complete.",
            }
        position = row["position"]
        conn.execute(
            "UPDATE micro_steps SET done_at = ? "
            "WHERE plan_id = ? AND position = ?",
            (now_iso, plan_id, position),
        )
        next_row = conn.execute(
            "SELECT position, action, minutes FROM micro_steps "
            "WHERE plan_id = ? AND done_at IS NULL "
            "ORDER BY position LIMIT 1",
            (plan_id,),
        ).fetchone()
        if next_row is None:
            conn.execute(
                "UPDATE micro_plans SET state = ? WHERE id = ?",
                ("complete", plan_id),
            )
    first = position == 1
    if first and plan_row["item_id"] is not None:
        commitment_ledger.honest_start(
            answers_dir, plan_row["item_id"], now_dt)
    out = {"ok": True, "command": "done", "plan_id": plan_id}
    if first:
        out["say"] = micro.win_line
        out["honest_start_win"] = True
    if next_row is None:
        out["plan_complete"] = True
        out["next_step"] = "The plan is complete; nothing more is offered."
    else:
        action = next_row["action"]
        out["step"] = {
            "position": next_row["position"],
            "action": action,
            "minutes": next_row["minutes"],
        }
        if not first:
            out["say"] = micro.phase_lines.action_lock.replace("{step}", action)
        out["next_step"] = ("Offer only this next step and wait for the "
                            "person to finish it.")
    return out


def main(argv=None) -> int:
    """Run one command and print its JSON."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers-dir", help="answers folder (default: configured)")
    commands = parser.add_subparsers(dest="command", required=True)

    one = commands.add_parser("evaluate", help="check triggers and return the first")
    one.add_argument("--text-file")
    one.add_argument("--latency-ms", type=float)
    one.add_argument("--dictation-seconds", type=float)
    one.add_argument("--expected-seconds", type=float)
    one.add_argument("--quadrant")
    one.add_argument("--item-id")
    one.add_argument("--date", required=True)
    one.add_argument("--question-key", required=True)

    one = commands.add_parser("respond", help="record a yes or no to an offer")
    one.add_argument("--date", required=True)
    one.add_argument("--question-key", required=True)
    one.add_argument("--decision", required=True)

    one = commands.add_parser("plan", help="validate and save a step plan")
    one.add_argument("--goal", required=True)
    one.add_argument("--steps-file", required=True)
    one.add_argument("--item-id")
    one.add_argument("--confirmed", default="")

    one = commands.add_parser("next", help="return the first step not done")
    one.add_argument("--plan-id", required=True, type=int)

    one = commands.add_parser("done", help="mark the current step done")
    one.add_argument("--plan-id", required=True, type=int)

    args = parser.parse_args(argv)
    try:
        folder = ro.resolve_answers_dir(args.answers_dir)
        if args.command == "evaluate":
            text = None
            if args.text_file:
                try:
                    text = Path(args.text_file).read_text("utf-8")
                except OSError as exc:
                    raise MicroSequenceError(
                        f"cannot read the text file ({exc}).",
                        "the check needs the person's words.",
                        "pass a readable --text-file.",
                    ) from exc
            out = evaluate(
                folder, args.date, args.question_key,
                text=text, latency_ms=args.latency_ms,
                dictation_seconds=args.dictation_seconds,
                expected_seconds=args.expected_seconds,
                quadrant=args.quadrant, item_id=args.item_id,
            )
        elif args.command == "respond":
            out = respond(folder, args.date, args.question_key, args.decision)
        elif args.command == "plan":
            out = plan(
                folder, args.goal, args.steps_file, args.confirmed,
                item_id=args.item_id,
            )
        elif args.command == "next":
            out = next_step(folder, args.plan_id)
        else:
            out = done(folder, args.plan_id)
    except (MicroSequenceError, store.StoreError, loader.SsotError,
            ro.ObligationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError) as exc:
        print(
            f"REFUSED: the micro sequence could not be used ({exc}). "
            "Why: the answers folder or store could not be read. "
            "Fix: check the answers folder and run python3 flow/micro_sequence.py "
            "evaluate --date DATE --question-key KEY.",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(
            f"REFUSED: the micro sequence could not be used ({exc}). "
            "Why: the store could not be read or written. "
            "Fix: check the answers folder and run python3 flow/micro_sequence.py "
            "evaluate --date DATE --question-key KEY.",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
