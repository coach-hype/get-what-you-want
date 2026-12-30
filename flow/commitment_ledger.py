#!/usr/bin/env python3
"""NAME
  flow/commitment_ledger.py: one ledger for every commitment from a check-in.

PURPOSE
  What this is: a deterministic extractor and ledger for commitments in the
  person's local SQLite store, beside the answers files.
  Why it exists: a commitment said in a check-in is lost unless something
  files it, gives it a lane, and closes it only with proof.
  Benefits: each item is filed once with provenance to its check-in, sits in
  one lane, waits for approval when it acts outside the system, and closes
  only with a receipt. Stalled items are listed without extra pressure.

USAGE
  python3 flow/commitment_ledger.py [--answers-dir DIR] extract --date D --key K
  python3 flow/commitment_ledger.py [--answers-dir DIR] propose --date D --key K --text T
  python3 flow/commitment_ledger.py [--answers-dir DIR] candidates --date D
  python3 flow/commitment_ledger.py [--answers-dir DIR] assent --candidate-id ID --decision yes|no
  python3 flow/commitment_ledger.py [--answers-dir DIR] bind --item-id ID --lane LANE [--park-reason R] [--next-step T] [--due-at ISO] [--outside]
  python3 flow/commitment_ledger.py [--answers-dir DIR] approve --item-id ID --confirmed yes
  python3 flow/commitment_ledger.py [--answers-dir DIR] close --item-id ID --receipt-file FILE
  python3 flow/commitment_ledger.py [--answers-dir DIR] stalled
  python3 flow/commitment_ledger.py [--answers-dir DIR] list
  Every command prints one JSON object. Lanes, fields, marker, prompt, and
  the stall threshold come from the SSOT under commitments.

RECOMMENDED NEXT STEP
  Run: python3 flow/commitment_ledger.py list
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
import crisis  # noqa: E402
import reply_obligations as ro  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402  (first: it finds the Python that has the packages)
from rapidfuzz import fuzz  # noqa: E402
from ssot.models import CommitmentCandidateRow, CommitmentRow  # noqa: E402

ITEM_COLUMNS = (
    "id", "date", "question_id", "key", "block_index", "block_sha256",
    "slot", "item_index", "text", "normalized_text", "owner", "next_step",
    "state", "lane", "park_reason", "calendar_stopgap", "approval",
    "due_at", "last_moved_at", "stalled_at", "receipt",
)
CANDIDATE_COLUMNS = (
    "id", "date", "question_id", "key", "block_index", "block_sha256",
    "text", "decision", "created_at", "decided_at",
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class LedgerError(store.StoreError):
    """Fail-closed error naming what went wrong, why, and the one fix."""


def _one_line(value):
    return " ".join(str(value).split())


def _check_date(date):
    try:
        valid = Date.fromisoformat(date).isoformat() == date
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise LedgerError(
            f"date {date!r} is not YYYY-MM-DD.",
            "provenance uses a calendar date.",
            "pass --date as YYYY-MM-DD.",
        )
    return date


def _lane_names(config):
    lanes = config.commitments.lanes
    try:
        do_now, calendar, decide, park = lanes
    except ValueError as exc:
        raise LedgerError(
            f"commitments.lanes has {len(lanes)} names instead of four.",
            "lanes have a fixed order in the SSOT: do now, calendar, decide, park.",
            "set commitments.lanes to four names in the config.",
        ) from exc
    return do_now, calendar, decide, park


def check_lane(lane, park_reason):
    """Refuse a lane outside the SSOT or a park reason in the wrong lane."""
    config = loader.load_config()
    lanes = config.commitments.lanes
    do_now, calendar, decide, park = _lane_names(config)
    if lane not in lanes:
        raise LedgerError(
            f"unknown lane {lane!r}; lanes are {', '.join(lanes)}.",
            "every item sits in one lane from the SSOT.",
            f"pass --lane with one of: {', '.join(lanes)}.",
        )
    reason = "" if park_reason is None else str(park_reason).strip()
    if lane == park and not reason:
        raise LedgerError(
            f"lane {park!r} requires a park reason.",
            "a parked item carries the reason it was parked.",
            f"pass --park-reason with a short reason for lane {park!r}.",
        )
    if lane != park and reason:
        raise LedgerError(
            f"lane {lane!r} does not take a park reason.",
            "a park reason belongs only to the park lane.",
            f"remove --park-reason or bind the item to the {park!r} lane.",
        )


def normalize(text):
    """Lower-case, collapse spaces, drop a leading marker and trailing punctuation."""
    marker = loader.load_config().commitments.action_marker
    out = " ".join(str(text).lower().split())
    low_marker = " ".join(marker.lower().split())
    if low_marker and out.startswith(low_marker):
        out = out[len(low_marker):].strip()
    return out.rstrip(".!?,;:").strip()


def _now_dt(config, now=None):
    tz = ZoneInfo(config.timezone)
    if now is None:
        return clock.now(tz).replace(microsecond=0)
    if isinstance(now, str):
        try:
            now = datetime.fromisoformat(now)
        except ValueError as exc:
            raise LedgerError(
                f"now {now!r} is not an ISO-8601 time.",
                "stall checks compare against a real time.",
                "pass now as an ISO-8601 timestamp with an offset.",
            ) from exc
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    return now


def _parse_time(value, tz):
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise LedgerError(
            f"stored time {value!r} is not ISO-8601.",
            "every saved time is ISO-8601 text with an offset.",
            "repair the row or rebuild the store with python3 flow/store.py reindex.",
        ) from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    return parsed


def _validate_item(data):
    raw = dict(data)
    raw["calendar_stopgap"] = bool(raw.get("calendar_stopgap"))
    try:
        item = CommitmentRow.model_validate(raw)
    except ValueError as exc:
        raise LedgerError(
            f"a commitment row does not match its model ({_one_line(exc)}).",
            "every stored and new row is checked against the row model.",
            "repair the row or rebuild the store with python3 flow/store.py reindex.",
        ) from exc
    check_lane(item.lane, item.park_reason)
    return item


def _validate_candidate(data):
    try:
        return CommitmentCandidateRow.model_validate(dict(data))
    except ValueError as exc:
        raise LedgerError(
            f"a candidate row does not match its model ({_one_line(exc)}).",
            "every stored and new candidate is checked against the row model.",
            "repair the row or rebuild the store with python3 flow/store.py reindex.",
        ) from exc


def _insert_item(conn, item):
    data = item.model_dump()
    marks = ", ".join("?" for _ in ITEM_COLUMNS)
    conn.execute(
        f"INSERT INTO commitments ({', '.join(ITEM_COLUMNS)}) VALUES ({marks})",
        tuple(data[name] for name in ITEM_COLUMNS),
    )


def _update_item(conn, item):
    validated = _validate_item(item.model_dump())
    data = validated.model_dump()
    columns = [name for name in ITEM_COLUMNS if name != "id"]
    assignments = ", ".join(f"{name} = ?" for name in columns)
    conn.execute(
        f"UPDATE commitments SET {assignments} WHERE id = ?",
        tuple(data[name] for name in columns) + (validated.id,),
    )
    return validated


def _insert_candidate(conn, candidate):
    data = candidate.model_dump()
    marks = ", ".join("?" for _ in CANDIDATE_COLUMNS)
    conn.execute(
        f"INSERT INTO commitment_candidates ({', '.join(CANDIDATE_COLUMNS)}) "
        f"VALUES ({marks})",
        tuple(data[name] for name in CANDIDATE_COLUMNS),
    )


def _add_event(conn, item_id, event, at, detail):
    conn.execute(
        "INSERT INTO commitment_events (item_id, event, at, detail) "
        "VALUES (?, ?, ?, ?)",
        (item_id, event, at, detail),
    )


def _get_item(conn, item_id):
    row = conn.execute(
        "SELECT * FROM commitments WHERE id = ?", (item_id,)
    ).fetchone()
    if row is None:
        raise LedgerError(
            f"no commitment item with id {item_id!r}.",
            "item ids come from the ledger.",
            "run python3 flow/commitment_ledger.py list to see item ids.",
        )
    return _validate_item(dict(row))


def _answers_file(answers_dir, date):
    _check_date(date)
    return Path(answers_dir) / f"answers-{date}.md"


def _last_log_block(answers_dir, date, key):
    path = _answers_file(answers_dir, date)
    try:
        text = path.read_text("utf-8")
    except OSError as exc:
        raise LedgerError(
            f"cannot read answers file {path} ({exc}).",
            "commitments come only from a logged answer.",
            f"log the answer first with flow_runner.py --date {date} --log {key}.",
        ) from exc
    blocks = ro.parse_answer_blocks(text)
    logs = [block for block in blocks
            if block["kind"] == "log" and block["key"] == key]
    if not logs:
        raise LedgerError(
            f"no logged answer for key {key!r} on {date} in {path}.",
            "commitments come only from a logged answer.",
            f"log the answer first with flow_runner.py --date {date} --log {key}.",
        )
    return blocks, logs[-1]


def _strip_marker(text, marker):
    stripped = str(text).strip()
    if marker and stripped.startswith(marker):
        stripped = stripped[len(marker):].strip()
    return stripped


def _sources_for(config, blocks, log_block, key):
    marker = config.commitments.action_marker
    sources = []
    before = [block for block in blocks
              if block["kind"] == "partial"
              and block["block_index"] < log_block["block_index"]]
    for field in config.commitments.structured_fields:
        if field.key != key:
            continue
        for block in before:
            if block["key"] == key and block["slot"] == field.slot:
                text = _strip_marker(block["fragment"], marker)
                if text:
                    sources.append({
                        "text": text,
                        "block": block,
                        "slot": field.slot,
                        "item_index": 0,
                    })
    index = 0
    for line in log_block["fragment"].splitlines():
        lead = line.lstrip()
        if lead.startswith(marker):
            rest = lead[len(marker):].strip()
            if rest:
                sources.append({
                    "text": rest,
                    "block": log_block,
                    "slot": "",
                    "item_index": index,
                })
                index += 1
    return sources


def _source_id(date, key, block_sha256, slot, item_index, candidate_id=None):
    parts = [date, key, block_sha256, slot, str(item_index)]
    if candidate_id is not None:
        parts.append(str(candidate_id))
    return ro.sha256_text("|".join(parts))


def _matches_any(text, markers):
    low = str(text).lower()
    for marker in markers or ():
        phrase = str(marker).strip().lower()
        if not phrase:
            continue
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", low):
            return True
    return False


def _matches_outward(text, words):
    low = str(text).lower()
    for word in words or ():
        phrase = str(word).strip().lower()
        if not phrase:
            continue
        if re.search(
            rf"(?<!\w){re.escape(phrase)}(?:s|es|ed|ing)?(?!\w)", low
        ):
            return True
    return False


def _file_one(conn, config, *, date, question_id, key, block_index,
              block_sha256, slot, item_index, text, now_iso, do_now_lane,
              candidate_id=None):
    source_id = _source_id(
        date, key, block_sha256, slot, item_index, candidate_id=candidate_id
    )
    known = conn.execute(
        "SELECT item_id FROM commitment_sources WHERE source_id = ?",
        (source_id,),
    ).fetchone()
    if known:
        item_row = conn.execute(
            "SELECT * FROM commitments WHERE id = ?", (known["item_id"],)
        ).fetchone()
        existing = _validate_item(dict(item_row)) if item_row else None
        return "known", existing, source_id
    normalized = normalize(text)
    threshold = config.commitments.dedupe_threshold
    duplicate = None
    best_score = -1
    rows = conn.execute(
        "SELECT * FROM commitments WHERE state IN ('open', 'stalled') "
        "ORDER BY date, id"
    ).fetchall()
    for row in rows:
        existing = _validate_item(dict(row))
        score = fuzz.token_set_ratio(normalized, existing.normalized_text)
        if score >= threshold and score > best_score:
            best_score = score
            duplicate = existing
    if duplicate:
        existing = duplicate
        conn.execute(
            "INSERT INTO commitment_sources (source_id, item_id) VALUES (?, ?)",
            (source_id, existing.id),
        )
        return "duplicate", existing, source_id
    _do_now, _calendar, decide_lane, _park = _lane_names(config)
    lane = (
        decide_lane
        if _matches_any(normalized, config.commitments.vague_markers)
        else do_now_lane
    )
    approval = (
        "waiting"
        if _matches_outward(normalized, config.commitments.outward_action_words)
        else "not_needed"
    )
    row = CommitmentRow(
        id="item-" + source_id[:16],
        date=date,
        question_id=question_id,
        key=key,
        block_index=block_index,
        block_sha256=block_sha256,
        slot=slot,
        item_index=item_index,
        text=text,
        normalized_text=normalized,
        owner=config.person.name,
        next_step=text,
        state="open",
        lane=lane,
        park_reason="",
        calendar_stopgap=False,
        approval=approval,
        due_at=None,
        last_moved_at=now_iso,
        stalled_at=None,
        receipt=None,
    )
    check_lane(row.lane, row.park_reason)
    validated = _validate_item(row.model_dump())
    _insert_item(conn, validated)
    conn.execute(
        "INSERT INTO commitment_sources (source_id, item_id) VALUES (?, ?)",
        (source_id, validated.id),
    )
    _add_event(conn, validated.id, "created", now_iso, source_id)
    return "added", validated, source_id


def extract(answers_dir, date, key, now=None):
    """File new commitments from one logged answer, with provenance."""
    config = loader.load_config()
    do_now, calendar, decide, park = _lane_names(config)
    blocks, log_block = _last_log_block(answers_dir, date, key)
    sources = _sources_for(config, blocks, log_block, key)
    # Words about ending or hurting a life are never a to-do.
    if any(crisis.has_phrase(text) for text in
           [log_block["fragment"], *(source["text"] for source in sources)]):
        sources = []
    now_iso = _now_dt(config, now).isoformat()
    added = []
    duplicates = []
    already_filed = 0
    with store.connect(answers_dir) as conn, store.transaction(conn):
        for source in sources:
            block = source["block"]
            block_sha256 = ro.sha256_text(block["raw"])
            outcome, item, _source = _file_one(
                conn, config,
                date=date,
                question_id=block["question_id"],
                key=key,
                block_index=block["block_index"],
                block_sha256=block_sha256,
                slot=source["slot"],
                item_index=source["item_index"],
                text=source["text"],
                now_iso=now_iso,
                do_now_lane=do_now,
            )
            if outcome == "known":
                already_filed += 1
            elif outcome == "duplicate":
                duplicates.append({"text": source["text"],
                                   "item_id": item.id})
            else:
                added.append(item.model_dump())
    next_step = (
        "Run python3 flow/commitment_ledger.py list to see the ledger."
        if added or duplicates else
        "Run python3 flow/commitment_ledger.py candidates --date "
        f"{date} to ask about proposed commitments."
    )
    return {
        "ok": True,
        "command": "extract",
        "added": added,
        "duplicates": duplicates,
        "already_filed": already_filed,
        "next_step": next_step,
    }


def propose(answers_dir, date, key, text, now=None):
    """Store a pending candidate for one proposed commitment."""
    config = loader.load_config()
    cleaned = (text or "").strip()
    if not cleaned:
        raise LedgerError(
            "the proposed text is empty.",
            "a candidate carries the words to ask about.",
            "pass --text with the proposed commitment.",
        )
    if crisis.has_phrase(cleaned):
        raise LedgerError(
            "these words are a crisis, not a commitment.",
            "help comes before any to-do.",
            "say the help text from python3 flow_runner.py --next.",
        )
    _blocks, log_block = _last_log_block(answers_dir, date, key)
    block_sha256 = ro.sha256_text(log_block["raw"])
    normalized = normalize(cleaned)
    candidate_id = "cand-" + ro.sha256_text(
        f"{date}|{key}|{block_sha256}|{normalized}"
    )[:16]
    now_iso = _now_dt(config, now).isoformat()
    with store.connect(answers_dir) as conn, store.transaction(conn):
        row = conn.execute(
            "SELECT * FROM commitment_candidates WHERE id = ?",
            (candidate_id,),
        ).fetchone()
        if row is None:
            candidate = _validate_candidate(CommitmentCandidateRow(
                id=candidate_id,
                date=date,
                question_id=log_block["question_id"],
                key=key,
                block_index=log_block["block_index"],
                block_sha256=block_sha256,
                text=cleaned,
                decision="pending",
                created_at=now_iso,
                decided_at=None,
            ).model_dump())
            _insert_candidate(conn, candidate)
        else:
            candidate = _validate_candidate(dict(row))
    ask = config.commitments.assent_prompt.replace("{item}", candidate.text)
    return {
        "ok": True,
        "command": "propose",
        "candidate": candidate.model_dump(),
        "ask": ask,
        "next_step": (
            "Ask the person the ask line, then record yes or no with "
            f"python3 flow/commitment_ledger.py assent --candidate-id "
            f"{candidate.id} --decision yes."
        ),
    }


def candidates(answers_dir, date):
    """List pending candidates for one date, oldest first, each with its ask."""
    _check_date(date)
    config = loader.load_config()
    tz = ZoneInfo(config.timezone)
    with store.connect(answers_dir) as conn:
        rows = conn.execute(
            "SELECT * FROM commitment_candidates "
            "WHERE date = ? AND decision = 'pending'",
            (date,),
        ).fetchall()
    pending = [_validate_candidate(dict(row)) for row in rows]
    pending.sort(key=lambda item: (_parse_time(item.created_at, tz), item.id))
    listed = []
    for candidate in pending:
        data = candidate.model_dump()
        data["ask"] = config.commitments.assent_prompt.replace(
            "{item}", candidate.text
        )
        listed.append(data)
    next_step = (
        "Ask each ask line, then record the reply with "
        "python3 flow/commitment_ledger.py assent."
        if listed else
        "Nothing is pending for this date; run python3 flow/commitment_ledger.py "
        "list to see the ledger."
    )
    return {
        "ok": True,
        "command": "candidates",
        "date": date,
        "candidates": listed,
        "next_step": next_step,
    }


def _candidate_source_id(candidate):
    return _source_id(
        candidate.date, candidate.key, candidate.block_sha256, "assent", 0,
        candidate_id=candidate.id,
    )


def _tag_suggestion(answers_dir, text):
    """Return suggest for text through a guarded lazy import, or None."""
    try:
        import task_types
        return task_types.suggest(text)
    except Exception:
        return None


def assent(answers_dir, candidate_id, decision, now=None):
    """Record yes or no for one candidate; only yes files an item."""
    if decision not in ("yes", "no"):
        raise LedgerError(
            f"unknown decision {decision!r}.",
            "a candidate decision is yes or no.",
            "pass --decision yes or --decision no.",
        )
    config = loader.load_config()
    do_now, calendar, decide, park = _lane_names(config)
    now_iso = _now_dt(config, now).isoformat()
    with store.connect(answers_dir) as conn, store.transaction(conn):
        row = conn.execute(
            "SELECT * FROM commitment_candidates WHERE id = ?",
            (candidate_id,),
        ).fetchone()
        if row is None:
            raise LedgerError(
                f"no candidate with id {candidate_id!r}.",
                "candidate ids come from propose or candidates.",
                "run python3 flow/commitment_ledger.py candidates --date DATE.",
            )
        candidate = _validate_candidate(dict(row))
        if candidate.decision == decision:
            item = None
            duplicate = False
            if decision == "yes":
                source_id = _candidate_source_id(candidate)
                link = conn.execute(
                    "SELECT item_id FROM commitment_sources WHERE source_id = ?",
                    (source_id,),
                ).fetchone()
                if link:
                    found = conn.execute(
                        "SELECT * FROM commitments WHERE id = ?",
                        (link["item_id"],),
                    ).fetchone()
                    item = _validate_item(dict(found)) if found else None
            result = {
                "ok": True,
                "command": "assent",
                "candidate": candidate.model_dump(),
                "item": item.model_dump() if item else None,
                "duplicate": duplicate,
                "next_step": (
                    "Run python3 flow/commitment_ledger.py list to see the ledger."
                    if decision == "yes" else
                    "Nothing was filed; run python3 flow/commitment_ledger.py "
                    f"candidates --date {candidate.date} to see pending ones."
                ),
            }
            if decision == "yes":
                text = (item.text if item is not None else candidate.text)
                suggestion = _tag_suggestion(answers_dir, text)
                if suggestion is not None:
                    result["tag_suggestion"] = suggestion
            return result
        if candidate.decision != "pending":
            raise LedgerError(
                f"candidate {candidate_id} already has decision "
                f"{candidate.decision!r}.",
                "a candidate decision is final.",
                f"keep the {candidate.decision!r} decision; run "
                f"python3 flow/commitment_ledger.py candidates --date "
                f"{candidate.date} to see pending ones.",
            )
        item = None
        duplicate = False
        if decision == "yes":
            outcome, filed, _source = _file_one(
                conn, config,
                date=candidate.date,
                question_id=candidate.question_id,
                key=candidate.key,
                block_index=candidate.block_index,
                block_sha256=candidate.block_sha256,
                slot="assent",
                item_index=0,
                text=candidate.text,
                now_iso=now_iso,
                do_now_lane=do_now,
                candidate_id=candidate.id,
            )
            item = filed
            duplicate = outcome == "duplicate"
        updated = _validate_candidate(candidate.model_copy(update={
            "decision": decision, "decided_at": now_iso,
        }).model_dump())
        conn.execute(
            "UPDATE commitment_candidates SET decision = ?, decided_at = ? "
            "WHERE id = ?",
            (updated.decision, updated.decided_at, updated.id),
        )
        candidate = updated
    result = {
        "ok": True,
        "command": "assent",
        "candidate": candidate.model_dump(),
        "item": item.model_dump() if item else None,
        "duplicate": duplicate,
        "next_step": (
            "Run python3 flow/commitment_ledger.py list to see the filed item."
            if decision == "yes" else
            "Nothing was filed; run python3 flow/commitment_ledger.py candidates "
            f"--date {candidate.date} to see pending ones."
        ),
    }
    if decision == "yes":
        text = (item.text if item is not None else candidate.text)
        suggestion = _tag_suggestion(answers_dir, text)
        if suggestion is not None:
            result["tag_suggestion"] = suggestion
    return result


def _check_due_at(value):
    text = (value or "").strip()
    if not text:
        raise LedgerError(
            "due date is empty.",
            "a due date is a calendar date or an ISO-8601 time with an offset.",
            "remove --due-at or pass an ISO date.",
        )
    try:
        if Date.fromisoformat(text).isoformat() == text:
            return text
    except ValueError:
        pass
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise LedgerError(
            f"due date {value!r} is not ISO-8601.",
            "due dates are compared with now when items stall.",
            "pass --due-at as YYYY-MM-DD or an ISO-8601 timestamp with an offset.",
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise LedgerError(
            f"due date {value!r} has no offset.",
            "times are saved as ISO-8601 text with an offset.",
            "pass --due-at with an offset, for example "
            "2026-12-31T17:00:00-05:00.",
        )
    return text


def bind(answers_dir, item_id, lane, park_reason="", next_step=None,
         due_at=None, outside=False, now=None):
    """Put an item in one lane and move its clock."""
    config = loader.load_config()
    do_now, calendar, decide, park = _lane_names(config)
    reason = "" if park_reason is None else park_reason.strip()
    check_lane(lane, reason)
    now_iso = _now_dt(config, now).isoformat()
    if due_at is not None:
        due_at = _check_due_at(due_at)
    if next_step is not None:
        next_step = next_step.strip()
        if not next_step:
            raise LedgerError(
                "next_step is empty.",
                "every item carries one clear next step.",
                "pass a non-empty --next-step or leave it out.",
            )
    with store.connect(answers_dir) as conn, store.transaction(conn):
        item = _get_item(conn, item_id)
        updates = {
            "lane": lane,
            "park_reason": reason,
            "calendar_stopgap": lane == calendar,
            "last_moved_at": now_iso,
        }
        if next_step is not None:
            updates["next_step"] = next_step
        if due_at is not None:
            updates["due_at"] = due_at
        if outside:
            updates["approval"] = "waiting"
        if item.state == "stalled":
            updates["state"] = "open"
            updates["stalled_at"] = None
        updated = _update_item(
            conn, _validate_item(item.model_copy(update=updates).model_dump())
        )
    return {
        "ok": True,
        "command": "bind",
        "item": updated.model_dump(),
        "next_step": (
            "Run python3 flow/commitment_ledger.py list to see the updated item."
        ),
    }


def approve(answers_dir, item_id, confirmed, now=None):
    """Move a waiting outside action to approved after a yes."""
    if confirmed != "yes":
        raise LedgerError(
            f"approval was not confirmed, got {confirmed!r}.",
            "an outside action waits until the person confirms with yes.",
            "re-run approve with --confirmed yes.",
        )
    with store.connect(answers_dir) as conn, store.transaction(conn):
        item = _get_item(conn, item_id)
        if item.approval == "approved":
            updated = item
        elif item.approval != "waiting":
            raise LedgerError(
                f"item {item_id} is not waiting for approval "
                f"(approval is {item.approval!r}).",
                "only an item marked --outside waits for approval.",
                "run python3 flow/commitment_ledger.py bind --item-id "
                f"{item_id} --lane LANE --outside first.",
            )
        else:
            updated = _update_item(
                conn,
                _validate_item(item.model_copy(
                    update={"approval": "approved"}
                ).model_dump()),
            )
    return {
        "ok": True,
        "command": "approve",
        "item": updated.model_dump(),
        "next_step": (
            "Run python3 flow/commitment_ledger.py close --item-id "
            f"{item_id} --receipt-file FILE when the action has a receipt."
        ),
    }


def _receipt_error(problem):
    return LedgerError(
        f"receipt is not valid: {problem}.",
        "an item closes only with a stored message receipt or owner "
        "confirmation receipt.",
        "pass a JSON object with confirmed true, message_id and text_sha256, "
        "or source owner, confirmed_by, confirmed_at with an offset, and this "
        "item_id.",
    )


def _load_receipt(path, item_id):
    file_path = Path(path)
    try:
        raw = file_path.read_text("utf-8")
    except OSError as exc:
        raise LedgerError(
            f"cannot read receipt file {file_path} ({exc}).",
            "a close reads a stored receipt file.",
            "write the receipt JSON to a file and pass --receipt-file.",
        ) from exc
    try:
        receipt = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise _receipt_error(f"the file is not JSON ({_one_line(exc)})")
    if not isinstance(receipt, dict):
        raise _receipt_error("the file is not a JSON object")
    if "source" in receipt:
        allowed = {"source", "confirmed_by", "confirmed_at", "item_id"}
        extra = sorted(set(receipt) - allowed)
        if extra:
            raise _receipt_error(
                f"unexpected fields {', '.join(extra)} on an owner receipt"
            )
        if receipt.get("source") != "owner":
            raise _receipt_error("source is not owner")
        confirmed_by = receipt.get("confirmed_by")
        if not isinstance(confirmed_by, str) or not confirmed_by.strip():
            raise _receipt_error("confirmed_by is empty")
        confirmed_at = receipt.get("confirmed_at")
        if not isinstance(confirmed_at, str):
            raise _receipt_error("confirmed_at is missing")
        try:
            when = datetime.fromisoformat(confirmed_at)
        except ValueError:
            raise _receipt_error("confirmed_at is not ISO-8601")
        if when.tzinfo is None or when.utcoffset() is None:
            raise _receipt_error("confirmed_at has no offset")
        if receipt.get("item_id") != item_id:
            raise _receipt_error("item_id does not match this item")
        return receipt, "owner"
    allowed = {"confirmed", "message_id", "text_sha256", "channel"}
    extra = sorted(set(receipt) - allowed)
    if extra:
        raise _receipt_error(f"unexpected fields {', '.join(extra)}")
    if receipt.get("confirmed") is not True:
        raise _receipt_error("confirmed is not true")
    message_id = receipt.get("message_id")
    if not isinstance(message_id, str) or not message_id.strip():
        raise _receipt_error("message_id is empty")
    text_sha256 = receipt.get("text_sha256")
    if not isinstance(text_sha256, str) or not SHA256_RE.match(text_sha256):
        raise _receipt_error("text_sha256 is not 64 lower-case hex characters")
    if "channel" in receipt:
        channel = receipt["channel"]
        if not isinstance(channel, str) or not channel.strip():
            raise _receipt_error("channel is empty")
    return receipt, "message"


def close(answers_dir, item_id, receipt_file, now=None):
    """Close an item only with a valid stored receipt."""
    config = loader.load_config()
    now_iso = _now_dt(config, now).isoformat()
    with store.connect(answers_dir) as conn, store.transaction(conn):
        item = _get_item(conn, item_id)
        receipt, kind = _load_receipt(receipt_file, item_id)
        receipt_text = json.dumps(
            receipt, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )
        if item.state == "closed":
            if item.receipt == receipt_text:
                return {
                    "ok": True,
                    "command": "close",
                    "item": item.model_dump(),
                    "unchanged": True,
                    "next_step": (
                        "Run python3 flow/commitment_ledger.py list to see the "
                        "ledger."
                    ),
                }
            raise LedgerError(
                f"item {item_id} is already closed with a different receipt.",
                "a closed item keeps the receipt that closed it.",
                "pass the receipt that closed it, or run python3 "
                "flow/commitment_ledger.py list to inspect the item.",
            )
        if item.approval == "waiting":
            raise LedgerError(
                f"item {item_id} is waiting for approval.",
                "an outside action closes only after approval.",
                f"run python3 flow/commitment_ledger.py approve --item-id "
                f"{item_id} --confirmed yes first.",
            )
        updated = _update_item(
            conn,
            _validate_item(item.model_copy(update={
                "state": "closed", "receipt": receipt_text,
            }).model_dump()),
        )
        _add_event(conn, item_id, "closed", now_iso, kind)
    return {
        "ok": True,
        "command": "close",
        "item": updated.model_dump(),
        "unchanged": False,
        "next_step": "Run python3 flow/commitment_ledger.py list to see the ledger.",
    }


def _due_passed(due_at, now_dt, tz):
    try:
        due_date = Date.fromisoformat(due_at)
    except ValueError:
        pass
    else:
        return due_date < now_dt.astimezone(tz).date()
    try:
        due_dt = datetime.fromisoformat(due_at)
    except ValueError:
        return False
    if due_dt.tzinfo is None:
        due_dt = due_dt.replace(tzinfo=tz)
    return due_dt < now_dt


def stalled(answers_dir, now=None):
    """Flag open items that stalled, then list all stalled items oldest first."""
    config = loader.load_config()
    tz = ZoneInfo(config.timezone)
    threshold = config.commitments.commitment_stall_days
    now_dt = _now_dt(config, now)
    now_iso = now_dt.isoformat()
    newly_stalled = []
    with store.connect(answers_dir) as conn, store.transaction(conn):
        rows = conn.execute(
            "SELECT * FROM commitments WHERE state IN ('open', 'stalled')"
        ).fetchall()
        items = [_validate_item(dict(row)) for row in rows]
        for item in items:
            if item.state != "open":
                continue
            moved = _parse_time(item.last_moved_at, tz)
            is_due = bool(item.due_at and _due_passed(item.due_at, now_dt, tz))
            is_old = now_dt - moved >= timedelta(days=threshold)
            if is_due or is_old:
                _update_item(
                    conn,
                    item.model_copy(update={
                        "state": "stalled", "stalled_at": now_iso,
                    }),
                )
                newly_stalled.append(item.id)
        stalled_rows = conn.execute(
            "SELECT * FROM commitments WHERE state = 'stalled'"
        ).fetchall()
        found = [_validate_item(dict(row)) for row in stalled_rows]
    for item_id in newly_stalled:
        try:
            import task_types
            task_types.drop(answers_dir, item_id, "stalled",
                            dropped_at=now_iso)
        except Exception:
            pass
    found.sort(key=lambda item: (_parse_time(item.last_moved_at, tz), item.id))
    next_step = (
        "Carry one stalled item into the next check-in as a two-minute "
        "micro-action offer."
        if found else
        "No items are stalled; run python3 flow/commitment_ledger.py list to see "
        "the ledger."
    )
    return {
        "ok": True,
        "command": "stalled",
        "items": [item.model_dump() for item in found],
        "count": len(found),
        "next_step": next_step,
    }


def honest_start(answers_dir, item_id, now=None):
    """Stamp an honest start on an item and turn a stalled item back to open."""
    config = loader.load_config()
    now_iso = _now_dt(config, now).isoformat()
    with store.connect(answers_dir) as conn, store.transaction(conn):
        item = _get_item(conn, item_id)
        updates = {"last_moved_at": now_iso}
        if item.state == "stalled":
            updates["state"] = "open"
            updates["stalled_at"] = None
        updated = _update_item(
            conn,
            _validate_item(item.model_copy(update=updates).model_dump()),
        )
        _add_event(conn, item_id, "honest_start", now_iso, "micro_sequence")
    return {
        "ok": True,
        "command": "honest_start",
        "item": updated.model_dump(),
        "next_step": "Run python3 flow/commitment_ledger.py list to see the ledger.",
    }


def list_items(answers_dir):
    """List every ledger item, newest first."""
    config = loader.load_config()
    tz = ZoneInfo(config.timezone)
    with store.connect(answers_dir) as conn:
        rows = conn.execute("SELECT * FROM commitments").fetchall()
    items = [_validate_item(dict(row)) for row in rows]
    items.sort(
        key=lambda item: (
            item.date, _parse_time(item.last_moved_at, tz), item.id,
        ),
        reverse=True,
    )
    return {
        "ok": True,
        "command": "list",
        "items": [item.model_dump() for item in items],
        "count": len(items),
        "next_step": (
            "Run python3 flow/commitment_ledger.py stalled to check for items "
            "that have not moved."
        ),
    }


def main(argv=None) -> int:
    """Run one command and print its JSON."""
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--answers-dir", help="answers folder (default: configured)")
    commands = parser.add_subparsers(dest="command", required=True)

    one = commands.add_parser("extract", help="file commitments from a logged answer")
    one.add_argument("--date", required=True)
    one.add_argument("--key", required=True)

    one = commands.add_parser("propose", help="store a pending commitment candidate")
    one.add_argument("--date", required=True)
    one.add_argument("--key", required=True)
    one.add_argument("--text", required=True)

    one = commands.add_parser("candidates", help="list pending candidates for a date")
    one.add_argument("--date", required=True)

    one = commands.add_parser("assent", help="record yes or no for a candidate")
    one.add_argument("--candidate-id", required=True)
    one.add_argument("--decision", required=True)

    one = commands.add_parser("bind", help="put an item in one lane")
    one.add_argument("--item-id", required=True)
    one.add_argument("--lane", required=True)
    one.add_argument("--park-reason", default="")
    one.add_argument("--next-step")
    one.add_argument("--due-at")
    one.add_argument("--outside", action="store_true")

    one = commands.add_parser("approve", help="approve an outside action")
    one.add_argument("--item-id", required=True)
    one.add_argument("--confirmed", required=True)

    one = commands.add_parser("close", help="close an item with a receipt")
    one.add_argument("--item-id", required=True)
    one.add_argument("--receipt-file", required=True)

    commands.add_parser("stalled", help="flag and list stalled items")
    commands.add_parser("list", help="list every ledger item")
    args = parser.parse_args(argv)
    try:
        folder = ro.resolve_answers_dir(args.answers_dir)
        if args.command == "extract":
            out = extract(folder, args.date, args.key)
        elif args.command == "propose":
            out = propose(folder, args.date, args.key, args.text)
        elif args.command == "candidates":
            out = candidates(folder, args.date)
        elif args.command == "assent":
            out = assent(folder, args.candidate_id, args.decision)
        elif args.command == "bind":
            out = bind(
                folder, args.item_id, args.lane,
                park_reason=args.park_reason,
                next_step=args.next_step,
                due_at=args.due_at,
                outside=args.outside,
            )
        elif args.command == "approve":
            out = approve(folder, args.item_id, args.confirmed)
        elif args.command == "close":
            out = close(folder, args.item_id, args.receipt_file)
        elif args.command == "stalled":
            out = stalled(folder)
        else:
            out = list_items(folder)
    except (LedgerError, store.StoreError, loader.SsotError,
            ro.ObligationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError) as exc:
        print(
            f"REFUSED: the ledger could not be used ({_one_line(exc)}). "
            "Why: the answers folder or store could not be read. "
            "Fix: check the answers folder and run python3 flow/commitment_ledger.py list.",
            file=sys.stderr,
        )
        return 1
    except Exception as exc:
        print(
            f"REFUSED: the ledger could not be used ({_one_line(exc)}). "
            "Why: the store could not be read or written. "
            "Fix: check the answers folder and run python3 flow/commitment_ledger.py list.",
            file=sys.stderr,
        )
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
