#!/usr/bin/env python3
"""NAME
  flow/task_types.py: notice which kind of task gets heavy, one gentle question.

PURPOSE
  What this is: a keyword suggestion for a task type, a tag saved only on a
  yes, silent drop records, and one curious question at a check-in when a type
  keeps feeling heavy.
  Why it exists: some kinds of task drop again and again, and a matched kind
  of help works better than a generic push.
  Benefits: one question a week at most, a fitting offer from the playbook,
  and no counts ever shown.

USAGE
  python3 flow/task_types.py [--answers-dir DIR] suggest --text TEXT
  python3 flow/task_types.py [--answers-dir DIR] tag --item-id ID --type T --method keyword|choice|model --confirmed yes
  python3 flow/task_types.py [--answers-dir DIR] drop --item-id ID --reason stalled|declined
  python3 flow/task_types.py [--answers-dir DIR] pattern --date YYYY-MM-DD --question-key K
  python3 flow/task_types.py [--answers-dir DIR] answer --text-file FILE
  python3 flow/task_types.py [--answers-dir DIR] answer --skip
  python3 flow/task_types.py [--answers-dir DIR] clean-slate
  Every command prints one JSON object with ok, command, its data, and
  next_step. Values come from ssot/config.example.json through ssot/loader.py.

RECOMMENDED NEXT STEP
  Run: python3 flow/task_types.py suggest --text "file the tax form"
"""
import argparse
import json
import re
import sys
from datetime import date as Date
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import clock  # noqa: E402
import playbook  # noqa: E402
import reply_obligations as ro  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402

EPOCH = "1970-01-01T00:00:00+00:00"
METHODS = ("keyword", "choice", "model")
REASONS = ("stalled", "declined")


class TaskTypesError(store.StoreError):
    """Fail-closed task type error naming what failed, why, and one fix."""


def _one_line(value):
    return " ".join(str(value).split())


def _check_date(value):
    try:
        valid = Date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise TaskTypesError(
            f"date {value!r} is not YYYY-MM-DD.",
            "a check-in date is a calendar date.",
            "pass --date as YYYY-MM-DD.",
        )
    return value


def _now_dt(config, now=None):
    tz = ZoneInfo(config.timezone)
    if now is None:
        return clock.now(tz).replace(microsecond=0)
    if isinstance(now, str):
        try:
            now = datetime.fromisoformat(now)
        except ValueError as exc:
            raise TaskTypesError(
                f"now {now!r} is not an ISO-8601 time.",
                "saved times carry an offset.",
                "pass now as an ISO-8601 timestamp with an offset.",
            ) from exc
    if not isinstance(now, datetime):
        raise TaskTypesError(
            f"now {now!r} is not a time.",
            "saved times carry an offset.",
            "pass now as an ISO-8601 timestamp with an offset.",
        )
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    return now.astimezone(tz).replace(microsecond=0)


def _time_text(config, value):
    if value is None:
        return _now_dt(config).isoformat()
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=ZoneInfo(config.timezone))
        return value.astimezone(ZoneInfo(config.timezone)).replace(
            microsecond=0).isoformat()
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError as exc:
        raise TaskTypesError(
            f"time {value!r} is not ISO-8601.",
            "saved times carry an offset.",
            "pass an ISO-8601 time with an offset.",
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=ZoneInfo(config.timezone))
    return parsed.astimezone(ZoneInfo(config.timezone)).replace(
        microsecond=0).isoformat()


def _type_names(kind):
    return {
        "id": kind.id,
        "label": kind.label,
        "spoken_name": kind.spoken_name,
        "intervention_id": kind.intervention_id,
    }


def _keyword_found(keyword, text):
    pattern = rf"(?<!\w){re.escape(keyword)}(?!\w)"
    return re.search(pattern, text) is not None


def suggest(text):
    """Return the matching task type and one line, or the choice prompt."""
    config = loader.load_config()
    rules = config.task_types
    low = " ".join(str(text).lower().split())
    matches = []
    for kind in rules.types:
        found = sum(1 for keyword in kind.keywords
                    if _keyword_found(keyword, low))
        if found:
            matches.append((kind, found))
    if not matches:
        confidence = 0.0
        chosen = None
    elif len(matches) == 1:
        kind, found = matches[0]
        confidence = (rules.one_match_confidence if found == 1 else 1.0)
        chosen = kind if confidence >= rules.confidence_cutoff else None
    else:
        top = max(found for _kind, found in matches)
        leaders = [kind for kind, found in matches if found == top]
        if len(leaders) >= 2:
            confidence = rules.tie_confidence
            chosen = None
        else:
            kind = leaders[0]
            confidence = (rules.one_match_confidence if top == 1 else 1.0)
            chosen = kind if confidence >= rules.confidence_cutoff else None
    if chosen is None:
        task_type = None
        say = rules.choice_prompt
        next_step = ("Ask the one-word choice question, then save the chosen "
                     "type with python3 flow/task_types.py tag.")
    else:
        task_type = {**_type_names(chosen), "confidence": confidence}
        say = rules.suggest_line.format(type_name=chosen.spoken_name)
        next_step = ("Ask the tag question, then save it with "
                     "python3 flow/task_types.py tag on a yes.")
    return {
        "ok": True,
        "command": "suggest",
        "type": task_type,
        "confidence": confidence,
        "say": say,
        "next_step": next_step,
    }


def _find_type(rules, type_id):
    for kind in rules.types:
        if kind.id == type_id:
            return kind
    valid = ", ".join(kind.id for kind in rules.types)
    raise TaskTypesError(
        f"unknown task type {type_id!r}.",
        "task types come from the SSOT config.",
        f"use one of: {valid}.",
    )


def tag(answers_dir, item_id, type_id, method, confirmed, now=None):
    """Save one confirmed tag for an existing ledger item, replacing any old one."""
    if confirmed != "yes":
        raise TaskTypesError(
            "the tag was not confirmed.",
            "no tag is saved without the person's yes.",
            "ask the person, then pass --confirmed yes.",
        )
    config = loader.load_config()
    _find_type(config.task_types, type_id)
    if method not in METHODS:
        raise TaskTypesError(
            f"unknown tag method {method!r}.",
            "a tag method names how the type was chosen.",
            f"use one of: {', '.join(METHODS)}.",
        )
    tagged_at = _now_dt(config, now).isoformat()
    with store.connect(answers_dir) as conn, store.transaction(conn):
        row = conn.execute(
            "SELECT id FROM commitments WHERE id = ?", (item_id,),
        ).fetchone()
        if row is None:
            raise TaskTypesError(
                f"no commitment item with id {item_id!r}.",
                "a tag belongs to one ledger item.",
                "run python3 flow/commitment_ledger.py list to see item ids.",
            )
        conn.execute(
            "INSERT INTO task_tags (item_id, type_id, method, tagged_at) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT(item_id) DO UPDATE SET "
            "type_id = excluded.type_id, method = excluded.method, "
            "tagged_at = excluded.tagged_at",
            (item_id, type_id, method, tagged_at),
        )
    return {
        "ok": True,
        "command": "tag",
        "item_id": item_id,
        "type_id": type_id,
        "method": method,
        "tagged_at": tagged_at,
        "next_step": "Run python3 flow/task_types.py suggest for the next item.",
    }


def drop(answers_dir, item_id, reason, *, dropped_at=None, now=None):
    """Record one drop for a tagged item; an untagged item changes nothing."""
    if reason not in REASONS:
        raise TaskTypesError(
            f"unknown drop reason {reason!r}.",
            "a drop is either stalled or declined.",
            f"use one of: {', '.join(REASONS)}.",
        )
    config = loader.load_config()
    when = (_time_text(config, dropped_at) if dropped_at is not None
            else _now_dt(config, now).isoformat())
    recorded = False
    with store.connect(answers_dir) as conn, store.transaction(conn):
        found = conn.execute(
            "SELECT type_id FROM task_tags WHERE item_id = ?", (item_id,),
        ).fetchone()
        if found is not None:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO task_drops "
                "(item_id, type_id, reason, dropped_at) VALUES (?, ?, ?, ?)",
                (item_id, found["type_id"], reason, when),
            )
            recorded = cursor.rowcount > 0
    return {
        "ok": True,
        "command": "drop",
        "item_id": item_id,
        "reason": reason,
        "recorded": recorded,
        "next_step": "Run python3 flow/task_types.py pattern at the next check-in.",
    }


def _phase_for_key(question_key):
    for phase in loader.load_registry().phases:
        for question in phase.questions:
            if question.key == question_key:
                return phase.phase
    raise TaskTypesError(
        f"unknown question key {question_key!r}.",
        "a question key comes from the question registry.",
        "pass a key printed by python3 flow_runner.py --status.",
    )


def _quiet_pattern():
    return {
        "ok": True,
        "command": "pattern",
        "type": None,
        "next_step": "Say nothing extra; carry on with the check-in.",
    }


def pattern(answers_dir, date, question_key, *, now=None):
    """Ask about at most one type at a morning or evening check-in."""
    _check_date(date)
    config = loader.load_config()
    rules = config.task_types
    phase_name = _phase_for_key(question_key)
    if not any(phase_name.startswith(word) for word in rules.ask_in):
        return _quiet_pattern()
    now_dt = _now_dt(config, now)
    now_iso = now_dt.isoformat()
    cadence_cutoff = (
        now_dt - timedelta(days=rules.question_cadence_days)).isoformat()
    window_cutoff = (
        now_dt - timedelta(days=rules.drop_window_days)).isoformat()
    best = None
    with store.connect(answers_dir) as conn, store.transaction(conn):
        recent = conn.execute(
            "SELECT id FROM type_questions "
            "WHERE julianday(asked_at) > julianday(?) LIMIT 1",
            (cadence_cutoff,),
        ).fetchone()
        if recent is not None:
            return _quiet_pattern()
        state = conn.execute(
            "SELECT counts_from FROM task_type_state WHERE id = 1",
        ).fetchone()
        counts_from = state["counts_from"] if state is not None else EPOCH
        rows = conn.execute(
            "SELECT type_id, COUNT(*) AS total FROM task_drops "
            "WHERE julianday(dropped_at) >= julianday(?) "
            "AND julianday(dropped_at) > julianday(?) "
            "GROUP BY type_id",
            (window_cutoff, counts_from),
        ).fetchall()
        totals = {row["type_id"]: row["total"] for row in rows}
        leader_total = -1
        for kind in rules.types:
            total = totals.get(kind.id, 0)
            if total >= rules.drop_threshold and total > leader_total:
                best = kind
                leader_total = total
        if best is None:
            return _quiet_pattern()
        conn.execute(
            "INSERT INTO type_questions "
            "(type_id, asked_at, reply, outcome) VALUES (?, ?, NULL, 'asked')",
            (best.id, now_iso),
        )
    return {
        "ok": True,
        "command": "pattern",
        "type": _type_names(best),
        "say": (" ".join([
            rules.question_line.format(type_name=best.spoken_name),
            rules.skip_line,
        ])),
        "next_step": ("Ask that question once, then pass the reply to "
                      "python3 flow/task_types.py answer."),
    }


def _crisis_result(book):
    return {
        "ok": True,
        "command": "answer",
        "kind": "crisis",
        "say": book.crisis_protocol,
        "next_step": "Give this reply now and stop coaching until the person is safe.",
    }


def _intervention_data(book, intervention_id):
    for intervention in book.interventions:
        if intervention.id == intervention_id:
            return playbook._with_offer_filter(intervention, book)
    raise TaskTypesError(
        f"intervention {intervention_id!r} is missing from the playbook.",
        "every task type maps to a playbook intervention.",
        "add the intervention to playbook.interventions and re-run.",
    )


def answer(answers_dir, *, text=None, skip=False, now=None):
    """Save a skip or a reply to the latest asked question, then offer help."""
    config = loader.load_config()
    book = config.playbook
    rules = config.task_types
    if text is not None and playbook.has_crisis_phrase(text):
        return _crisis_result(book)
    if skip and text is not None:
        raise TaskTypesError(
            "both a reply and a skip were given.",
            "a question takes one reply or one skip.",
            "pass either --text-file FILE or --skip.",
        )
    if not skip and not (isinstance(text, str) and text.strip()):
        raise TaskTypesError(
            "the reply is empty.",
            "an answer needs the person's words or a skip.",
            "pass a non-empty --text-file or use --skip.",
        )
    reply_text = text.strip() if isinstance(text, str) else None
    outcome = "skipped" if skip else "answered"
    chosen = None
    with store.connect(answers_dir) as conn, store.transaction(conn):
        row = conn.execute(
            "SELECT id, type_id FROM type_questions "
            "WHERE outcome = 'asked' ORDER BY id DESC LIMIT 1",
        ).fetchone()
        if row is None:
            raise TaskTypesError(
                "no task type question is waiting.",
                "a reply or skip needs a question that was asked.",
                "run python3 flow/task_types.py pattern at a check-in first.",
            )
        if skip:
            conn.execute(
                "UPDATE type_questions SET outcome = 'skipped' WHERE id = ?",
                (row["id"],),
            )
        else:
            conn.execute(
                "UPDATE type_questions SET reply = ?, outcome = ? WHERE id = ?",
                (reply_text, outcome, row["id"]),
            )
            chosen = _find_type(rules, row["type_id"])
    if skip:
        return {
            "ok": True,
            "command": "answer",
            "outcome": outcome,
            "next_step": "Say nothing extra; carry on with the check-in.",
        }
    data = _intervention_data(book, chosen.intervention_id)
    offers = data.get("example_spoken_offers") or []
    if not offers:
        raise TaskTypesError(
            f"intervention {chosen.intervention_id!r} has no spoken offer.",
            "a matched intervention needs one offer to say.",
            "add an example spoken offer to that intervention.",
        )
    return {
        "ok": True,
        "command": "answer",
        "outcome": outcome,
        "type": _type_names(chosen),
        "intervention": data,
        "say": offers[0],
        "next_step": "Offer this one intervention and wait for the person's yes.",
    }


def clean_slate(answers_dir, now=None):
    """Reset the active drop window and count the reset, showing no number."""
    config = loader.load_config()
    now_iso = _now_dt(config, now).isoformat()
    with store.connect(answers_dir) as conn, store.transaction(conn):
        row = conn.execute(
            "SELECT clean_slate_reset_count FROM task_type_state WHERE id = 1",
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO task_type_state "
                "(id, counts_from, clean_slate_reset_count) VALUES (1, ?, 1)",
                (now_iso,),
            )
        else:
            conn.execute(
                "UPDATE task_type_state SET counts_from = ?, "
                "clean_slate_reset_count = ? WHERE id = 1",
                (now_iso, row["clean_slate_reset_count"] + 1),
            )
    return {
        "ok": True,
        "command": "clean-slate",
        "say": loader.load_config().replies.clean_slate,
        "next_step": "Run python3 flow/task_types.py pattern at the next check-in.",
    }


def _read_text_file(path):
    try:
        return Path(path).read_text("utf-8")
    except OSError as exc:
        raise TaskTypesError(
            f"cannot read the text file ({_one_line(exc)}).",
            "an answer needs the person's words.",
            "pass a readable --text-file.",
        ) from exc


def main(argv=None) -> int:
    """Run one command and print its JSON."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers-dir", help="answers folder (default: configured)")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("suggest", help="suggest a task type from text")
    one.add_argument("--text", required=True)
    one = commands.add_parser("tag", help="save a confirmed task type tag")
    one.add_argument("--item-id", required=True)
    one.add_argument("--type", required=True, dest="type_id")
    one.add_argument("--method", required=True)
    one.add_argument("--confirmed", required=True)
    one = commands.add_parser("drop", help="record one drop for a tagged item")
    one.add_argument("--item-id", required=True)
    one.add_argument("--reason", required=True)
    one = commands.add_parser("pattern", help="ask about one heavy task type now")
    one.add_argument("--date", required=True)
    one.add_argument("--question-key", required=True)
    one = commands.add_parser("answer", help="save a reply or skip to the question")
    group = one.add_mutually_exclusive_group(required=True)
    group.add_argument("--text-file")
    group.add_argument("--skip", action="store_true")
    commands.add_parser("clean-slate", help="reset the active drop window")
    args = parser.parse_args(argv)
    try:
        folder = ro.resolve_answers_dir(args.answers_dir)
        if args.command == "suggest":
            out = suggest(args.text)
        elif args.command == "tag":
            out = tag(folder, args.item_id, args.type_id, args.method,
                      args.confirmed)
        elif args.command == "drop":
            out = drop(folder, args.item_id, args.reason)
        elif args.command == "pattern":
            out = pattern(folder, args.date, args.question_key)
        elif args.command == "answer":
            if args.skip:
                out = answer(folder, skip=True)
            else:
                out = answer(folder, text=_read_text_file(args.text_file))
        else:
            out = clean_slate(folder)
    except (TaskTypesError, store.StoreError, loader.SsotError,
            ro.ObligationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError) as exc:
        print(
            f"REFUSED: the task types could not be used ({_one_line(exc)}). "
            "Why: the answers folder or store could not be read. "
            "Fix: check the answers folder and run python3 flow/task_types.py "
            "suggest --text TEXT.",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(
            f"REFUSED: the task types could not be used ({_one_line(exc)}). "
            "Why: the store could not be read or written. "
            "Fix: check the answers folder and run python3 flow/task_types.py "
            "suggest --text TEXT.",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())