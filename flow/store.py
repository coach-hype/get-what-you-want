#!/usr/bin/env python3
"""NAME
  flow/store.py: the one local database for a person's changing data.

PURPOSE
  What this is: a small SQLite file that sits beside the answers files.
  Why it exists: questions such as "what did I say about this last week" need
  one place to look across days.
  Benefits: fast search, one file to back up, and nothing leaves the machine.
  The answers files stay the authority. The answer index here is a copy that
  can be rebuilt at any time.

USAGE
  python3 flow/store.py [--answers-dir DIR] init
  python3 flow/store.py [--answers-dir DIR] reindex
  python3 flow/store.py [--answers-dir DIR] recent-answers [--days N]
  python3 flow/store.py [--answers-dir DIR] answers-for-question KEY [--days N]
  python3 flow/store.py [--answers-dir DIR] search-answers TEXT [--limit N]
  Every command prints JSON. Default windows and limits come from the SSOT.

RECOMMENDED NEXT STEP
  Run: python3 flow/store.py reindex
"""
import argparse
import contextlib
import hashlib
import json
import sqlite3
import sys
from datetime import date as Date
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import clock  # noqa: E402
import private_files  # noqa: E402
import repair_amend  # noqa: E402
import reply_obligations as ro  # noqa: E402
from ssot import loader  # noqa: E402
from ssot.models import CheckinAnswerRow  # noqa: E402

# Ordered schema steps. Step N moves a file from user_version N-1 to N.
# Add new steps at the end. Never edit or reorder a step that has shipped.
MIGRATIONS = (
    (
        """CREATE TABLE checkin_answers (
            id INTEGER PRIMARY KEY,
            date TEXT NOT NULL,
            block_index INTEGER NOT NULL,
            question_id TEXT NOT NULL,
            key TEXT NOT NULL,
            late INTEGER NOT NULL,
            answer TEXT NOT NULL,
            answer_sha256 TEXT NOT NULL,
            UNIQUE (date, block_index)
        )""",
        "CREATE INDEX checkin_answers_by_key ON checkin_answers (key, date)",
    ),
    (
        """CREATE VIRTUAL TABLE checkin_answers_fts USING fts5(
            answer, content='checkin_answers', content_rowid='id'
        )""",
        """CREATE TRIGGER checkin_answers_added AFTER INSERT ON checkin_answers
        BEGIN
            INSERT INTO checkin_answers_fts (rowid, answer)
            VALUES (new.id, new.answer);
        END""",
        """CREATE TRIGGER checkin_answers_removed AFTER DELETE ON checkin_answers
        BEGIN
            INSERT INTO checkin_answers_fts (checkin_answers_fts, rowid, answer)
            VALUES ('delete', old.id, old.answer);
        END""",
        """CREATE TRIGGER checkin_answers_changed AFTER UPDATE ON checkin_answers
        BEGIN
            INSERT INTO checkin_answers_fts (checkin_answers_fts, rowid, answer)
            VALUES ('delete', old.id, old.answer);
            INSERT INTO checkin_answers_fts (rowid, answer)
            VALUES (new.id, new.answer);
        END""",
        "INSERT INTO checkin_answers_fts (checkin_answers_fts) VALUES ('rebuild')",
    ),
    (
        """CREATE TABLE commitments (
            id TEXT PRIMARY KEY,
            date TEXT NOT NULL,
            question_id TEXT NOT NULL,
            key TEXT NOT NULL,
            block_index INTEGER NOT NULL,
            block_sha256 TEXT NOT NULL,
            slot TEXT NOT NULL,
            item_index INTEGER NOT NULL,
            text TEXT NOT NULL,
            normalized_text TEXT NOT NULL,
            owner TEXT NOT NULL,
            next_step TEXT NOT NULL,
            state TEXT NOT NULL,
            lane TEXT NOT NULL,
            park_reason TEXT NOT NULL,
            calendar_stopgap INTEGER NOT NULL,
            approval TEXT NOT NULL,
            due_at TEXT,
            last_moved_at TEXT NOT NULL,
            stalled_at TEXT,
            receipt TEXT
        )""",
        """CREATE TABLE commitment_events (
            id INTEGER PRIMARY KEY,
            item_id TEXT NOT NULL REFERENCES commitments (id),
            event TEXT NOT NULL,
            at TEXT NOT NULL,
            detail TEXT NOT NULL
        )""",
        """CREATE TABLE commitment_sources (
            source_id TEXT PRIMARY KEY,
            item_id TEXT NOT NULL REFERENCES commitments (id)
        )""",
        """CREATE TABLE commitment_candidates (
            id TEXT PRIMARY KEY,
            date TEXT NOT NULL,
            question_id TEXT NOT NULL,
            key TEXT NOT NULL,
            block_index INTEGER NOT NULL,
            block_sha256 TEXT NOT NULL,
            text TEXT NOT NULL,
            decision TEXT NOT NULL,
            created_at TEXT NOT NULL,
            decided_at TEXT
        )""",
    ),
    (
        """CREATE TABLE capacity_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            mode TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            trigger_reason TEXT NOT NULL
        )""",
        """CREATE TABLE intervention_events (
            event_id TEXT PRIMARY KEY,
            timestamp TEXT NOT NULL,
            checkin_slot INTEGER NOT NULL,
            detected_state TEXT NOT NULL,
            confidence_score REAL,
            intervention_id TEXT NOT NULL,
            user_response TEXT NOT NULL,
            execution_outcome TEXT NOT NULL,
            capacity_mode_at_event TEXT
        )""",
    ),
    (
        """CREATE TABLE seasons (
            id INTEGER PRIMARY KEY,
            label TEXT NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            season TEXT NOT NULL
        )""",
        """CREATE TABLE season_answers (
            question_key TEXT PRIMARY KEY,
            answer TEXT NOT NULL,
            answered_at TEXT NOT NULL
        )""",
        """CREATE TABLE sprints (
            id INTEGER PRIMARY KEY,
            season_id INTEGER NOT NULL REFERENCES seasons (id),
            date TEXT NOT NULL,
            minutes INTEGER NOT NULL,
            label TEXT NOT NULL,
            logged_at TEXT NOT NULL
        )""",
        """CREATE TABLE parked_projects (
            id INTEGER PRIMARY KEY,
            season_id INTEGER NOT NULL REFERENCES seasons (id),
            label TEXT NOT NULL,
            parked_at TEXT NOT NULL
        )""",
    ),
    (
        """CREATE TABLE micro_offers (
            id INTEGER PRIMARY KEY,
            item_id TEXT NOT NULL REFERENCES commitments (id),
            date TEXT NOT NULL,
            question_key TEXT NOT NULL,
            response TEXT NOT NULL,
            offered_at TEXT NOT NULL,
            UNIQUE (date, question_key)
        )""",
        """CREATE TABLE micro_plans (
            id INTEGER PRIMARY KEY,
            item_id TEXT,
            goal TEXT NOT NULL,
            state TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""",
        """CREATE TABLE micro_steps (
            plan_id INTEGER NOT NULL REFERENCES micro_plans (id),
            position INTEGER NOT NULL,
            action TEXT NOT NULL,
            minutes INTEGER NOT NULL,
            done_at TEXT,
            PRIMARY KEY (plan_id, position)
        )""",
    ),
    (
        """CREATE TABLE task_tags (
            item_id TEXT PRIMARY KEY REFERENCES commitments (id),
            type_id TEXT NOT NULL,
            method TEXT NOT NULL,
            tagged_at TEXT NOT NULL
        )""",
        """CREATE TABLE task_drops (
            id INTEGER PRIMARY KEY,
            item_id TEXT NOT NULL REFERENCES commitments (id),
            type_id TEXT NOT NULL,
            reason TEXT NOT NULL,
            dropped_at TEXT NOT NULL,
            UNIQUE (item_id, reason, dropped_at)
        )""",
        """CREATE TABLE type_questions (
            id INTEGER PRIMARY KEY,
            type_id TEXT NOT NULL,
            asked_at TEXT NOT NULL,
            reply TEXT,
            outcome TEXT NOT NULL
        )""",
        """CREATE TABLE task_type_state (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            counts_from TEXT NOT NULL,
            clean_slate_reset_count INTEGER NOT NULL
        )""",
    ),
)

ANSWER_COLUMNS = ("date, block_index, question_id, key, late, answer, "
                  "answer_sha256")


class StoreError(Exception):
    """Fail-closed error naming what failed, why, and the one fix."""

    def __init__(self, message, why, fix):
        super().__init__(f"{message} Why: {why} Fix: {fix}")


def database_path(answers_dir) -> Path:
    """Return the database path beside the answers files."""
    return Path(answers_dir) / loader.load_config().store.file_name


@contextlib.contextmanager
def transaction(conn):
    """Commit everything inside the block, or nothing."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def migrate(conn, steps=MIGRATIONS) -> int:
    """Run the missing schema steps in one transaction; return the version."""
    with transaction(conn):
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > len(steps):
            raise StoreError(
                f"the database is at version {version}, newer than this code.",
                "an older program could damage newer data.",
                "update this folder to the latest version and re-run.",
            )
        for step in steps[version:]:
            for statement in step:
                conn.execute(statement)
        conn.execute(f"PRAGMA user_version = {len(steps)}")
    return len(steps)


@contextlib.contextmanager
def connect(answers_dir):
    """Open the migrated database, and always close it."""
    path = database_path(answers_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(path, isolation_level=None)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        migrate(conn)
        try:
            yield conn
        finally:
            private_files.lock(answers_dir)


@contextlib.contextmanager
def read_only(answers_dir):
    """Open an existing database for reading without creating or writing it."""
    path = database_path(answers_dir)
    with contextlib.closing(sqlite3.connect(
            f"{path.resolve().as_uri()}?mode=ro",
            uri=True, isolation_level=None)) as conn:
        conn.row_factory = sqlite3.Row
        yield conn


# ------------------------------------------------------------ answer index


def _answer_rows(text, date):
    """Yield one validated row per answered question: the words that stand now.

    Earlier versions stay in the answers file. They are not indexed, so search
    never hands back words the person has changed.
    """
    latest = {block["key"]: block for block in ro.parse_answer_blocks(text)
              if block["kind"] in ("log", "skip")}
    changed = repair_amend.changed_keys(text)
    for key, block in latest.items():
        if block["kind"] == "log":
            answer = (repair_amend.effective_answer(text, key)["text"] if key in changed
                      else block["fragment"])
            yield CheckinAnswerRow(
                date=date,
                block_index=block["block_index"],
                question_id=block["question_id"],
                key=block["key"],
                late=block["late"],
                answer=answer,
                answer_sha256=hashlib.sha256(answer.encode()).hexdigest(),
            )


def _replace_date(conn, path):
    """Make one day's index match its answers file."""
    date = path.stem.removeprefix("answers-")
    conn.execute("DELETE FROM checkin_answers WHERE date = ?", (date,))
    rows = [row.model_dump() for row in _answer_rows(path.read_text("utf-8"), date)]
    conn.executemany(
        f"INSERT INTO checkin_answers ({ANSWER_COLUMNS}) VALUES (:date, "
        ":block_index, :question_id, :key, :late, :answer, :answer_sha256)",
        rows,
    )
    return len(rows)


def index_answers_file(answers_dir, path) -> int:
    """Index one day's answers file after a commit."""
    with connect(answers_dir) as conn, transaction(conn):
        return _replace_date(conn, Path(path))


def reindex(answers_dir) -> int:
    """Rebuild the whole answer index from the answers files."""
    files = [path for path in sorted(Path(answers_dir).glob("answers-*.md"))
             if _is_date(path.stem.removeprefix("answers-"))]
    with connect(answers_dir) as conn, transaction(conn):
        conn.execute("DELETE FROM checkin_answers")
        return sum(_replace_date(conn, path) for path in files)


def _is_date(text):
    try:
        return Date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


# ----------------------------------------------------------- named queries


def _first_day(days, today):
    if days < 1:
        raise StoreError(f"--days must be 1 or more, got {days}.",
                         "a window needs at least one day.", "pass --days 1 or more.")
    today = today or clock.now(ZoneInfo(loader.load_config().timezone)).date()
    return (today - timedelta(days=days - 1)).isoformat()


def _answers(answers_dir, tail, values):
    columns = ", ".join(f"a.{name.strip()}" for name in ANSWER_COLUMNS.split(","))
    with connect(answers_dir) as conn:
        rows = conn.execute(f"SELECT {columns} FROM checkin_answers a {tail}", values)
        return [CheckinAnswerRow(**{**dict(row), "late": bool(row["late"])})
                for row in rows]


def recent_answers(answers_dir, days=None, today=None):
    """Answers from the last days, newest first."""
    days = loader.load_config().store.queries.recent_answers_days if days is None else days
    return _answers(answers_dir, "WHERE a.date >= ? "
                    "ORDER BY a.date DESC, a.block_index DESC",
                    (_first_day(days, today),))


def answers_for_question(answers_dir, question_key, days=None, today=None):
    """Answers to one question from the last days, newest first."""
    keys = [q.key for phase in loader.load_registry().phases for q in phase.questions]
    if question_key not in keys:
        raise StoreError(f"unknown question key {question_key!r}.",
                         "keys come from the question registry.",
                         "use a key printed by python3 flow_runner.py --status.")
    if days is None:
        days = loader.load_config().store.queries.answers_for_question_days
    return _answers(answers_dir, "WHERE a.key = ? AND a.date >= ? "
                    "ORDER BY a.date DESC, a.block_index DESC",
                    (question_key, _first_day(days, today)))


def search_answers(answers_dir, text, limit=None):
    """Answers that contain every word in text, best match first."""
    queries = loader.load_config().store.queries
    limit = queries.search_answers_limit if limit is None else limit
    if not 1 <= limit <= queries.search_answers_max_limit:
        raise StoreError(
            f"--limit {limit} is outside 1 to {queries.search_answers_max_limit}.",
            "a short list is easier to use than a long one.",
            f"pass a --limit from 1 to {queries.search_answers_max_limit}.",
        )
    words = ['"' + word.replace('"', '""') + '"' for word in text.split()]
    if not words:
        raise StoreError("the search text is empty.", "there is nothing to look for.",
                         "pass at least one word.")
    return _answers(
        answers_dir,
        "JOIN checkin_answers_fts f ON f.rowid = a.id "
        "WHERE checkin_answers_fts MATCH ? "
        "ORDER BY f.rank, a.date DESC, a.block_index DESC LIMIT ?",
        (" ".join(words), limit),
    )


def main(argv=None) -> int:
    """Run one command and print its JSON."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers-dir", help="answers folder (default: configured)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init", help="create or update the database")
    commands.add_parser("reindex", help="rebuild the answer index")
    recent = commands.add_parser("recent-answers", help="answers from the last days")
    recent.add_argument("--days", type=int)
    one = commands.add_parser("answers-for-question", help="answers to one question")
    one.add_argument("key")
    one.add_argument("--days", type=int)
    search = commands.add_parser("search-answers", help="answers containing the words")
    search.add_argument("text")
    search.add_argument("--limit", type=int)
    args = parser.parse_args(argv)
    try:
        folder = ro.resolve_answers_dir(args.answers_dir)
        out = {"ok": True, "command": args.command}
        if args.command == "init":
            with connect(folder) as conn:
                out["version"] = conn.execute("PRAGMA user_version").fetchone()[0]
            out["database"] = str(database_path(folder))
            out["next_step"] = "python3 flow/store.py reindex"
        elif args.command == "reindex":
            out["indexed_answers"] = reindex(folder)
            out["next_step"] = "python3 flow/store.py recent-answers"
        else:
            if args.command == "recent-answers":
                rows = recent_answers(folder, args.days)
            elif args.command == "answers-for-question":
                rows = answers_for_question(folder, args.key, args.days)
            else:
                rows = search_answers(folder, args.text, args.limit)
            out["answers"] = [row.model_dump() for row in rows]
            out["next_step"] = ("Read the answers above." if rows else
                                "Nothing matched. If that looks wrong, run "
                                "python3 flow/store.py reindex.")
    except (StoreError, loader.SsotError, ro.ObligationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except (sqlite3.Error, OSError) as exc:
        print(f"REFUSED: the database could not be used ({exc}). Why: search needs "
              "it; your answers files are untouched. Fix: run python3 flow/store.py "
              "reindex.", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
