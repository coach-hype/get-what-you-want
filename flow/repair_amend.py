#!/usr/bin/env python3
"""Repair, overflow capture, and append-only amendment records.

What this is: a fail-closed record keeper for incomplete answers, stacked
overflow text, late additions, and corrections to an already logged answer.
Original answer bytes are never rewritten; an amendment is a new appended
record that names the exact target block and hash it replaces in effect.

Why it exists: answers are verbatim and append-only, but people add a missing
part, keep talking past the end of a question, or correct a word later. Those
moments must not be solved by editing history, filling future questions, or
dropping the current place.

Benefits: every repair keeps the original bytes, leaves flow position
untouched, and replays to one effective answer. Invalid amendments refuse with
one fix and write nothing. Overflow capture is held outside the answers file
until the person confirms it and the runner accepts it in order.

How to use:
  python3 flow/repair_amend.py --answers-dir DIR --date DATE effective [--key KEY]
  python3 flow/repair_amend.py --answers-dir DIR --date DATE position
  python3 flow/repair_amend.py --answers-dir DIR --date DATE repair-report
  python3 flow/repair_amend.py --answers-dir DIR --date DATE amend \\
    --key KEY --answer-file FILE --said-file FILE --reason TEXT --actor NAME \\
    [--slot SLOT] [--target-block N] [--target-sha256 SHA]
  python3 flow/repair_amend.py --answers-dir DIR --date DATE capture \\
    --source-key KEY --answer-file FILE [--target-hint KEY] [--actor NAME]
  python3 flow/repair_amend.py --answers-dir DIR --date DATE captures
  python3 flow/repair_amend.py --answers-dir DIR --date DATE apply-capture \\
    --capture-id ID --key KEY --confirm
Next step: run `effective` to verify the replay, then run the runner for the
current question. Portable: Python 3 + requirements.txt.
Attribution: adapted from Dan Koe, "How to fix your entire life in 1 day";
see ssot/registry.json _about.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import clock  # noqa: E402
import crisis  # noqa: E402
import registry as registry_mod  # noqa: E402
import reply_obligations as ro  # noqa: E402

REPAIR_AMEND_VERSION = "1.0.0"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
AMEND_HEADER_RE = re.compile(r"^#### amendment (\S+) (\S+) — (\{.*\})$")
REOPEN_HEADER_RE = re.compile(r"^#### reopen (\S+) (\S+) — (\{.*\})$")
CAPTURE_EVENT = "capture"


class RepairError(ro.ObligationError):
    """Fail-closed error naming what failed, why, and the one fix."""


def utc_now():
    return clock.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def amendment_in_said(new_text, said):
    """Check new_text against the person's whole message.

    Return (True, None) when new_text appears in said and stops only at a
    sentence end. Otherwise return (False, remainder): None means the words
    are not in said, and a string is what was left out after a cut-short stop.
    """
    target = crisis.plain(new_text)
    source = crisis.plain(said)
    if not target:
        return False, None
    places = []
    start = 0
    while True:
        at = source.find(target, start)
        if at < 0:
            break
        places.append(at)
        start = at + 1
    if not places:
        return False, None
    closers = "\"')]}"
    for at in places:
        rest = source[at + len(target):]
        if all(char in closers for char in rest):
            return True, None
        if target[-1] in ".!?" and rest.startswith(" "):
            return True, None
        if rest and rest[0] in ".!?" and (
            len(rest) == 1 or rest[1] == " "
        ):
            return True, None
    first = places[0] + len(target)
    return False, source[first:].strip()


def require_date(date):
    if not isinstance(date, str) or not DATE_RE.match(date):
        raise RepairError(
            f"invalid date {date!r}.",
            "dates name one answers file as YYYY-MM-DD.",
            "pass --date YYYY-MM-DD.",
        )
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError as exc:
        raise RepairError(
            f"invalid date {date!r}: {exc}.",
            "dates name one real answers file as YYYY-MM-DD.",
            "pass --date YYYY-MM-DD with a real calendar date.",
        ) from exc
    return date


def _answers_path(answers_dir, date):
    return Path(answers_dir).expanduser() / f"answers-{require_date(date)}.md"


def _read_answers(answers_dir, date):
    path = _answers_path(answers_dir, date)
    if not path.exists():
        raise RepairError(
            f"answers file not found: {path}.",
            "repair and amendment records attach to a real answers file.",
            f"run flow_runner.py --date {date} --next first, or pass the real answers directory.",
        )
    try:
        return path, path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise RepairError(
            f"cannot read answers file {path} (error: {exc}).",
            "repair never guesses bytes it cannot read verbatim.",
            "check permissions on the answers directory and retry.",
        ) from exc


def _question_map():
    registry = registry_mod.load_registry(HERE)
    out = {}
    order = []
    for phase in registry["phases"]:
        for question in phase["questions"]:
            out[question["key"]] = {
                "id": question["id"],
                "key": question["key"],
                "phase": phase["phase"],
                "slots": question.get("slots") or [],
            }
            order.append(question["key"])
    return out, order


def _require_question(key, *, hint=None):
    questions, _order = _question_map()
    if key not in questions:
        suffix = f" ({hint}: {', '.join(list(questions)[:5])}...)" if hint else ""
        raise RepairError(
            f"unknown question key {key!r}{suffix}.",
            "repairs and amendments may only address canonical registry questions.",
            "use a key from ssot/registry.json; run flow_runner.py --status for next_key.",
        )
    return questions[key]


def _parse_amendments(text):
    """Read appended amendment blocks in file order. Never edits them."""
    amendments = []
    headers = list(re.finditer(r"(?m)^#{3,4} .*$", text))
    for order, header_match in enumerate(
        [m for m in headers if m.group(0).startswith("#### amendment ")], 1
    ):
        start = header_match.start()
        next_headers = [m.start() for m in headers if m.start() > start]
        next_start = next_headers[0] if next_headers else len(text)
        chunk = text[start:next_start]
        first_line, sep, body = chunk.partition("\n")
        if not sep:
            raise RepairError(
                f"malformed amendment block at line {text[:start].count(chr(10)) + 1}.",
                "every amendment needs one metadata header and verbatim body text.",
                "restore the answers file from backup and re-apply the amendment.",
            )
        match = AMEND_HEADER_RE.match(first_line.rstrip("\r"))
        if not match:
            raise RepairError(
                f"malformed amendment header: {first_line[:80]!r}.",
                "every amendment header carries question id, key, and JSON metadata.",
                "restore the answers file and re-apply the amendment with flow/repair_amend.py.",
            )
        qid, key, raw_meta = match.groups()
        try:
            meta = json.loads(raw_meta)
        except json.JSONDecodeError as exc:
            raise RepairError(
                f"malformed amendment metadata for {key}: {exc}.",
                "metadata must be valid JSON so target and actor are exact.",
                "restore the answers file and re-apply the amendment.",
            ) from exc
        required = ("actor", "at", "field", "reason", "target_block", "target_sha256")
        missing = [name for name in required if not meta.get(name)]
        if missing:
            raise RepairError(
                f"amendment for {key} is missing metadata: {', '.join(missing)}.",
                "an amendment must name target, field, reason, actor, and time.",
                "re-apply the amendment with flow/repair_amend.py amend.",
            )
        amendments.append({
            "amendment_order": order,
            "amendment_id": f"amend:{order}:{sha256_text(first_line)[:12]}",
            "question_id": qid,
            "key": key,
            "target_block": int(meta["target_block"]),
            "target_sha256": meta["target_sha256"],
            "field": meta["field"],
            "reason": meta["reason"],
            "actor": meta["actor"],
            "at": meta["at"],
            "append": bool(meta.get("append", False)),
            "text": body.rstrip("\n").strip(),
            "header": first_line.rstrip("\r"),
        })
    return amendments


def _parse_reopens(text):
    """Read appended reopen records in file order."""
    reopens = []
    headers = list(re.finditer(r"(?m)^#{3,4} .*$", text))
    for header_match in headers:
        if not header_match.group(0).startswith("#### reopen "):
            continue
        match = REOPEN_HEADER_RE.match(header_match.group(0).rstrip("\r"))
        if not match:
            raise RepairError(
                f"malformed reopen header: {header_match.group(0)[:80]!r}.",
                "every reopen record names the question id, key, and JSON metadata.",
                "restore the answers file and re-run reopen with flow/repair_amend.py.",
            )
        qid, key, raw_meta = match.groups()
        try:
            meta = json.loads(raw_meta)
        except json.JSONDecodeError as exc:
            raise RepairError(
                f"malformed reopen metadata for {key}: {exc}.",
                "metadata must be valid JSON so target and actor are exact.",
                "restore the answers file and re-run reopen.",
            ) from exc
        required = ("actor", "at", "reason", "target_block", "target_sha256")
        missing = [name for name in required if not meta.get(name)]
        if missing:
            raise RepairError(
                f"reopen for {key} is missing metadata: {', '.join(missing)}.",
                "a reopen record must name target, reason, actor, and time.",
                "re-run reopen with flow/repair_amend.py.",
            )
        reopens.append({
            "question_id": qid,
            "key": key,
            "offset": header_match.start(),
            "target_block": int(meta["target_block"]),
            "target_sha256": meta["target_sha256"],
            "reason": meta["reason"],
            "actor": meta["actor"],
            "at": meta["at"],
        })
    return reopens


def _open_reopened_keys(text):
    """Keys whose latest closing block is older than their latest reopen."""
    closes = {}
    for match in re.finditer(r"(?m)^### \S+ (\S+) — .*$", text):
        closes[match.group(1)] = match.start()
    reopens = {}
    for record in _parse_reopens(text):
        reopens[record["key"]] = max(
            reopens.get(record["key"], -1), record["offset"]
        )
    return {
        key for key, offset in reopens.items()
        if offset > closes.get(key, -1)
    }


def _slot_coverage(question, answer_text):
    """Count slot sections in effective text formatted as [slot] blocks."""
    if not question.get("slots"):
        return None
    sections = {}
    current = None
    for line in (answer_text or "").splitlines():
        match = re.match(r"^\[([A-Za-z0-9_]+)\]\s*$", line.strip())
        if match:
            current = match.group(1)
            sections.setdefault(current, [])
        elif current is not None and line.strip():
            sections[current].append(line.strip())
    slots, remaining = [], []
    for spec in question["slots"]:
        count = len(sections.get(spec["name"], []))
        slots.append({
            "name": spec["name"], "label": spec["label"],
            "filled": count, "min": spec["min"], "max": spec["max"],
        })
        if count < spec["min"]:
            remaining.append(
                f"{spec['min'] - count} more {spec['name']} ({spec['label']})"
            )
    return {
        "slots": slots,
        "complete": not remaining,
        "remaining": remaining,
        "remaining_text": (
            "all slots full" if not remaining
            else "need " + " + ".join(remaining)
        ),
    }


def aggregate_effective_sha256(answers):
    """Canonical hash over effective answers, independent of list ordering."""
    rows = sorted(
        (
            {"key": item["key"], "effective_sha256": item["effective_sha256"]}
            for item in answers
        ),
        key=lambda row: row["key"],
    )
    return sha256_text(json.dumps(rows, sort_keys=True, separators=(",", ":")))


def _latest_block(blocks, key, kind=None):
    found = [
        block for block in blocks
        if block.get("key") == key and (kind is None or block.get("kind") == kind)
    ]
    return found[-1] if found else None


def changed_keys(text):
    """Return the keys of every answer that has an amendment."""
    return {amendment["key"] for amendment in _parse_amendments(text)}


def effective_answer(text, key):
    """Return the answer that stands now for one question, or None."""
    questions, _order = _question_map()
    blocks = ro.parse_answer_blocks(text)
    amendments = _parse_amendments(text)
    latest = None
    for block in blocks:
        if block.get("key") == key and block.get("kind") in ("log", "skip"):
            latest = block
    if latest is None or latest["kind"] == "skip":
        return None
    # A question we no longer ask is not in the registry, but its answer still counts.
    qid = questions[key]["id"] if key in questions else latest["question_id"]
    if not any(a["key"] == key for a in amendments):
        body = latest.get("fragment") or ""
        return {
            "id": qid,
            "key": key,
            "text": body,
            "original_sha256": sha256_text(body),
            "effective_sha256": sha256_text(body),
            "text_sha256": sha256_text(body),
            "original_block": latest["block_index"],
            "original_block_sha256": sha256_text(latest["raw"]),
            "amendments": [],
        }
    effective = latest.get("fragment") or ""
    applied = []
    for amendment in amendments:
        if amendment["key"] != key:
            continue
        if amendment["target_block"] < latest["block_index"]:
            # The answer was re-logged later; this earlier amendment stays in
            # history but is superseded by the newer verbatim log block.
            continue
        if amendment["target_block"] > latest["block_index"]:
            raise RepairError(
                f"amendment {amendment['amendment_id']} targets block "
                f"{amendment['target_block']} but the current answer block is "
                f"{latest['block_index']}.",
                "an amendment may only target a logged answer block that exists.",
                "re-read effective state and amend the current block instead.",
            )
        if amendment["target_sha256"] != sha256_text(latest["raw"]):
            raise RepairError(
                f"amendment {amendment['amendment_id']} target hash does not match block "
                f"{latest['block_index']}.",
                "an amendment must bind to the exact original bytes it changes.",
                "re-read effective state and use the current block sha256.",
            )
        if amendment["field"] != "whole":
            raise RepairError(
                f"amendment {amendment['amendment_id']} uses field {amendment['field']!r} "
                f"on a logged whole answer for {key}.",
                "a logged whole answer changes only through a whole-answer amendment, "
                "unless the question is reopened for a missing slot.",
                "amend the whole answer, or reopen and refill a missing slot.",
            )
        if amendment.get("append"):
            effective = (
                f"{effective} {amendment['text']}".strip()
                if effective else amendment["text"]
            )
        else:
            effective = amendment["text"]
        applied.append(amendment["amendment_id"])
    return {
        "id": qid,
        "key": key,
        "text": effective,
        "original_sha256": sha256_text(latest.get("fragment") or ""),
        "effective_sha256": sha256_text(effective),
        "original_block": latest["block_index"],
        "original_block_sha256": sha256_text(latest["raw"]),
        "amendments": applied,
        "text_sha256": sha256_text(effective),
    }


def _effective_partials(text, key):
    questions, _order = _question_map()
    q = questions[key]
    blocks = ro.parse_answer_blocks(text)
    amendments = [
        a for a in _parse_amendments(text)
        if a["key"] == key and a["field"].startswith("slot:")
    ]
    out = {}
    for block in blocks:
        if block.get("key") != key or block.get("kind") != "partial":
            continue
        slot = block.get("slot")
        fragment = block.get("fragment") or ""
        for amendment in amendments:
            if amendment["target_block"] != block["block_index"]:
                continue
            if amendment["field"] != f"slot:{slot}":
                raise RepairError(
                    f"amendment {amendment['amendment_id']} field does not match "
                    f"partial slot {slot!r}.",
                    "partial amendments must name their exact slot.",
                    "re-apply the amendment with --slot " + str(slot) + ".",
                )
            if amendment["target_sha256"] != sha256_text(block["raw"]):
                raise RepairError(
                    f"amendment {amendment['amendment_id']} target hash does not match "
                    f"partial block {block['block_index']}.",
                    "an amendment must bind to the exact original fragment bytes.",
                    "re-read effective state and use the current block sha256.",
                )
            if amendment.get("append"):
                fragment = (
                    f"{fragment} {amendment['text']}".strip()
                    if fragment else amendment["text"]
                )
            else:
                fragment = amendment["text"]
        out.setdefault(slot, []).append(fragment)
    return {
        "question_id": q["id"],
        "key": key,
        "slots": out,
        "effective_partials_sha256": sha256_text(json.dumps(out, sort_keys=True)),
    }


def effective_state(answers_dir, date):
    """Replay original records plus amendments and reopen records into state."""
    require_date(date)
    path = _answers_path(answers_dir, date)
    if path.exists():
        path, text = _read_answers(answers_dir, date)
    else:
        text = ""
    questions, order = _question_map()
    blocks = ro.parse_answer_blocks(text)
    reopened = _open_reopened_keys(text)
    done = {}
    for block in blocks:
        if block.get("kind") in ("log", "skip"):
            done[block["key"]] = {
                "id": block.get("question_id"),
                "skipped": block["kind"] == "skip",
            }
    for key in reopened:
        done.pop(key, None)
    answers = []
    partials = {}
    open_progress = {}
    for key in order:
        effective = effective_answer(text, key) if key in done or key in reopened else None
        if key in done and not done[key]["skipped"]:
            if effective:
                answers.append(effective)
        elif key in reopened and effective:
            effective = dict(effective)
            effective["open"] = True
            effective["reopened"] = True
            answers.append(effective)
            coverage = _slot_coverage(questions[key], effective["text"])
            if coverage is not None:
                open_progress[key] = coverage
        partial = _effective_partials(text, key)
        if partial["slots"]:
            partials[key] = partial
    next_info = {"next_id": None, "next_key": None}
    for key in order:
        if key not in done:
            next_info = {"next_id": questions[key]["id"], "next_key": key}
            break
    return {
        "ok": True,
        "repair_amend_version": REPAIR_AMEND_VERSION,
        "date": date,
        "source_file": str(path),
        "file_sha256": (
            hashlib.sha256(path.read_bytes()).hexdigest()
            if path.exists() else hashlib.sha256(b"").hexdigest()
        ),
        "position": {
            "done_keys": [key for key in order if key in done],
            "open_keys": [key for key in order if key in reopened],
            "next_id": next_info["next_id"],
            "next_key": next_info["next_key"],
        },
        "answers": answers,
        "partials": partials,
        "open_slot_progress": open_progress,
        "effective_answer_state_sha256": aggregate_effective_sha256(answers),
        "amendment_count": len(_parse_amendments(text)),
        "reopen_count": len(_parse_reopens(text)),
    }

def _amendment_block(qid, key, meta, new_text):
    header = f"#### amendment {qid} {key} — " + json.dumps(
        meta, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return f"\n{header}\n{new_text}\n"


def append_amendment(
    answers_dir,
    date,
    *,
    key,
    new_text,
    reason,
    actor,
    slot=None,
    target_block=None,
    target_sha256=None,
    append=False,
    said=None,
):
    """Append one amendment record. Refuses anything invalid without writing."""
    require_date(date)
    question = _require_question(key)
    if not isinstance(new_text, str) or not new_text.strip():
        raise RepairError(
            "empty amendment text.",
            "an amendment must carry the verbatim replacement words.",
            "pass --answer-file with the exact corrected text, then retry.",
        )
    if not isinstance(reason, str) or not reason.strip():
        raise RepairError(
            "amendment reason is missing.",
            "every amendment records why the change was made.",
            "pass --reason with one short sentence, then retry.",
        )
    if not isinstance(actor, str) or not actor.strip():
        raise RepairError(
            "amendment actor is missing.",
            "every amendment records who made the change.",
            "pass --actor NAME, then retry.",
        )
    if said is not None:
        ok, remainder = amendment_in_said(new_text, said)
        if not ok:
            fix = (
                "put every word of the new answer in --answer-file, exactly as said."
            )
            if remainder is None:
                raise RepairError(
                    f"amendment words are not theirs: {new_text.strip()!r} is not in what they said.",
                    "an amendment may only save words the person actually said.",
                    fix,
                )
            raise RepairError(
                f"amendment words are cut short; the words left out are {remainder!r}.",
                "an amendment may not stop partway through the person's sentence.",
                fix,
            )
    store = ro.ObligationStore(answers_dir)
    path = _answers_path(answers_dir, date)
    with store._locked():
        _path, text = _read_answers(answers_dir, date)
        blocks = ro.parse_answer_blocks(text)
        if slot is not None:
            names = [s["name"] for s in question["slots"]]
            if slot not in names:
                raise RepairError(
                    f"unknown slot {slot!r} for {question['id']} {key}.",
                    "slot amendments must name a slot of this question.",
                    "use one of: " + ", ".join(names) + ".",
                )
            if target_block is None:
                candidates = [
                    b for b in blocks
                    if b.get("key") == key and b.get("kind") == "partial"
                    and b.get("slot") == slot
                ]
                if not candidates:
                    raise RepairError(
                        f"no partial block for {key} slot {slot} to amend.",
                        "a slot amendment replaces one existing verbatim fragment.",
                        f"fill it with flow_runner.py --partial {key} --slot {slot}, "
                        "or amend the whole answer instead.",
                    )
                target = candidates[-1]
            else:
                target = next(
                    (b for b in blocks if b["block_index"] == int(target_block)),
                    None,
                )
                if (
                    target is None
                    or target.get("key") != key
                    or target.get("kind") != "partial"
                    or target.get("slot") != slot
                ):
                    raise RepairError(
                        f"target block {target_block} is not a partial for {key} slot {slot}.",
                        "slot amendments bind to the exact partial fragment block.",
                        "omit --target-block to choose the latest partial for that slot.",
                    )
            logged_whole = _latest_block(blocks, key, kind="log")
            if (logged_whole and logged_whole["block_index"] > target["block_index"]
                    and key not in _open_reopened_keys(text)):
                raise RepairError(
                    f"{key} is already logged as one whole answer.",
                    "changing one part now would leave the old words in that answer.",
                    f"write the full corrected answer to a file, then run amend --key {key} "
                    "without --slot.",
                )
            field = f"slot:{slot}"
            qid = target.get("question_id") or question["id"]
        else:
            target = None
            if target_block is not None:
                target = next(
                    (b for b in blocks if b["block_index"] == int(target_block)),
                    None,
                )
                if (
                    target is None
                    or target.get("key") != key
                    or target.get("kind") != "log"
                ):
                    raise RepairError(
                        f"target block {target_block} is not a logged answer for {key}.",
                        "whole-answer amendments bind to the exact logged answer block.",
                        "omit --target-block to choose the latest log for that key.",
                    )
            else:
                target = _latest_block(blocks, key, kind="log")
                if target is None:
                    raise RepairError(
                        f"no logged answer for {key} to amend.",
                        "an amendment changes an existing verbatim answer, never history that is absent.",
                        f"log the answer with flow_runner.py --log {key} first, "
                        "or capture overflow text instead.",
                    )
            field = "whole"
            qid = target.get("question_id") or question["id"]
        actual_sha = sha256_text(target["raw"])
        if target_sha256 is not None and target_sha256 != actual_sha:
            raise RepairError(
                f"target sha256 does not match block {target['block_index']}.",
                "an amendment binds to exact original bytes so it cannot hit a changed target.",
                "re-read effective state and pass the block sha256 it reports.",
            )
        if slot is not None:
            partials_now = _effective_partials(text, key)["slots"]
            # A replacement keeps the same slot count; min/max cannot be
            # reduced by an amendment because nothing is removed.
            if len(partials_now.get(slot, [])) == 0:
                raise RepairError(
                    f"slot {slot} has no fragments after replay.",
                    "a slot amendment replaces an existing fragment verbatim.",
                    "choose an existing fragment or fill the slot with --partial.",
                )
        slot_warning = None
        question_for_slot = _require_question(key)
        if slot is None and question_for_slot.get("slots"):
            coverage_text = new_text
            if append:
                existing = effective_answer(text, key)
                base_text = existing["text"] if existing else (
                    target.get("fragment") or ""
                )
                coverage_text = (
                    f"{base_text} {new_text}".strip()
                    if base_text else new_text
                )
            coverage = _slot_coverage(question_for_slot, coverage_text)
            if not coverage["complete"]:
                already_open = key in _open_reopened_keys(text)
                if not already_open:
                    raise RepairError(
                        f"amendment for {key} would drop required slots below "
                        f"minimum: {coverage['remaining_text']}.",
                        "a multi-part answer is never closed early or left below its minimum.",
                        f"run flow/repair_amend.py reopen --key {key} --reason TEXT --actor NAME "
                        "first, then amend; the question stays open and asks for the missing part.",
                    )
                slot_warning = coverage
        meta = {
            "actor": actor.strip(),
            "append": bool(append),
            "at": utc_now(),
            "field": field,
            "reason": reason.strip(),
            "target_block": target["block_index"],
            "target_sha256": actual_sha,
        }
        before = path.read_bytes()
        state_before = effective_state(answers_dir, date)["position"]
        block = _amendment_block(qid, key, meta, new_text.strip())
        try:
            with path.open("ab") as handle:
                if before and not before.endswith(b"\n"):
                    handle.write(b"\n")
                handle.write(block.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise RepairError(
                f"cannot append amendment to {path} (error: {exc}).",
                "amendments are append-only and need a writable answers file.",
                "check permissions on the answers directory and retry.",
            ) from exc
        after = path.read_bytes()
        if not after.startswith(before):
            raise RepairError(
                "internal guard: amendment changed earlier answer bytes.",
                "history is append-only and must never be rewritten.",
                "restore the answers file from backup and report this defect.",
            )
        state_after = effective_state(answers_dir, date)["position"]
        if state_before != state_after:
            raise RepairError(
                "internal guard: amendment moved flow position.",
                "a correction changes an effective answer, never the current place.",
                "restore the answers file from backup and report this defect.",
            )
        effective = effective_answer(path.read_text(encoding="utf-8"), key)
        amendment = _parse_amendments(path.read_text(encoding="utf-8"))[-1]
        receipt = {
            "ok": True,
            "amended": f"{qid} {key}" + (f" slot={slot}" if slot else ""),
            "append": bool(append),
            "amendment_id": amendment["amendment_id"],
            "target_block": target["block_index"],
            "target_sha256": actual_sha,
            "original_sha256": (
                effective["original_sha256"] if effective
                else sha256_text(target.get("fragment") or "")
            ),
            "effective_sha256": (
                effective["effective_sha256"] if effective
                else sha256_text(new_text.strip())
            ),
            "effective_answer_logged": bool(effective),
            "file": str(path),
            "file_sha256": hashlib.sha256(after).hexdigest(),
            "original_bytes_preserved": after.startswith(before),
            "position_before": state_before,
            "position_after": state_after,
            "position_unchanged": state_before == state_after,
            "question_open": bool(slot_warning),
            "slot_progress": slot_warning,
        }
    ro.index_answer(path)
    return receipt


def reopen_question(answers_dir, date, *, key, reason, actor):
    """Append a reopen record so a closed question is open again in replay."""
    require_date(date)
    question = _require_question(key)
    if not isinstance(reason, str) or not reason.strip():
        raise RepairError(
            "reopen reason is missing.",
            "every reopen records why the question is open again.",
            "pass --reason with one short sentence, then retry.",
        )
    if not isinstance(actor, str) or not actor.strip():
        raise RepairError(
            "reopen actor is missing.",
            "every reopen records who reopened the question.",
            "pass --actor NAME, then retry.",
        )
    store = ro.ObligationStore(answers_dir)
    path = _answers_path(answers_dir, date)
    with store._locked():
        _path, text = _read_answers(answers_dir, date)
        blocks = ro.parse_answer_blocks(text)
        closes = [
            b for b in blocks
            if b.get("key") == key and b.get("kind") in ("log", "skip")
        ]
        if not closes:
            raise RepairError(
                f"no logged or skipped answer for {key} to reopen.",
                "reopen only opens a question that already has a record.",
                f"run flow_runner.py --date {date} --next to ask {key} first.",
            )
        already_open = key in _open_reopened_keys(text)
        if already_open:
            raise RepairError(
                f"{key} is already open.",
                "reopen never duplicates an open question.",
                "answer it with flow_runner.py or amend it with flow/repair_amend.py amend.",
            )
        target = closes[-1]
        actual_sha = sha256_text(target["raw"])
        meta = {
            "actor": actor.strip(),
            "at": utc_now(),
            "reason": reason.strip(),
            "target_block": target["block_index"],
            "target_sha256": actual_sha,
        }
        before = path.read_bytes()
        state_before = effective_state(answers_dir, date)
        pos_before = state_before["position"]
        header = f"#### reopen {target.get('question_id') or question['id']} {key} — " + json.dumps(
            meta, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        block = f"\n{header}\n"
        try:
            with path.open("ab") as handle:
                if before and not before.endswith(b"\n"):
                    handle.write(b"\n")
                handle.write(block.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise RepairError(
                f"cannot append reopen record to {path} (error: {exc}).",
                "reopens are append-only and need a writable answers file.",
                "check permissions on the answers directory and retry.",
            ) from exc
        after = path.read_bytes()
        if not after.startswith(before):
            raise RepairError(
                "internal guard: reopen changed earlier answer bytes.",
                "history is append-only and must never be rewritten.",
                "restore the answers file from backup and report this defect.",
            )
        state_after = effective_state(answers_dir, date)
        pos_after = state_after["position"]
        if key not in pos_after["open_keys"]:
            raise RepairError(
                "internal guard: reopen record did not open the question.",
                "reopen must put the question back in open position.",
                "restore the answers file from backup and report this defect.",
            )
        effective = effective_answer(path.read_text(encoding="utf-8"), key)
        coverage = _slot_coverage(question, effective["text"]) if effective else None
        position_unchanged = pos_before == pos_after
        return {
            "ok": True,
            "reopened": f"{target.get('question_id') or question['id']} {key}",
            "target_block": target["block_index"],
            "target_sha256": actual_sha,
            "file": str(path),
            "file_sha256": hashlib.sha256(after).hexdigest(),
            "original_bytes_preserved": after.startswith(before),
            "position_before": pos_before,
            "position_after": pos_after,
            "position_unchanged": position_unchanged,
            "question_open": True,
            "next_key": pos_after["next_key"],
            "slot_progress": coverage,
            "remaining_text": (
                coverage["remaining_text"] if coverage else None
            ),
        }


def _capture_path(store, date):
    return store.state_dir / f"captures-{require_date(date)}.jsonl"


def _read_capture_events(store, date):
    path = _capture_path(store, date)
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise RepairError(
            f"cannot read overflow capture journal {path} (error: {exc}).",
            "overflow capture is append-only and must stay readable.",
            "check permissions on the answers directory and retry.",
        ) from exc
    events = []
    complete = data[: data.rfind(b"\n") + 1]
    for line in complete.decode("utf-8", errors="strict").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RepairError(
                f"damaged overflow capture journal {path}: {exc}.",
                "capture records must parse so no words are lost or misapplied.",
                "move the damaged capture journal aside and capture again.",
            ) from exc
        events.append(event)
    return events


def _append_capture_event(store, date, event):
    path = _capture_path(store, date)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, sort_keys=True, ensure_ascii=False) + "\n"
    try:
        with path.open("ab+") as handle:
            handle.seek(0)
            data = handle.read()
            complete = data.rfind(b"\n") + 1
            if complete != len(data):
                handle.truncate(complete)
            handle.write(line.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        raise RepairError(
            f"cannot write overflow capture journal {path} (error: {exc}).",
            "overflow text must be held durably outside the answers file.",
            "check permissions on the answers directory and retry.",
        ) from exc


def capture_overflow(answers_dir, date, *, source_key, raw_text, target_hint=None, actor="user"):
    """Hold stacked overflow verbatim outside the answers file and position."""
    require_date(date)
    _require_question(source_key)
    if target_hint is not None:
        _require_question(target_hint)
    if not isinstance(raw_text, str) or not raw_text.strip():
        raise RepairError(
            "empty overflow capture.",
            "overflow capture needs the verbatim extra words to hold.",
            "pass --answer-file with the extra words, then retry.",
        )
    store = ro.ObligationStore(answers_dir)
    capture_id = "cap_" + uuid.uuid4().hex[:16]
    event = {
        "event": CAPTURE_EVENT,
        "capture_id": capture_id,
        "date": date,
        "source_key": source_key,
        "target_hint": target_hint,
        "actor": actor,
        "at": utc_now(),
        "raw_text": raw_text,
        "raw_sha256": sha256_text(raw_text),
    }
    with store._locked():
        _append_capture_event(store, date, event)
    return {
        "ok": True,
        "captured": capture_id,
        "applied": False,
        "source_key": source_key,
        "target_hint": target_hint,
        "raw_sha256": event["raw_sha256"],
        "answers_file_written": False,
        "position_changed": False,
    }


def list_captures(answers_dir, date):
    require_date(date)
    store = ro.ObligationStore(answers_dir)
    events = _read_capture_events(store, date)
    applied = {
        e.get("capture_id") for e in events if e.get("event") == "applied"
    }
    captures = []
    for event in events:
        if event.get("event") != CAPTURE_EVENT:
            continue
        item = {
            "capture_id": event["capture_id"],
            "source_key": event["source_key"],
            "target_hint": event.get("target_hint"),
            "actor": event.get("actor"),
            "at": event["at"],
            "raw_text": event["raw_text"],
            "raw_sha256": event["raw_sha256"],
            "applied": event["capture_id"] in applied,
        }
        captures.append(item)
    return {"ok": True, "date": date, "captures": captures}


def apply_capture(answers_dir, date, *, capture_id, key, confirmed=False):
    """Apply one held capture through the runner, only on explicit confirmation."""
    require_date(date)
    _require_question(key)
    if not confirmed:
        raise RepairError(
            f"capture {capture_id} was not applied because confirmation is missing.",
            "overflow text is only a candidate answer; it never fills a slot by itself.",
            "show the verbatim candidate to the person, then re-run with --confirm.",
        )
    store = ro.ObligationStore(answers_dir)
    listing = list_captures(answers_dir, date)
    capture = next(
        (c for c in listing["captures"] if c["capture_id"] == capture_id),
        None,
    )
    if capture is None:
        raise RepairError(
            f"unknown capture {capture_id!r} for {date}.",
            "only a held overflow capture can be applied.",
            "run captures to list ids, then retry.",
        )
    if capture["applied"]:
        raise RepairError(
            f"capture {capture_id} was already applied.",
            "overflow capture applies at most once and never duplicates an answer.",
            "run flow_runner.py --status to see the current place.",
        )
    with store._locked():
        events = _read_capture_events(store, date)
        if any(
            e.get("capture_id") == capture_id
            and e.get("event") in ("applying", "applied")
            for e in events
        ):
            failed_after = any(
                e.get("capture_id") == capture_id and e.get("event") == "apply_failed"
                for e in events
            )
            if not failed_after:
                raise RepairError(
                    f"capture {capture_id} is already being applied.",
                    "overflow capture applies at most once.",
                    "wait for the running apply to finish, then check flow_runner.py --status.",
                )
        _append_capture_event(
            store, date,
            {"event": "applying", "capture_id": capture_id, "date": date,
             "key": key, "at": utc_now()},
        )
    state = effective_state(answers_dir, date)
    next_key = state["position"]["next_key"]
    if next_key is None:
        with store._locked():
            _append_capture_event(
                store, date,
                {"event": "apply_failed", "capture_id": capture_id, "date": date,
                 "key": key, "at": utc_now(), "reason": "day_complete"},
            )
        raise RepairError(
            f"day {date} is complete; capture {capture_id} has no open question.",
            "overflow capture may only answer the current exact question.",
            "leave it captured or amend an earlier answer instead.",
        )
    if key != next_key:
        with store._locked():
            _append_capture_event(
                store, date,
                {"event": "apply_failed", "capture_id": capture_id, "date": date,
                 "key": key, "at": utc_now(), "reason": "wrong_current_question"},
            )
        raise RepairError(
            f"capture {capture_id} cannot fill {key}; current question is {next_key}.",
            "overflow never auto-fills a future answer or violates order.",
            f"log {next_key} first, or leave the capture held for later.",
        )
    answer_path = _answers_path(answers_dir, date)
    before_sha = (
        hashlib.sha256(answer_path.read_bytes()).hexdigest()
        if answer_path.exists() else hashlib.sha256(b"").hexdigest()
    )
    env = dict(os.environ)
    env["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(Path(answers_dir).expanduser())
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", encoding="utf-8", dir=str(store.state_dir), delete=False
        ) as handle:
            handle.write(capture["raw_text"])
            tmp_path = handle.name
        proc = subprocess.run(
            [
                sys.executable,
                str(HERE / "flow_runner.py"),
                "--date", date,
                "--log", key,
                "--answer-file", tmp_path,
            ],
            env=env, capture_output=True, text=True,
        )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
    if proc.returncode != 0:
        with store._locked():
            _append_capture_event(
                store, date,
                {"event": "apply_failed", "capture_id": capture_id, "date": date,
                 "key": key, "at": utc_now(), "reason": "runner_refused"},
            )
        raise RepairError(
            f"runner refused capture {capture_id}: {proc.stderr.strip()}",
            "a held capture becomes an answer only when the runner accepts it.",
            "read the refusal fix, correct the target or text, then retry.",
        )
    try:
        receipt = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        with store._locked():
            _append_capture_event(
                store, date,
                {"event": "apply_failed", "capture_id": capture_id, "date": date,
                 "key": key, "at": utc_now(), "reason": "unreadable_receipt"},
            )
        raise RepairError(
            f"runner returned unreadable receipt for capture {capture_id}: {exc}",
            "every applied capture needs a verified hash receipt.",
            "run reconcile and inspect the answers file before retrying.",
        ) from exc
    after_sha = hashlib.sha256(answer_path.read_bytes()).hexdigest()
    with store._locked():
        _append_capture_event(
            store,
            date,
            {
                "event": "applied",
                "capture_id": capture_id,
                "date": date,
                "key": key,
                "at": utc_now(),
                "answers_sha256_before": before_sha,
                "answers_sha256_after": after_sha,
                "receipt_file_sha256": receipt.get("file_sha256"),
                "confirmed": True,
            },
        )
    return {
        "ok": True,
        "capture_id": capture_id,
        "applied_to": key,
        "confirmed": True,
        "receipt": receipt,
    }


def repair_report(answers_dir, date):
    """Name incomplete/invalid answer-file state with one fix per issue."""
    path, text = _read_answers(answers_dir, date)
    questions, order = _question_map()
    issues = []
    blocks = ro.parse_answer_blocks(text)
    seen = {}
    for block in blocks:
        key = block.get("key")
        if key not in questions:
            issues.append({
                "kind": "unknown_key",
                "key": key,
                "block": block["block_index"],
                "fix": "restore ssot/registry.json or correct this header by append-only amendment.",
            })
            continue
        if block["kind"] in ("log", "skip"):
            if key in seen:
                issues.append({
                    "kind": "duplicate_question_record",
                    "key": key,
                    "block": block["block_index"],
                    "fix": "run effective to inspect which record stands; never edit history.",
                })
            seen[key] = block["kind"]
    state = effective_state(answers_dir, date)
    for key, partial in state["partials"].items():
        if key in state["position"]["done_keys"]:
            continue
        q = questions[key]
        have = partial["slots"]
        for slot in q["slots"]:
            count = len(have.get(slot["name"], []))
            if count < slot["min"]:
                issues.append({
                    "kind": "incomplete_slot",
                    "key": key,
                    "slot": slot["name"],
                    "have": count,
                    "need": slot["min"],
                    "fix": f"ask only for the missing part, then log each verbatim with "
                           f"--partial {key} --slot {slot['name']}, then --log {key}.",
                })
    return {
        "ok": not issues,
        "repair_amend_version": REPAIR_AMEND_VERSION,
        "date": date,
        "source_file": str(path),
        "issues": issues,
        "original_bytes_preserved": True,
    }


def _needs_help(args):
    """True when the person's words, in either file, hold a crisis phrase."""
    return any(crisis.has_phrase(Path(name).read_text(encoding="utf-8"))
               for name in (args.answer_file, args.said_file)
               if name and Path(name).is_file())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("effective", "position", "repair-report", "amend", "reopen",
                 "capture", "captures", "apply-capture"),
    )
    parser.add_argument("--answers-dir", help="answers directory holding state")
    parser.add_argument("--date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--key", help="question key")
    parser.add_argument("--answer-file", help="verbatim text file")
    parser.add_argument(
        "--said-file",
        help="the person's whole message, exactly as they said it",
    )
    parser.add_argument("--reason", help="why the amendment is made")
    parser.add_argument("--actor", default="user", help="who made the amendment/capture")
    parser.add_argument("--slot", help="slot name for a partial-fragment amendment")
    parser.add_argument("--target-block", type=int)
    parser.add_argument("--target-sha256")
    parser.add_argument("--append", action="store_true",
                        help="add the words after the existing answer instead of replacing it")
    parser.add_argument("--source-key", help="question the overflow came after")
    parser.add_argument("--target-hint", help="question the overflow looked like")
    parser.add_argument("--capture-id")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args(argv)
    answers_dir = None
    try:
        answers_dir = ro.resolve_answers_dir(args.answers_dir)
        if not answers_dir.exists():
            raise RepairError(
                f"answers directory does not exist: {answers_dir}.",
                "repair and overflow records live beside the answers file.",
                "pass the real answers directory or create it first.",
            )
        if args.command == "effective":
            result = effective_state(answers_dir, args.date)
            if args.key:
                question = _require_question(args.key)
                path, text = _read_answers(answers_dir, args.date)
                result = {
                    "ok": True,
                    "date": args.date,
                    "key": args.key,
                    "question_id": question["id"],
                    "answer": effective_answer(text, args.key),
                    "partials": _effective_partials(text, args.key),
                    "position": result["position"],
                }
        elif args.command == "position":
            state = effective_state(answers_dir, args.date)
            result = {
                "ok": True,
                "date": args.date,
                "position": state["position"],
            }
        elif args.command == "repair-report":
            result = repair_report(answers_dir, args.date)
        elif args.command == "captures":
            result = list_captures(answers_dir, args.date)
        elif args.command == "amend":
            if not args.key or not args.answer_file:
                raise RepairError(
                    "--amend needs --key and --answer-file.",
                    "an amendment names the question and the verbatim new text.",
                    "pass both flags, then retry.",
                )
            if not args.said_file:
                raise RepairError(
                    "--amend needs --said-file.",
                    "a changed answer must be checked against the person's whole message.",
                    "pass --said-file with the person's whole words, then retry.",
                )
            if not args.reason:
                raise RepairError(
                    "--amend needs --reason.",
                    "every amendment records why it was made.",
                    "pass --reason with one short sentence, then retry.",
                )
            answer_path = Path(args.answer_file)
            if not answer_path.exists() or not answer_path.is_file():
                raise RepairError(
                    f"answer file not found: {answer_path}.",
                    "an amendment reads verbatim replacement text from a real file.",
                    "write the corrected words to a file and pass --answer-file.",
                )
            said_path = Path(args.said_file)
            if not said_path.exists() or not said_path.is_file():
                raise RepairError(
                    f"said file not found: {said_path}.",
                    "a changed answer must be checked against the person's whole message.",
                    "write the person's whole message to a file and pass --said-file.",
                )
            result = append_amendment(
                answers_dir,
                args.date,
                key=args.key,
                new_text=answer_path.read_text(encoding="utf-8"),
                reason=args.reason,
                actor=args.actor,
                slot=args.slot,
                target_block=args.target_block,
                target_sha256=args.target_sha256,
                append=args.append,
                said=said_path.read_text(encoding="utf-8"),
            )
        elif args.command == "reopen":
            if not args.key:
                raise RepairError(
                    "--reopen needs --key.",
                    "a reopen names the question to open again.",
                    "pass --key and --reason, then retry.",
                )
            if not args.reason:
                raise RepairError(
                    "--reopen needs --reason.",
                    "every reopen records why the question is open again.",
                    "pass --reason with one short sentence, then retry.",
                )
            result = reopen_question(
                answers_dir, args.date, key=args.key,
                reason=args.reason, actor=args.actor,
            )
        elif args.command == "capture":
            if not args.source_key or not args.answer_file:
                raise RepairError(
                    "--capture needs --source-key and --answer-file.",
                    "overflow capture names the question just answered and holds the extra text.",
                    "pass both flags, then retry.",
                )
            result = capture_overflow(
                answers_dir,
                args.date,
                source_key=args.source_key,
                raw_text=Path(args.answer_file).read_text(encoding="utf-8"),
                target_hint=args.target_hint,
                actor=args.actor,
            )
        else:
            if not args.capture_id or not args.key:
                raise RepairError(
                    "--apply-capture needs --capture-id and --key.",
                    "a held capture applies only to one named current question.",
                    "pass both flags and --confirm after showing the candidate.",
                )
            result = apply_capture(
                answers_dir,
                args.date,
                capture_id=args.capture_id,
                key=args.key,
                confirmed=args.confirm,
            )
    except (ro.ObligationError, registry_mod.RegistryError) as exc:
        if _needs_help(args):
            # Help is said even when the change itself is refused.
            if answers_dir is not None and answers_dir.exists():
                crisis.hold(answers_dir, args.date)
            print(json.dumps({"say": crisis.help_text(),
                              "next_action": crisis.action()}, indent=2))
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    if _needs_help(args):
        crisis.hold(answers_dir, args.date)
        result.update(say=crisis.help_text(), next_action=crisis.action())
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("ok", False) else 1


if __name__ == "__main__":
    sys.exit(main())
