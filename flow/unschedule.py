#!/usr/bin/env python3
"""NAME
  flow/unschedule.py: seasons of rest and play first, and work logged after it happens.

PURPOSE
  What this is: the voice-first season onboarding, the open work voids between
  rest, commitments and play, the retroactive sprint log with its break, and
  the debt-free 90-day reset.
  Why it exists: future work booked ahead becomes a debt list. The unschedule
  puts self-care and guilt-free play on the calendar first, then shows the
  real open time left for work.
  Benefits: one question at a time, open time that expires silently, a break
  after every sprint, a full day off with zero check-ins, and a fresh season
  with nothing carried as debt.

USAGE
  python3 flow/unschedule.py [--answers-dir DIR] onboard
  python3 flow/unschedule.py [--answers-dir DIR] onboard --key K --answer-file FILE
  python3 flow/unschedule.py [--answers-dir DIR] onboard --season-file FILE --confirmed yes
  python3 flow/unschedule.py [--answers-dir DIR] show
  python3 flow/unschedule.py [--answers-dir DIR] voids --date YYYY-MM-DD
  python3 flow/unschedule.py [--answers-dir DIR] log-sprint --minutes N --label TEXT [--date YYYY-MM-DD]
  python3 flow/unschedule.py [--answers-dir DIR] reset --confirmed yes [--park LABEL ...]
  Every command prints one JSON object. Rules, lines and the four onboarding
  questions come from ssot/ through ssot/loader.py.

RECOMMENDED NEXT STEP
  Run: python3 flow/unschedule.py onboard
"""
import argparse
import json
import sys
from datetime import date as Date
from datetime import datetime, time as Time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo


HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import clock  # noqa: E402
import crisis  # noqa: E402
import reply_obligations as ro  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402
from pydantic import ValidationError  # noqa: E402
from ssot.models import Season, WEEKDAYS, check_season  # noqa: E402

WEEKDAY_NAMES = WEEKDAYS


class UnscheduleError(store.StoreError):
    """Fail-closed unschedule error naming what failed, why, and the one fix."""


def _timezone():
    return ZoneInfo(loader.load_config().timezone)


def _now_dt(now=None):
    """Return an aware datetime in the configured timezone."""
    tz = _timezone()
    if now is None:
        return clock.now(tz).replace(microsecond=0)
    if isinstance(now, str):
        try:
            now = datetime.fromisoformat(now)
        except ValueError as exc:
            raise UnscheduleError(
                f"now {now!r} is not an ISO-8601 time.",
                "season times are kept with their offset.",
                "pass now as an ISO-8601 timestamp with an offset.",
            ) from exc
    if isinstance(now, Date) and not isinstance(now, datetime):
        now = datetime.combine(now, Time.min)
    if not isinstance(now, datetime):
        raise UnscheduleError(
            f"now {now!r} is not a time.",
            "season times are kept with their offset.",
            "pass now as an ISO-8601 timestamp with an offset.",
        )
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    return now.astimezone(tz).replace(microsecond=0)


def _date_value(value, what="date"):
    """Parse a strict YYYY-MM-DD date or accept a date object."""
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            return value.astimezone(_timezone()).date()
        return value.date()
    if isinstance(value, Date):
        return value
    if isinstance(value, str):
        try:
            parsed = Date.fromisoformat(value)
        except ValueError as exc:
            raise UnscheduleError(
                f"invalid {what} {value!r}.",
                "dates are written as YYYY-MM-DD.",
                "pass a real date as YYYY-MM-DD.",
            ) from exc
        if parsed.isoformat() != value:
            raise UnscheduleError(
                f"invalid {what} {value!r}.",
                "dates are written as YYYY-MM-DD.",
                "pass a real date as YYYY-MM-DD.",
            )
        return parsed
    raise UnscheduleError(
        f"invalid {what} {value!r}.",
        "dates are written as YYYY-MM-DD.",
        "pass a real date as YYYY-MM-DD.",
    )


def _today_value(today=None):
    if today is None:
        return clock.now(_timezone()).date()
    return _date_value(today, "today")


def _saved_local_date(value):
    """Return the local calendar date of a saved ISO-8601 time, or None."""
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_timezone())
    return parsed.astimezone(_timezone()).date()


def _minutes(clock):
    hours, minutes = clock.split(":")
    return int(hours) * 60 + int(minutes)


def _clock_text(total):
    if total == 24 * 60:
        return "24:00"
    return f"{total // 60:02d}:{total % 60:02d}"


def _hours_text(minutes):
    value = round(minutes / 60, 1)
    text = f"{value:.1f}".rstrip("0").rstrip(".")
    return text or "0"


# ------------------------------------------------------------------ seasons


def open_season(answers_dir):
    """Return the open season and its validated data, or None. Never writes."""
    try:
        path = store.database_path(answers_dir)
    except Exception:
        return None
    if not path.exists():
        return None
    try:
        with store.read_only(answers_dir) as conn:
            row = conn.execute(
                "SELECT id, label, started_at, ended_at, season FROM seasons "
                "WHERE ended_at IS NULL ORDER BY id DESC LIMIT 1"
            ).fetchone()
    except Exception:
        return None
    if row is None:
        return None
    try:
        season = Season.model_validate_json(row["season"])
    except Exception:
        return None
    return {
        "id": row["id"],
        "label": row["label"],
        "started_at": row["started_at"],
        "ended_at": row["ended_at"],
        "season": season,
    }


def _require_open_season(answers_dir):
    opened = open_season(answers_dir)
    if opened is None:
        raise UnscheduleError(
            "no season is open.",
            "the unschedule works from an open season.",
            "run python3 flow/unschedule.py onboard and save a season file.",
        )
    return opened


def _season_answers(answers_dir):
    """Return saved onboarding answers keyed by question key. Never writes."""
    try:
        path = store.database_path(answers_dir)
    except Exception:
        return {}
    if not path.exists():
        return {}
    try:
        with store.read_only(answers_dir) as conn:
            rows = conn.execute(
                "SELECT question_key, answer FROM season_answers"
            ).fetchall()
    except Exception:
        return {}
    return {row["question_key"]: row["answer"] for row in rows}


# --------------------------------------------------------------- onboarding


def _onboarding_questions():
    return loader.load_registry().onboarding


def _first_unanswered(answers_dir):
    answered = _season_answers(answers_dir)
    for question in _onboarding_questions():
        if not str(answered.get(question.key, "")).strip():
            return question
    return None


def _onboard_complete():
    return {
        "ok": True,
        "command": "onboard",
        "complete": True,
        "next_step": (
            "Write the season as JSON and run python3 flow/unschedule.py onboard "
            "--season-file FILE --confirmed yes."
        ),
    }


def _question_payload(answers_dir, question, now=None):
    return {
        "ok": True,
        "command": "onboard",
        "id": question.id,
        "key": question.key,
        "question": question.question,
        "next_step": (
            "Speak this question word for word, then save the answer with "
            f"--key {question.key} --answer-file FILE."
        ),
    }


def first_question(answers_dir, now=None):
    """Return the first unanswered onboarding question or the completion step."""
    question = _first_unanswered(answers_dir)
    if question is None:
        return _onboard_complete()
    return _question_payload(answers_dir, question, now=now)


def _read_text_file(path, what="answer"):
    target = Path(path)
    if not target.exists():
        raise UnscheduleError(
            f"{what} file not found: {target}.",
            "the words come from a file and are never invented.",
            "write the words to a file, then pass the file path.",
        )
    if not target.is_file():
        raise UnscheduleError(
            f"{what} file is not a regular file: {target}.",
            "the command reads one text file.",
            "pass a file path.",
        )
    try:
        return target.read_text(encoding="utf-8")
    except OSError as exc:
        raise UnscheduleError(
            f"cannot read {what} file {target} ({exc}).",
            "the file exists but cannot be read.",
            "check the file permissions and re-run.",
        ) from exc


def save_onboarding_answer(answers_dir, key, answer, now=None):
    """Save one person's onboarding answer and return the next question."""
    questions = {q.key: q for q in _onboarding_questions()}
    if key not in questions:
        valid = ", ".join(questions)
        raise UnscheduleError(
            f"unknown onboarding key {key!r}.",
            "onboarding keys come from the question registry.",
            f"use one of: {valid}.",
        )
    text = str(answer).strip()
    if not text:
        raise UnscheduleError(
            "the onboarding answer is empty.",
            "the person's words are kept as they said them.",
            "write the answer to a file and pass --answer-file.",
        )
    now_dt = _now_dt(now)
    with store.connect(answers_dir) as conn, store.transaction(conn):
        conn.execute(
            "INSERT INTO season_answers (question_key, answer, answered_at) "
            "VALUES (?, ?, ?) "
            "ON CONFLICT(question_key) DO UPDATE SET "
            "answer = excluded.answer, answered_at = excluded.answered_at",
            (key, text, now_dt.isoformat()),
        )
    if crisis.has_phrase(text):
        crisis.hold(answers_dir, now_dt.date().isoformat())
        return {"ok": True, "command": "onboard", "saved_key": key,
                "say": crisis.help_text(), "next_action": crisis.action()}
    nxt = _first_unanswered(answers_dir)
    if nxt is None:
        out = _onboard_complete()
    else:
        out = _question_payload(answers_dir, nxt, now=now)
    out["saved_key"] = key
    return out


def _validation_sentence(exc):
    """Return the validator's first sentence with no newlines."""
    errors = exc.errors()
    if not errors:
        return "the season file is not valid."
    first = errors[0]
    loc = ".".join(str(part) for part in first.get("loc", ()))
    message = str(first.get("msg", "")).removeprefix("Value error, ").strip()
    message = " ".join(message.split())
    if message and not message.endswith("."):
        message += "."
    if loc:
        return f"{loc}: {message}"
    return message or "the season file is not valid."


def _load_season_file(path):
    text = _read_text_file(path, "season")
    try:
        season = Season.model_validate_json(text)
    except ValidationError as exc:
        raise UnscheduleError(
            _validation_sentence(exc),
            "every season file is checked before it is saved.",
            "correct the season file and re-run.",
        ) from exc
    rules = loader.load_config().unschedule
    try:
        return check_season(season, rules)
    except ValueError as exc:
        message = " ".join(str(exc).split())
        if message and not message.endswith("."):
            message += "."
        raise UnscheduleError(
            message,
            "the season rules come from the unschedule configuration.",
            "change the season file to meet the rule and re-run.",
        ) from exc


def save_season(answers_dir, season_file, confirmed, now=None):
    """Validate and save a season after the four answers and a yes."""
    if confirmed != "yes":
        raise UnscheduleError(
            "the season was not confirmed.",
            "the person confirms a season before it is saved.",
            "ask the person, then pass --confirmed yes.",
        )
    season = _load_season_file(season_file)
    answered = _season_answers(answers_dir)
    missing = [
        q.key for q in _onboarding_questions()
        if not str(answered.get(q.key, "")).strip()
    ]
    if missing:
        raise UnscheduleError(
            f"onboarding answers are missing for {', '.join(missing)}.",
            "the season is saved after the four onboarding questions.",
            "run python3 flow/unschedule.py onboard and answer each question.",
        )
    if open_season(answers_dir) is not None:
        raise UnscheduleError(
            "a season is already open.",
            "one season is open at a time.",
            "run python3 flow/unschedule.py reset --confirmed yes, then onboard again.",
        )
    now_dt = _now_dt(now)
    with store.connect(answers_dir) as conn, store.transaction(conn):
        cursor = conn.execute(
            "INSERT INTO seasons (label, started_at, ended_at, season) "
            "VALUES (?, ?, NULL, ?)",
            (season.season_label, now_dt.isoformat(),
             season.model_dump_json()),
        )
        season_id = cursor.lastrowid
    return {
        "ok": True,
        "command": "onboard",
        "season_id": season_id,
        "season_label": season.season_label,
        "started_at": now_dt.isoformat(),
        "season": season.model_dump(mode="json"),
        "next_step": (
            "Run python3 flow/unschedule.py show to see the open season and its "
            "day in the window."
        ),
    }


# --------------------------------------------------------------------- show


def show_season(answers_dir, today=None):
    """Return the open season, its day in the window, and the next step."""
    config = loader.load_config()
    window_days = config.onboarding.window_days
    opened = open_season(answers_dir)
    if opened is None:
        return {
            "ok": True,
            "command": "show",
            "open": False,
            "season": None,
            "window_days": window_days,
            "next_step": "Run python3 flow/unschedule.py onboard to set up a season.",
        }
    today_date = _today_value(today)
    started = _saved_local_date(opened["started_at"]) or today_date
    elapsed = (today_date - started).days + 1
    day = max(1, min(window_days, elapsed))
    window_passed = elapsed > window_days
    if window_passed:
        next_step = (
            "The season window has passed. Run python3 flow/unschedule.py reset "
            "--confirmed yes to archive it and set up a new season."
        )
    else:
        next_step = (
            f"Run python3 flow/unschedule.py voids --date {today_date.isoformat()} "
            "to see today's open time."
        )
    return {
        "ok": True,
        "command": "show",
        "open": True,
        "season_label": opened["label"],
        "started_at": opened["started_at"],
        "season": opened["season"].model_dump(mode="json"),
        "day": day,
        "window_days": window_days,
        "window_passed": window_passed,
        "next_step": next_step,
    }


# -------------------------------------------------------------------- voids


def _intervals_for_day(blocks, day):
    """Yield (start_minute, end_minute, block) clipped to this calendar day."""
    weekday_index = day.weekday()
    today_name = WEEKDAY_NAMES[weekday_index]
    previous_name = WEEKDAY_NAMES[(weekday_index - 1) % 7]
    found = []
    for block in blocks:
        start = _minutes(block.start)
        end = _minutes(block.end)
        if end <= start:
            end += 24 * 60
        for shift, name in ((0, today_name), (-24 * 60, previous_name)):
            if name not in block.days:
                continue
            low = max(0, start + shift)
            high = min(24 * 60, end + shift)
            if high > low:
                found.append((low, high, block))
    found.sort(key=lambda item: (item[0], item[1]))
    return found


def _merged_busy(season, day):
    blocks = [
        *season.self_care,
        *season.hard_landscape,
        *season.guilt_free_play,
    ]
    merged = []
    for low, high, _block in _intervals_for_day(blocks, day):
        if merged and low <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], high))
        else:
            merged.append((low, high))
    return merged


def _free_spans(season, day, minimum_minutes):
    free = []
    cursor = 0
    for low, high in _merged_busy(season, day):
        if low > cursor and low - cursor >= minimum_minutes:
            free.append((cursor, low))
        cursor = max(cursor, high)
    if cursor < 24 * 60 and 24 * 60 - cursor >= minimum_minutes:
        free.append((cursor, 24 * 60))
    return [
        {
            "start": _clock_text(low),
            "end": _clock_text(high),
            "minutes": high - low,
        }
        for low, high in free
    ]


def _play_spans(season, day):
    return [
        {
            "id": block.id,
            "label": block.label,
            "start": _clock_text(low),
            "end": _clock_text(high),
            "minutes": high - low,
            "min_minutes": block.min_minutes,
            "defended": block.defended,
            "category": block.category,
        }
        for low, high, block in _intervals_for_day(season.guilt_free_play, day)
    ]


def voids(answers_dir, date, today=None):
    """Return the open spans and play blocks of one date. Never saves."""
    config = loader.load_config()
    day = _date_value(date)
    opened = _require_open_season(answers_dir)
    season = opened["season"]
    weekday_name = WEEKDAY_NAMES[day.weekday()]
    is_day_off = season.day_off == weekday_name
    play = _play_spans(season, day)
    if is_day_off:
        open_spans = []
        next_step = (
            "Today is the day off, so the open time list is empty. Enjoy the rest."
        )
    else:
        minimum = config.unschedule.work_void_rules.honest_start_fallback_minutes
        open_spans = _free_spans(season, day, minimum)
        next_step = (
            "Pick one open span when you are ready; unworked time passes silently."
        )
    return {
        "ok": True,
        "command": "voids",
        "date": day.isoformat(),
        "day_off": is_day_off,
        "voids": open_spans,
        "play": play,
        "next_step": next_step,
    }


# -------------------------------------------------------------- log-sprint


def log_sprint(answers_dir, minutes, label, date=None, now=None):
    """Save one sprint after it happened and return its break line."""
    config = loader.load_config()
    rules = config.unschedule.work_void_rules
    now_dt = _now_dt(now)
    today_date = now_dt.date()
    day = today_date if date is None else _date_value(date)
    if day > today_date:
        raise UnscheduleError(
            f"date {day.isoformat()} is in the future.",
            "work is logged only after effort happens.",
            "pass today or an earlier date.",
        )
    if isinstance(minutes, bool) or not isinstance(minutes, int):
        raise UnscheduleError(
            f"minutes {minutes!r} is not a whole number.",
            "a sprint is counted in whole minutes.",
            "pass --minutes as a whole number.",
        )
    floor = rules.honest_start_fallback_minutes
    if minutes < floor:
        raise UnscheduleError(
            f"{minutes} minutes is below the {floor} minute floor.",
            "even a short honest start is counted, and less than the floor is not a sprint.",
            f"pass --minutes {floor} or more.",
        )
    text = str(label).strip()
    if not text:
        raise UnscheduleError(
            "the sprint label is empty.",
            "every logged sprint names what it was.",
            "pass a short --label.",
        )
    opened = _require_open_season(answers_dir)
    with store.connect(answers_dir) as conn, store.transaction(conn):
        cursor = conn.execute(
            "INSERT INTO sprints (season_id, date, minutes, label, logged_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (opened["id"], day.isoformat(), minutes, text, now_dt.isoformat()),
        )
        sprint_id = cursor.lastrowid
    quality = minutes >= rules.min_sprint_minutes
    honest_start = not quality
    eligible = [tier for tier in rules.break_tiers
                if tier.from_minutes <= minutes]
    tier = eligible[-1] if eligible else rules.break_tiers[0]
    parts = [
        config.unschedule.break_line.format(minutes=minutes),
        config.unschedule.break_offer_line.format(
            break_min=tier.break_min, break_max=tier.break_max),
    ]
    if tier.movement:
        parts.append(config.unschedule.movement_line)
    return {
        "ok": True,
        "command": "log-sprint",
        "sprint_id": sprint_id,
        "date": day.isoformat(),
        "minutes": minutes,
        "label": text,
        "quality": quality,
        "honest_start": honest_start,
        "break": tier.model_dump(mode="json"),
        "say": " ".join(parts),
        "next_step": "Take the break or choose to keep going; open time stays open.",
    }


# -------------------------------------------------------------------- reset


def _planned_play_minutes(season, start_date, days):
    total = 0
    for offset in range(days):
        day = start_date + timedelta(days=offset)
        weekday_name = WEEKDAY_NAMES[day.weekday()]
        total += sum(
            block.min_minutes for block in season.guilt_free_play
            if weekday_name in block.days
        )
    return total


def reset_season(answers_dir, confirmed, park=(), now=None):
    """Close the open season, park labels, clear answers, and speak the wins."""
    if confirmed != "yes":
        raise UnscheduleError(
            "the reset was not confirmed.",
            "a reset closes the open season and clears the onboarding answers.",
            "ask the person, then pass --confirmed yes.",
        )
    config = loader.load_config()
    parked_label = config.unschedule.parked_label
    opened = open_season(answers_dir)
    if opened is None:
        return {
            "ok": True,
            "command": "reset",
            "changed": False,
            "say": config.replies.no_season,
            "parked": {"label": parked_label, "items": []},
            "next_step": "Run python3 flow/unschedule.py onboard to set up a season.",
        }
    now_dt = _now_dt(now)
    season = opened["season"]
    window_days = config.onboarding.window_days
    started_date = _saved_local_date(opened["started_at"]) or now_dt.date()
    elapsed = (now_dt.date() - started_date).days + 1
    days = max(1, min(window_days, elapsed))
    labels = [str(item).strip() for item in (park or ()) if str(item).strip()]
    with store.connect(answers_dir) as conn, store.transaction(conn):
        total_minutes = conn.execute(
            "SELECT COALESCE(SUM(minutes), 0) FROM sprints WHERE season_id = ?",
            (opened["id"],),
        ).fetchone()[0]
        conn.execute(
            "UPDATE seasons SET ended_at = ? WHERE id = ?",
            (now_dt.isoformat(), opened["id"]),
        )
        for label in labels:
            conn.execute(
                "INSERT INTO parked_projects (season_id, label, parked_at) "
                "VALUES (?, ?, ?)",
                (opened["id"], label, now_dt.isoformat()),
            )
        conn.execute("DELETE FROM season_answers")
    try:
        import task_types
        task_types.clean_slate(answers_dir, now=now_dt)
    except Exception:
        pass
    quality_hours = _hours_text(total_minutes)
    play_hours = _hours_text(_planned_play_minutes(season, started_date, days))
    if elapsed < window_days and config.unschedule.early_reset_line:
        say = config.unschedule.early_reset_line.format(
            days=days, window=window_days)
    else:
        say = config.unschedule.reset_line.format(
            quality_hours=quality_hours, play_hours=play_hours)
    return {
        "ok": True,
        "command": "reset",
        "changed": True,
        "season_id": opened["id"],
        "ended_at": now_dt.isoformat(),
        "say": say,
        "parked": {"label": parked_label, "items": labels},
        "next_step": "Run python3 flow/unschedule.py onboard to set up the next season.",
    }


# ------------------------------------------------------------------ day off


def day_off_status(answers_dir, date):
    """Return the standby line on the open season's day off, else None.

    This never creates or writes the database file.
    """
    day = _date_value(date)
    opened = open_season(answers_dir)
    if opened is None:
        return None
    weekday_name = WEEKDAY_NAMES[day.weekday()]
    if opened["season"].day_off != weekday_name:
        return None
    day_off = loader.load_config().unschedule.day_off
    return {
        "standby_line": day_off.standby_line,
        "standby_line_time": day_off.standby_line_time,
    }


# ---------------------------------------------------------------------- cli


def main(argv=None) -> int:
    """Run one command and print its JSON."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers-dir", help="answers folder (default: configured)")
    commands = parser.add_subparsers(dest="command", required=True)
    onboard = commands.add_parser("onboard", help="ask, answer, or save a season")
    onboard.add_argument("--key")
    onboard.add_argument("--answer-file")
    onboard.add_argument("--season-file")
    onboard.add_argument("--confirmed")
    commands.add_parser("show", help="show the open season and its day in the window")
    voids_parser = commands.add_parser("voids", help="show open spans for one date")
    voids_parser.add_argument("--date", required=True)
    sprint = commands.add_parser("log-sprint", help="save a sprint after it happened")
    sprint.add_argument("--minutes", type=int, required=True)
    sprint.add_argument("--label", required=True)
    sprint.add_argument("--date")
    reset = commands.add_parser("reset", help="close the season with no debt")
    reset.add_argument("--confirmed")
    reset.add_argument("--park", action="append", default=[])
    args = parser.parse_args(argv)
    try:
        folder = ro.resolve_answers_dir(args.answers_dir)
        if args.command == "onboard":
            answer_mode = bool(args.key or args.answer_file)
            season_mode = args.season_file is not None or args.confirmed is not None
            if answer_mode and season_mode:
                raise UnscheduleError(
                    "choose either an onboarding answer or a season file.",
                    "each onboarding turn does one thing.",
                    "pass --key and --answer-file, or --season-file and --confirmed yes.",
                )
            if season_mode:
                if not args.season_file:
                    raise UnscheduleError(
                        "--season-file is missing.",
                        "--confirmed belongs with a season file.",
                        "pass --season-file FILE --confirmed yes.",
                    )
                out = save_season(folder, args.season_file, args.confirmed)
            elif answer_mode:
                if not (args.key and args.answer_file):
                    raise UnscheduleError(
                        "--key and --answer-file go together.",
                        "an answer needs both its question key and its words file.",
                        "pass both --key and --answer-file.",
                    )
                text = _read_text_file(args.answer_file, "answer")
                out = save_onboarding_answer(folder, args.key, text)
            else:
                out = first_question(folder)
        elif args.command == "show":
            out = show_season(folder)
        elif args.command == "voids":
            out = voids(folder, args.date)
        elif args.command == "log-sprint":
            out = log_sprint(folder, args.minutes, args.label, date=args.date)
        else:
            out = reset_season(folder, args.confirmed, args.park)
    except (UnscheduleError, store.StoreError, loader.SsotError,
            ro.ObligationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(
            f"REFUSED: the unschedule data could not be used ({exc}). "
            "Why: the answers folder or store could not be read. "
            "Fix: check the answers folder and re-run.",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
