#!/usr/bin/env python3
"""Durable reply obligations, outbox, reconciler, and delivery gate.

What this is: the durable guarantee that every accepted Get What You Want
input or commit ends in exactly one of four replies:
  - prompt         (an exact registry question or slot ask/log instruction)
  - confirmation   (acknowledgement of a commit/status)
  - refusal        (a refusal with exactly one fix)
  - explicit_close (day complete or phase complete)

Why it exists: flow_runner.py commits answers to the append-only answers file
before it can print a receipt. If the process dies after that commit, or a
commit hook fires twice, the person can be left without the owed reply or can
receive it twice. This module records durable receipts, obligations, an outbox,
and exactly-once delivery effects, and its reconciler rebuilds missing state
from receipts and answers-file commit blocks without ever rewriting the
answers file.

How to use:
  python3 flow/reply_obligations.py --answers-dir DIR reconcile
  python3 flow/reply_obligations.py --answers-dir DIR deliver
  python3 flow/reply_obligations.py --answers-dir DIR outbox
  python3 flow/reply_obligations.py --answers-dir DIR hook
  from reply_obligations import ObligationStore, record_turn, record_refusal
State lives in <answers_dir>/.reply-obligations (override with
GET_WHAT_YOU_WANT_OBLIGATIONS_DIR). The answers file is never modified by
reconciliation or delivery. Portable: Python 3 + requirements.txt.
One next step: run `python3 flow/reply_obligations.py --answers-dir DIR reconcile`.
"""
from __future__ import annotations

import argparse
import copy
import fcntl
import hashlib
import json
import os
import re
import sys
import uuid
from contextlib import contextmanager
from datetime import timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import clock  # noqa: E402
import dialogue_state as dialogue_state_mod  # noqa: E402
import private_files  # noqa: E402
import registry as registry_mod  # noqa: E402
from ssot import loader  # noqa: E402

REPLY_OBLIGATION_VERSION = "1.0.0"
STATE_DIR_NAME = ".reply-obligations"
STATE_DIR_ENV = "GET_WHAT_YOU_WANT_OBLIGATIONS_DIR"
CONFIRMATIONS_FILE = "confirmations.json"
REPLY_KINDS = ("prompt", "confirmation", "refusal", "explicit_close")
CONFIRMATION_OUTCOMES = frozenset(
    {
        "answer_logged",
        "partial_logged",
        "question_skipped",
        "nudge_already_sent",
    }
)
CLOSE_ACTION_TYPES = frozenset({"complete", "phase_complete", "crisis"})
QUESTION_ACTION_TYPES = frozenset({"ask", "log"})

ANSWER_FILE_RE = re.compile(r"^answers-(\d{4}-\d{2}-\d{2})\.md$")
BLOCK_SPLIT_RE = re.compile(r"(?m)(?=^### |^#### partial |^#### nudge |^#### amendment |^#### reopen )")
LOG_HEADER_RE = re.compile(r"^### (\S+) (\S+) — (.+)$")
PARTIAL_HEADER_RE = re.compile(
    r"^#### partial (\S+) (\S+) slot=(\S+) — actual (.+?)(?:\s+\(late\))?$"
)
NUDGE_HEADER_RE = re.compile(r"^#### nudge (\S+) — (.+?)(?:\s+\(late\))?$")


class ObligationError(Exception):
    """Fail-closed error naming what failed, why, and the one fix."""

    def __init__(self, message, why, fix):
        super().__init__(f"{message} Why: {why} Fix: {fix}")
        self.message = message
        self.why = why
        self.fix = fix


def utc_now():
    return clock.now(timezone.utc).replace(microsecond=0).isoformat()


def canonical_json(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_json(obj):
    return sha256_text(canonical_json(obj))


def obligation_id_for(receipt_id):
    return "obl_" + sha256_text(receipt_id)


def make_input_receipt_id(date, mode):
    stamp = utc_now().replace(":", "").replace("-", "").replace("+", "_")
    return (
        f"input:{date or 'nodate'}:{mode}:{stamp}:"
        f"{os.getpid()}:{uuid.uuid4().hex[:12]}"
    )


def index_answer(path):
    """Copy a committed answer into the search index.

    The answers file is already saved and stays the authority, so a failure
    here is one stderr line. It never changes the receipt or the exit code.
    """
    try:
        import store
        store.index_answers_file(path.parent, path)
        return True
    except (Exception, SystemExit) as exc:
        print(f"WARNING: the answer is saved, but the search index was not "
              f"updated ({exc}). Fix: python3 flow/store.py reindex", file=sys.stderr)
        return False


def parse_answer_blocks(text):
    """Return ordered answers-file event blocks with exact raw text."""
    parts = BLOCK_SPLIT_RE.split(text)
    blocks = []
    for part in parts:
        first_line = part.split("\n", 1)[0]
        if not (
            first_line.startswith("### ")
            or first_line.startswith("#### partial ")
            or first_line.startswith("#### nudge ")
            or first_line.startswith("#### amendment ")
            or first_line.startswith("#### reopen ")
        ):
            continue
        blocks.append(_parse_block(part, len(blocks) + 1))
    return [block for block in blocks if block is not None]


def _parse_block(raw, block_index):
    # Canonicalize trailing newlines so a later append (which inserts a blank
    # separator line before the next block) never changes an earlier block's
    # deterministic receipt identity.
    raw = raw.rstrip("\n") + "\n"
    first_line, _, body = raw.partition("\n")
    if first_line.startswith("#### amendment ") or first_line.startswith("#### reopen "):
        # Amendments and reopen records are append-only control records, not
        # commits or obligations. They stay out of the commit-block list so
        # earlier block hashes and receipt ids stay stable.
        return None
    if first_line.startswith("#### partial "):
        match = PARTIAL_HEADER_RE.match(first_line.rstrip())
        if not match:
            return None
        qid, key, slot, _actual = match.groups()
        return {
            "block_index": block_index,
            "kind": "partial",
            "question_id": qid,
            "key": key,
            "slot": slot,
            "late": first_line.rstrip().endswith("(late)"),
            "raw": raw,
            "fragment": body.strip(),
        }
    if first_line.startswith("#### nudge "):
        match = NUDGE_HEADER_RE.match(first_line.rstrip())
        if not match:
            return None
        key, _actual = match.groups()
        return {
            "block_index": block_index,
            "kind": "nudge",
            "question_id": None,
            "key": key,
            "slot": None,
            "late": first_line.rstrip().endswith("(late)"),
            "raw": raw,
            "fragment": body.strip(),
        }
    match = LOG_HEADER_RE.match(first_line.rstrip())
    if not match:
        return None
    qid, key, rest = match.groups()
    if rest.lower().startswith("skipped"):
        kind = "skip"
    else:
        kind = "log"
    return {
        "block_index": block_index,
        "kind": kind,
        "question_id": qid,
        "key": key,
        "slot": None,
        "late": rest.rstrip().endswith("(late)"),
        "raw": raw,
        "fragment": body.strip(),
    }


def candidate_from_block(date, block):
    """Stable receipt metadata for one answers-file commit block.

    Raw answer/fragment text is deliberately never stored in a receipt.
    """
    raw = block["raw"]
    block_sha = sha256_text(raw)
    return {
        "receipt_id": f"commit:{date}:{block['block_index']}:{block_sha}",
        "date": date,
        "commit_kind": block["kind"],
        "question_id": block.get("question_id"),
        "key": block["key"],
        "slot": block.get("slot"),
        "late": bool(block.get("late")),
        "block_index": block["block_index"],
        "block_sha256": block_sha,
    }


def answer_commit_candidates(path):
    path = Path(path)
    match = ANSWER_FILE_RE.match(path.name)
    if not match:
        return None, [], []
    date = match.group(1)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ObligationError(
            f"cannot read answers file {path} (error: {exc}).",
            "obligations rebuild from answers-file commit receipts and "
            "cannot read a commit file.",
            "check permissions on the answers directory and re-run reconcile.",
        )
    blocks = parse_answer_blocks(text)
    candidates = [candidate_from_block(date, block) for block in blocks]
    return date, blocks, candidates


def latest_commit_identity(path, date):
    """Return the deterministic receipt identity of the last commit block."""
    _date, _blocks, candidates = answer_commit_candidates(path)
    if not candidates:
        raise ObligationError(
            f"no commit block found in {path}.",
            "a committed answer must leave an answers-file block receipt.",
            "restore the answers file and re-run the runner.",
        )
    candidate = dict(candidates[-1])
    if candidate["date"] != date:
        raise ObligationError(
            f"commit block date {candidate['date']!r} does not match {date!r}.",
            "receipt identities must bind to the answers file they came from.",
            "use the date named by the answers filename and re-run.",
        )
    return candidate


def parse_refusal_text(text):
    """Split a REFUSED line into code/message/why/one fix."""
    final = " ".join(str(text).strip().split())
    body = final
    if body.startswith("REFUSED:"):
        body = body[len("REFUSED:"):].strip()
    why_idx = body.find("Why:")
    fix_idx = body.find("Fix:")
    markers = [idx for idx in (why_idx, fix_idx) if idx != -1]
    if not markers:
        raise ObligationError(
            f"refusal has no Fix clause: {final!r}.",
            "every refusal must end with exactly one fix.",
            "build refusals as 'REFUSED: <problem>. Why: <why>. Fix: <one fix>.'",
        )
    first = min(markers)
    message = body[:first].strip()
    rest = body[first:]
    if why_idx == first:
        rest = rest[len("Why:"):].strip()
        if "Fix:" in rest:
            why, fix = rest.split("Fix:", 1)
        else:
            raise ObligationError(
                f"refusal has no Fix clause: {final!r}.",
                "every refusal must end with exactly one fix.",
                "add 'Fix: <one fix>' to the refusal line.",
            )
    else:
        why, fix = "", rest[len("Fix:"):]
        fix, extra = (fix.split("Why:", 1) + [""])[:2] if "Why:" in fix else (fix, "")
        why = extra
    why = why.strip()
    fix = fix.strip()
    if not message:
        message = "input refused"
    if not why:
        why = "the runner fails closed on invalid or unsafe input."
    if not fix:
        raise ObligationError(
            f"refusal has an empty Fix clause: {final!r}.",
            "every refusal must end with exactly one concrete fix.",
            "name the exact correction after 'Fix:' and re-run.",
        )
    one_line = f"REFUSED: {message} Why: {why} Fix: {fix}"
    if one_line.count("Fix:") != 1:
        raise ObligationError(
            f"refusal must carry exactly one fix, got: {one_line!r}.",
            "multiple fixes make the next action ambiguous.",
            "keep one problem and one concrete Fix clause.",
        )
    return {
        "code": "refused",
        "message": message,
        "why": why,
        "fix": fix,
        "one_line": one_line,
    }


def classify_turn_envelope(envelope):
    """Classify a validated turn envelope into one reply kind."""
    if not isinstance(envelope, dict):
        raise ObligationError(
            "turn envelope is not an object.",
            "every accepted turn must end in a prompt, confirmation, "
            "refusal with one fix, or explicit close.",
            "compose the reply with dialogue_state.compose_turn_envelope().",
        )
    action = envelope.get("next_action")
    action_type = action.get("type") if isinstance(action, dict) else None
    if action_type in CLOSE_ACTION_TYPES:
        return "explicit_close"
    if envelope.get("outcome") in CONFIRMATION_OUTCOMES:
        return "confirmation"
    if action_type in QUESTION_ACTION_TYPES:
        return "prompt"
    raise ObligationError(
        f"turn envelope outcome {envelope.get('outcome')!r} with next_action "
        f"{action_type!r} is not a prompt, confirmation, refusal, or explicit close.",
        "the delivery gate only accepts the four closed reply endings.",
        "recompose the turn envelope from dialogue_state and ssot/registry.json.",
    )


def validate_reply(reply, *, registry=None):
    """Delivery gate: fail closed unless reply is one valid closed ending."""
    if not isinstance(reply, dict):
        raise ObligationError(
            "reply is not a JSON object.",
            "the delivery gate emits only structured reply records.",
            "build the reply with record_turn() or record_refusal().",
        )
    if reply.get("reply_version") != REPLY_OBLIGATION_VERSION:
        raise ObligationError(
            f"unsupported reply version {reply.get('reply_version')!r}.",
            "only versioned reply records pass the delivery gate.",
            f"use reply_version {REPLY_OBLIGATION_VERSION!r}.",
        )
    for field in ("obligation_id", "receipt_id"):
        if not isinstance(reply.get(field), str) or not reply[field].strip():
            raise ObligationError(
                f"reply is missing {field}.",
                "every delivery effect binds to one durable obligation and receipt.",
                "build the reply from a persisted receipt.",
            )
    kind = reply.get("reply_kind")
    if kind not in REPLY_KINDS:
        raise ObligationError(
            f"unknown reply kind {kind!r}.",
            "every accepted input or commit ends in a prompt, confirmation, "
            "refusal with one fix, or explicit close.",
            "use one of: " + ", ".join(REPLY_KINDS) + ".",
        )
    if kind == "refusal":
        refusal = reply.get("refusal")
        if not isinstance(refusal, dict):
            raise ObligationError(
                "refusal reply has no refusal block.",
                "a refusal must name the problem, why, and exactly one fix.",
                "record refusals with record_refusal().",
            )
        for field in ("code", "message", "why", "fix"):
            if not isinstance(refusal.get(field), str) or not refusal[field].strip():
                raise ObligationError(
                    f"refusal is missing {field}.",
                    "a refusal must name the problem, why, and exactly one fix.",
                    "record refusals with record_refusal().",
                )
        one_line = refusal.get("one_line")
        if not isinstance(one_line, str) or one_line.count("Fix:") != 1:
            raise ObligationError(
                "refusal does not carry exactly one Fix clause.",
                "every refusal must end with one concrete fix.",
                "build refusals with parse_refusal_text().",
            )
        if reply.get("turn_envelope") is not None:
            raise ObligationError(
                "refusal reply also carries a turn envelope.",
                "each reply has exactly one closed ending.",
                "omit turn_envelope on refusal replies.",
            )
        return True
    envelope = reply.get("turn_envelope")
    if not isinstance(envelope, dict):
        raise ObligationError(
            f"{kind} reply has no turn_envelope.",
            "prompt, confirmation, and explicit_close replies use the "
            "COA-1408 turn envelope.",
            "record the turn with record_turn().",
        )
    try:
        dialogue_state_mod.validate_turn_envelope(envelope, registry=registry)
    except dialogue_state_mod.DialogueStateError as exc:
        raise ObligationError(
            f"turn envelope failed validation: {exc.message}",
            exc.why,
            exc.fix,
        )
    expected = classify_turn_envelope(envelope)
    if kind != expected:
        raise ObligationError(
            f"reply kind {kind!r} does not match envelope outcome "
            f"{expected!r}.",
            "the delivery gate classifies every envelope from its one next action.",
            "recompute reply_kind with classify_turn_envelope().",
        )
    return True


def _slot_progress_from_counts(partials_counts, question):
    if not question.get("slots"):
        return None
    have = partials_counts.get(question["key"], {})
    slots = []
    remaining = []
    for spec in question["slots"]:
        count = have.get(spec["name"], 0)
        slots.append(
            {
                "name": spec["name"],
                "label": spec["label"],
                "filled": count,
                "min": spec["min"],
                "max": spec["max"],
            }
        )
        if count < spec["min"]:
            remaining.append(
                f"{spec['min'] - count} more {spec['name']} ({spec['label']})"
            )
    return {
        "slots": slots,
        "complete": not remaining,
        "remaining": remaining,
        "remaining_text": (
            "all slots full"
            if not remaining
            else "need " + " + ".join(remaining)
        ),
    }


class RecoveryBuilder:
    """Rebuild an owed commit reply by replaying an answers-file prefix.

    Replay is read-only. It derives position from the exact blocks in the file
    up to and including the commit block, so recovery never rolls back or
    rewrites an answer and later commits do not alter an earlier owed turn.
    """

    def __init__(self, base_dir=None):
        self.registry = registry_mod.load_registry(base_dir or HERE)
        self.config, self.config_path = registry_mod.load_config(base_dir or HERE)
        self.schedule = registry_mod.schedule_config(self.config, self.registry)
        self.phases = registry_mod.phases_with_schedule(
            self.registry, self.schedule
        )
        self.counts = registry_mod.derive_counts(self.registry)
        self.entries = []
        for phase in self.phases:
            pid = phase["phase"]
            label = phase.get("label", pid)
            for question in phase["questions"]:
                self.entries.append((pid, label, question))
        self.by_key = {
            question["key"]: (pid, label, question)
            for pid, label, question in self.entries
        }

    def _state_after(self, date, prefix_blocks):
        done = {}
        partials_counts = {}
        for block in prefix_blocks:
            kind = block["kind"]
            if kind in ("log", "skip"):
                done[block["key"]] = {
                    "id": block.get("question_id"),
                    "skipped": kind == "skip",
                }
            elif kind == "partial":
                by_slot = partials_counts.setdefault(block["key"], {})
                by_slot[block["slot"]] = by_slot.get(block["slot"], 0) + 1
        next_info = {
            "date": date,
            "phase": None,
            "next_id": None,
            "next_key": None,
            "next_question": None,
        }
        for pid, label, question in self.entries:
            if question["key"] not in done:
                next_info = {
                    "date": date,
                    "phase": pid,
                    "phase_label": label,
                    "next_id": question["id"],
                    "next_key": question["key"],
                    "scheduled": question.get("scheduled") or "",
                    "next_question": question["question"],
                }
                progress = _slot_progress_from_counts(
                    partials_counts, question
                )
                if progress:
                    next_info["slot_progress"] = progress
                break
        state = dialogue_state_mod.build_dialogue_state(
            date=date,
            timezone=self.schedule["timezone"],
            questions_version=self.registry.get("version"),
            phases=self.phases,
            done=done,
            next_info=next_info,
            counts=self.counts,
            warnings=[],
            registry=self.registry,
        )
        return state, partials_counts

    def build_envelope(self, date, prefix_blocks):
        if not prefix_blocks:
            raise ObligationError(
                "cannot rebuild an owed turn from an empty block prefix.",
                "commit recovery needs the commit block and its answers-file prefix.",
                "re-run reconcile against the answers file that holds the commit.",
            )
        target = prefix_blocks[-1]
        state, partials_counts = self._state_after(date, prefix_blocks)
        kind = target["kind"]
        key = target["key"]
        qid = target.get("question_id")
        late = bool(target.get("late"))
        if key not in self.by_key:
            raise ObligationError(
                f"commit block references unknown question key {key!r}.",
                "recovered replies may only address canonical registry questions.",
                "restore ssot/registry.json or repair the answers file before reconcile.",
            )
        phase_id, phase_label, question = self.by_key[key]
        qid = qid or question["id"]
        if kind in ("log", "partial"):
            import crisis  # imported here because crisis imports this module
            if crisis.has_phrase(target["fragment"]):
                return dialogue_state_mod.compose_turn_envelope(
                    turn=kind,
                    outcome=crisis.OUTCOME,
                    dialogue_state=state,
                    acknowledgement=dialogue_state_mod.make_acknowledgement(
                        crisis.OUTCOME, crisis.help_text(),
                        question_id=qid, question_key=key),
                    next_action=crisis.action(),
                    registry=self.registry,
                )
        if kind == "log":
            ack = dialogue_state_mod.make_acknowledgement(
                "answer_logged",
                (loader.load_config().replies.answer_logged_late if late
                 else loader.load_config().replies.answer_logged).format(id=qid, key=key),
                question_id=qid,
                question_key=key,
                late=late,
            )
            return dialogue_state_mod.compose_turn_envelope(
                turn="log",
                outcome="answer_logged",
                dialogue_state=state,
                acknowledgement=ack,
                registry=self.registry,
            )
        if kind == "skip":
            ack = dialogue_state_mod.make_acknowledgement(
                "question_skipped",
                loader.load_config().replies.question_skipped.format(id=qid, key=key),
                question_id=qid,
                question_key=key,
            )
            return dialogue_state_mod.compose_turn_envelope(
                turn="skip",
                outcome="question_skipped",
                dialogue_state=state,
                acknowledgement=ack,
                registry=self.registry,
            )
        if kind == "partial":
            progress = _slot_progress_from_counts(
                partials_counts, question
            )
            slot = target["slot"]
            ack = dialogue_state_mod.make_acknowledgement(
                "partial_logged",
                (loader.load_config().replies.partial_recorded_late if late
                 else loader.load_config().replies.partial_recorded).format(
                     id=qid, key=key, slot=slot),
                question_id=qid,
                question_key=key,
                slot=slot,
                late=late,
                slots_complete=bool(progress["complete"]),
            )
            action = dialogue_state_mod.question_action(
                self.registry,
                key,
                scheduled=question.get("scheduled"),
                slot_progress=progress,
                action_type="log" if progress["complete"] else "ask",
                phase=phase_id,
                phase_label=phase_label,
            )
            return dialogue_state_mod.compose_turn_envelope(
                turn="partial",
                outcome="partial_logged",
                dialogue_state=state,
                acknowledgement=ack,
                slot_progress=progress,
                next_action=action,
                registry=self.registry,
            )
        if kind == "nudge":
            ack = dialogue_state_mod.make_acknowledgement(
                "nudge_sent",
                loader.load_config().replies.nudge_sent.format(id=qid, key=key),
                question_id=qid,
                question_key=key,
            )
            return dialogue_state_mod.compose_turn_envelope(
                turn="nudge",
                outcome="nudge_sent",
                dialogue_state=state,
                acknowledgement=ack,
                registry=self.registry,
            )
        raise ObligationError(
            f"unsupported commit block kind {kind!r}.",
            "only log, partial, skip, and nudge commits create obligations.",
            "repair the answers file header and re-run reconcile.",
        )


class ObligationStore:
    """Durable obligations and outbox rooted at the answers directory."""

    def __init__(self, answers_dir, state_dir=None, registry=None):
        self.answers_dir = Path(answers_dir).expanduser()
        env_state = os.environ.get(STATE_DIR_ENV)
        if state_dir is not None:
            self.state_dir = Path(state_dir).expanduser()
        elif env_state:
            self.state_dir = Path(env_state).expanduser()
        else:
            self.state_dir = self.answers_dir / STATE_DIR_NAME
        self._registry = registry

    def registry(self):
        if self._registry is None:
            self._registry = registry_mod.load_registry(HERE)
        return self._registry

    def _path(self, name):
        return self.state_dir / name

    @property
    def effects_dir(self):
        return self.state_dir / "effects"

    @property
    def fallback_dir(self):
        return self.state_dir / "fallback"

    @contextmanager
    def _locked(self):
        try:
            self.state_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ObligationError(
                f"cannot create obligation state directory {self.state_dir} "
                f"(error: {exc}).",
                "durable replies cannot be recorded without a writable state "
                "directory.",
                "fix permissions on the answers directory or set "
                f"{STATE_DIR_ENV} to a writable directory.",
            )
        lock_path = self._path("lock")
        try:
            lock_file = lock_path.open("a+")
        except OSError as exc:
            raise ObligationError(
                f"cannot open obligation lock {lock_path} (error: {exc}).",
                "concurrent duplicate hooks must be serialized for exactly-once "
                "delivery.",
                "fix permissions on the obligation state directory.",
            )
        with lock_file:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)

    def _read_map(self, name):
        path = self._path(name)
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ObligationError(
                f"cannot read obligation state {path} (error: {exc}).",
                "a corrupt obligation ledger cannot safely deliver replies.",
                "repair or remove the corrupt state file and re-run reconcile "
                "so obligations rebuild from receipts.",
            )
        if not isinstance(data, dict) or not all(
            isinstance(record, dict) for record in data.values()
        ):
            raise ObligationError(
                f"obligation state {path} is not a JSON object of records.",
                "durable state files map ids to records.",
                "repair or remove the corrupt state file and re-run reconcile.",
            )
        provenance = loader.load_config().wording.provenance
        for record in data.values():
            for holder in ("response", "reply"):
                block = record.get(holder)
                if not isinstance(block, dict):
                    continue
                envelope = block.get("turn_envelope")
                if isinstance(envelope, dict) and "provenance" not in envelope:
                    envelope["provenance"] = provenance
        return data

    def _write_json(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(
            f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
        )
        try:
            with tmp.open("w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                tmp.unlink()
        private_files.lock(self.answers_dir)

    def _save_map(self, name, data):
        self._write_json(self._path(name), data)

    def _read_effect(self, obligation_id):
        path = self.effects_dir / f"{obligation_id}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ObligationError(
                f"cannot read delivery effect {path} (error: {exc}).",
                "the delivery effect is the exactly-once receipt.",
                "restore the effect file from a backup before reconciling.",
            )

    def _effect_ids(self):
        if not self.effects_dir.exists():
            return set()
        return {path.stem for path in self.effects_dir.glob("*.json")}

    def _effects(self):
        effects = []
        if not self.effects_dir.exists():
            return effects
        for path in sorted(self.effects_dir.glob("*.json")):
            try:
                effects.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, json.JSONDecodeError) as exc:
                raise ObligationError(
                    f"cannot read delivery effect {path} (error: {exc}).",
                    "the delivery effect is the exactly-once receipt.",
                    "restore the effect file before reading the outbox.",
                )
        return effects

    def _create_effect(self, effect):
        self.effects_dir.mkdir(parents=True, exist_ok=True)
        oid = effect["obligation_id"]
        target = self.effects_dir / f"{oid}.json"
        tmp = self.effects_dir / f".{oid}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
        try:
            with tmp.open("w", encoding="utf-8") as handle:
                json.dump(effect, handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(tmp, target)
                return True
            except FileExistsError:
                return False
        finally:
            if tmp.exists():
                tmp.unlink()
            private_files.lock(self.answers_dir)

    def _write_fallback(self, obligation_id, payload):
        self.fallback_dir.mkdir(parents=True, exist_ok=True)
        target = self.fallback_dir / f"{obligation_id}.json"
        self._write_json(target, payload)
        return target

    def answers_position(self, date):
        """Block index of the last commit in the date's answers file, or 0.

        Uses the commit's own index, not a count, because a heading line inside
        an answer also takes an index.
        """
        path = self.answers_dir / f"answers-{date}.md"
        if not date or not path.exists():
            return 0
        _date, _blocks, candidates = answer_commit_candidates(path)
        return candidates[-1]["block_index"] if candidates else 0

    def _stamp_order(self, receipts, obligations, receipt, position=None):
        """Give a new receipt its durable order.

        `position` is the answers-file block count the reply was built from, so
        a commit recovered late never outranks replies to later commits.
        `sequence` orders replies that share a position. A refusal answers no
        position, so it gets none and never needs a readable answers file.
        """
        commit = receipt.get("commit")
        if commit:
            receipt["position"] = commit["block_index"]
        elif receipt["reply_kind"] != "refusal":
            receipt["position"] = (
                self.answers_position(receipt.get("date"))
                if position is None
                else position
            )
        receipt["sequence"] = 1 + max(
            (
                int(item.get("sequence") or 0)
                for records in (receipts, obligations)
                for item in records.values()
            ),
            default=0,
        )

    def recover_unrecorded(self, date):
        """Reconcile a date if a crash left a commit or receipt half recorded.

        Without this, an answer saved just before a crash would look like
        nothing is owed. Covers a commit with no receipt and a receipt with no
        obligation.
        """
        path = self.answers_dir / f"answers-{date}.md"
        candidates = answer_commit_candidates(path)[2] if path.exists() else []
        with self._locked():
            receipts = self._read_map("receipts.json")
            obligations = self._read_map("obligations.json")
        expected = {item["receipt_id"] for item in candidates} | {
            rid for rid, item in receipts.items() if item.get("date") in (date, None)
        }
        if all(
            rid in receipts and obligation_id_for(rid) in obligations
            for rid in expected
        ):
            return False
        self.reconcile(date=date)
        return True

    def _reply_from_receipt(self, receipt):
        oid = obligation_id_for(receipt["receipt_id"])
        kind = receipt["reply_kind"]
        reply = {
            "reply_version": REPLY_OBLIGATION_VERSION,
            "obligation_id": oid,
            "receipt_id": receipt["receipt_id"],
            "date": receipt.get("date"),
            "reply_kind": kind,
            "recovered": bool(receipt.get("recovered")),
        }
        response = receipt.get("response") or {}
        if kind == "refusal":
            reply["refusal"] = copy.deepcopy(response.get("refusal"))
            reply["turn_envelope"] = None
        else:
            reply["turn_envelope"] = copy.deepcopy(
                response.get("turn_envelope")
            )
        validate_reply(reply, registry=self.registry())
        return reply

    def _ensure_for_receipt(self, obligations, outbox, receipt, now):
        created_obligation = False
        created_outbox = False
        oid = obligation_id_for(receipt["receipt_id"])
        reply = self._reply_from_receipt(receipt)
        effect = self._read_effect(oid)
        if oid not in obligations:
            obligations[oid] = {
                "obligation_version": REPLY_OBLIGATION_VERSION,
                "obligation_id": oid,
                "receipt_id": receipt["receipt_id"],
                "date": receipt.get("date"),
                "mode": receipt.get("mode"),
                "reply_kind": receipt["reply_kind"],
                "receipt_kind": receipt.get("receipt_kind"),
                "recovered": bool(receipt.get("recovered")),
                "commit": copy.deepcopy(receipt.get("commit")),
                "created_at": receipt.get("recorded_at") or now,
                # Order is kept here too, so losing receipts.json cannot hide
                # an owed turn.
                "position": receipt.get("position"),
                "sequence": receipt.get("sequence"),
                "status": "delivered" if effect else "owed",
                "delivered_at": effect.get("delivered_at") if effect else None,
                "reply": reply,
            }
            created_obligation = True
        if oid not in outbox:
            outbox[oid] = {
                "obligation_id": oid,
                "receipt_id": receipt["receipt_id"],
                "reply_kind": receipt["reply_kind"],
                "idempotency_key": oid,
                "created_at": receipt.get("recorded_at") or now,
                "status": "delivered" if effect else "pending",
                "delivery_attempts": 0,
                "delivered_at": effect.get("delivered_at") if effect else None,
                "delivery_channel": (
                    effect.get("delivery_channel") if effect else None
                ),
            }
            created_outbox = True
        elif effect:
            entry = outbox[oid]
            if entry.get("status") != "delivered":
                entry["status"] = "delivered"
                entry["delivered_at"] = effect.get("delivered_at")
                entry["delivery_channel"] = effect.get("delivery_channel")
            obligation = obligations[oid]
            if obligation.get("status") != "delivered":
                obligation["status"] = "delivered"
                obligation["delivered_at"] = effect.get("delivered_at")
        return created_obligation, created_outbox

    def _deliver_locked(self, obligations, outbox, oid, sink=None):
        obligation = obligations.get(oid)
        entry = outbox.get(oid)
        if obligation is None or entry is None:
            raise ObligationError(
                f"no durable obligation/outbox entry for {oid}.",
                "the delivery gate never sends an untracked reply.",
                "run reconcile to rebuild obligations from receipts first.",
            )
        existing = self._read_effect(oid)
        now = utc_now()
        if existing:
            entry["delivery_attempts"] = int(
                entry.get("delivery_attempts") or 0
            ) + 1
            entry["status"] = "delivered"
            entry["delivered_at"] = existing.get("delivered_at") or now
            entry["delivery_channel"] = existing.get("delivery_channel")
            obligation["status"] = "delivered"
            obligation["delivered_at"] = existing.get("delivered_at") or now
            return {
                "obligation_id": oid,
                "delivered": False,
                "duplicate_suppressed": True,
                "effect_count": 1,
                "delivery_channel": existing.get("delivery_channel"),
                "effect": existing,
            }
        reply = obligation.get("reply")
        validate_reply(reply, registry=self.registry())
        reply_sha = sha256_json(reply)
        channel = "durable_outbox"
        primary_error = None
        if sink is not None:
            try:
                sink(copy.deepcopy(reply))
                channel = "primary_sink"
            except Exception as exc:  # fallback delivery must still land
                primary_error = f"{type(exc).__name__}: {exc}"
                self._write_fallback(
                    oid,
                    {
                        "obligation_id": oid,
                        "receipt_id": obligation["receipt_id"],
                        "reply_kind": obligation["reply_kind"],
                        "recorded_at": now,
                        "primary_error": primary_error,
                        "reply": copy.deepcopy(reply),
                    },
                )
                channel = "fallback"
        effect = {
            "effect_version": REPLY_OBLIGATION_VERSION,
            "effect_id": oid,
            "obligation_id": oid,
            "receipt_id": obligation["receipt_id"],
            "reply_kind": obligation["reply_kind"],
            "reply_sha256": reply_sha,
            "delivered_at": now,
            "delivery_channel": channel,
            "primary_error": primary_error,
        }
        created = self._create_effect(effect)
        if not created:
            existing = self._read_effect(oid)
            entry["delivery_attempts"] = int(
                entry.get("delivery_attempts") or 0
            ) + 1
            entry["status"] = "delivered"
            entry["delivered_at"] = existing.get("delivered_at") or now
            entry["delivery_channel"] = existing.get("delivery_channel")
            obligation["status"] = "delivered"
            obligation["delivered_at"] = existing.get("delivered_at") or now
            return {
                "obligation_id": oid,
                "delivered": False,
                "duplicate_suppressed": True,
                "effect_count": 1,
                "delivery_channel": existing.get("delivery_channel"),
                "effect": existing,
            }
        entry["delivery_attempts"] = int(
            entry.get("delivery_attempts") or 0
        ) + 1
        entry["status"] = "delivered"
        entry["delivered_at"] = now
        entry["delivery_channel"] = channel
        if primary_error:
            entry["primary_error"] = primary_error
        obligation["status"] = "delivered"
        obligation["delivered_at"] = now
        return {
            "obligation_id": oid,
            "delivered": True,
            "duplicate_suppressed": False,
            "effect_count": 1,
            "delivery_channel": channel,
            "effect": effect,
        }

    def record_turn(
        self,
        *,
        date,
        mode,
        payload,
        receipt_id=None,
        commit=None,
        request=None,
        sink=None,
        position=None,
    ):
        """Persist a turn receipt/obligation/outbox entry and deliver once.

        `position` is the answers position read before the reply was built. A
        commit that lands in between then correctly outranks this reply.
        """
        if not isinstance(payload, dict) or not isinstance(
            payload.get("turn_envelope"), dict
        ):
            raise ObligationError(
                "accepted turn has no turn_envelope.",
                "every accepted input or commit must end in a structured reply.",
                "compose the turn with dialogue_state before recording it.",
            )
        envelope = payload["turn_envelope"]
        try:
            dialogue_state_mod.validate_turn_envelope(
                envelope, registry=self.registry()
            )
        except dialogue_state_mod.DialogueStateError as exc:
            raise ObligationError(
                f"turn envelope failed validation: {exc.message}",
                exc.why,
                exc.fix,
            )
        reply_kind = classify_turn_envelope(envelope)
        rid = receipt_id or make_input_receipt_id(date, mode)
        now = utc_now()
        with self._locked():
            receipts = self._read_map("receipts.json")
            obligations = self._read_map("obligations.json")
            outbox = self._read_map("outbox.json")
            receipts_changed = False
            if rid not in receipts:
                receipt = {
                    "receipt_version": REPLY_OBLIGATION_VERSION,
                    "receipt_id": rid,
                    "receipt_kind": "commit" if commit else "turn",
                    "date": date,
                    "mode": mode,
                    "recorded_at": now,
                    "request": copy.deepcopy(request or {"mode": mode}),
                    "commit": copy.deepcopy(commit),
                    "reply_kind": reply_kind,
                    "response": {"turn_envelope": copy.deepcopy(envelope)},
                    "recovered": False,
                }
                # Validate the reply through the same gate before persisting.
                self._reply_from_receipt(receipt)
                self._stamp_order(receipts, obligations, receipt, position)
                receipts[rid] = receipt
                receipts_changed = True
            receipt = receipts[rid]
            oid = obligation_id_for(rid)
            obligation_created, outbox_created = self._ensure_for_receipt(
                obligations, outbox, receipt, now
            )
            if receipts_changed:
                self._save_map("receipts.json", receipts)
            if obligation_created or outbox_created or (
                outbox[oid].get("status") != "delivered"
            ):
                self._save_map("obligations.json", obligations)
                self._save_map("outbox.json", outbox)
            delivery = self._deliver_locked(
                obligations, outbox, oid, sink=sink
            )
            self._save_map("obligations.json", obligations)
            self._save_map("outbox.json", outbox)
            summary = {
                "obligation_id": oid,
                "receipt_id": rid,
                "reply_kind": reply_kind,
                "status": outbox[oid]["status"],
                "delivered": delivery["delivered"],
                "duplicate_suppressed": delivery["duplicate_suppressed"],
                "effect_count": delivery["effect_count"],
                "delivery_channel": delivery["delivery_channel"],
            }
        return {
            "receipt": receipt,
            "obligation": obligations[oid],
            "outbox": outbox[oid],
            "summary": summary,
            "delivery": delivery,
        }

    def record_refusal(self, message, *, date=None, receipt_id=None, sink=None):
        """Persist a refusal-with-one-fix receipt/obligation and deliver once."""
        refusal = parse_refusal_text(message)
        rid = receipt_id or make_input_receipt_id(date, "refusal")
        now = utc_now()
        with self._locked():
            receipts = self._read_map("receipts.json")
            obligations = self._read_map("obligations.json")
            outbox = self._read_map("outbox.json")
            receipts_changed = False
            if rid not in receipts:
                receipt = {
                    "receipt_version": REPLY_OBLIGATION_VERSION,
                    "receipt_id": rid,
                    "receipt_kind": "refusal",
                    "date": date,
                    "mode": "refusal",
                    "recorded_at": now,
                    "request": {"mode": "refusal", "message": refusal["one_line"]},
                    "commit": None,
                    "reply_kind": "refusal",
                    "response": {"refusal": copy.deepcopy(refusal)},
                    "recovered": False,
                }
                self._reply_from_receipt(receipt)
                self._stamp_order(receipts, obligations, receipt)
                receipts[rid] = receipt
                receipts_changed = True
            receipt = receipts[rid]
            oid = obligation_id_for(rid)
            obligation_created, outbox_created = self._ensure_for_receipt(
                obligations, outbox, receipt, now
            )
            if receipts_changed:
                self._save_map("receipts.json", receipts)
            if obligation_created or outbox_created or (
                outbox[oid].get("status") != "delivered"
            ):
                self._save_map("obligations.json", obligations)
                self._save_map("outbox.json", outbox)
            delivery = self._deliver_locked(
                obligations, outbox, oid, sink=sink
            )
            self._save_map("obligations.json", obligations)
            self._save_map("outbox.json", outbox)
            summary = {
                "obligation_id": oid,
                "receipt_id": rid,
                "reply_kind": "refusal",
                "status": outbox[oid]["status"],
                "delivered": delivery["delivered"],
                "duplicate_suppressed": delivery["duplicate_suppressed"],
                "effect_count": delivery["effect_count"],
                "delivery_channel": delivery["delivery_channel"],
            }
        return {
            "receipt": receipt,
            "obligation": obligations[oid],
            "outbox": outbox[oid],
            "summary": summary,
            "delivery": delivery,
        }

    def _answer_hashes(self):
        hashes = {}
        if not self.answers_dir.exists():
            return hashes
        for path in sorted(self.answers_dir.glob("answers-*.md")):
            try:
                data = path.read_bytes()
            except OSError as exc:
                raise ObligationError(
                    f"cannot read answers file {path} (error: {exc}).",
                    "reconciliation must verify answers stayed untouched.",
                    "check permissions on the answers directory and retry.",
                )
            hashes[path.name] = hashlib.sha256(data).hexdigest()
        return hashes

    def reconcile(self, *, date=None, deliver=True, sink=None):
        """Rebuild missing obligations from receipts/answer blocks and deliver."""
        with self._locked():
            now = utc_now()
            hashes_before = self._answer_hashes()
            receipts = self._read_map("receipts.json")
            obligations = self._read_map("obligations.json")
            outbox = self._read_map("outbox.json")
            receipts_changed = False
            receipts_recovered = 0
            answer_commits_seen = 0
            answer_files_checked = 0
            builder = None
            answer_paths = []
            if self.answers_dir.exists():
                answer_paths = sorted(self.answers_dir.glob("answers-*.md"))
            for path in answer_paths:
                if date and path.name != f"answers-{date}.md":
                    continue
                match = ANSWER_FILE_RE.match(path.name)
                if not match:
                    continue
                answer_files_checked += 1
                file_date, blocks, candidates = answer_commit_candidates(path)
                for idx, candidate in enumerate(candidates, 1):
                    answer_commits_seen += 1
                    rid = candidate["receipt_id"]
                    if rid in receipts:
                        continue
                    if builder is None:
                        builder = RecoveryBuilder(HERE)
                    envelope = builder.build_envelope(
                        file_date, blocks[:idx]
                    )
                    reply_kind = classify_turn_envelope(envelope)
                    receipt = {
                        "receipt_version": REPLY_OBLIGATION_VERSION,
                        "receipt_id": rid,
                        "receipt_kind": "commit",
                        "date": file_date,
                        "mode": candidate["commit_kind"],
                        "recorded_at": now,
                        "request": {
                            "mode": candidate["commit_kind"],
                            "date": file_date,
                            "key": candidate["key"],
                            "slot": candidate.get("slot"),
                            "late": candidate.get("late"),
                        },
                        "commit": candidate,
                        "reply_kind": reply_kind,
                        "response": {"turn_envelope": envelope},
                        "recovered": True,
                        "recovery": {
                            "source_file": path.name,
                            "block_index": candidate["block_index"],
                            "block_sha256": candidate["block_sha256"],
                        },
                    }
                    self._reply_from_receipt(receipt)
                    self._stamp_order(receipts, obligations, receipt)
                    receipts[rid] = receipt
                    receipts_changed = True
                    receipts_recovered += 1
            if receipts_changed:
                self._save_map("receipts.json", receipts)
            obligations_created = 0
            outbox_created = 0
            ordered_receipts = sorted(
                receipts.values(),
                key=lambda item: (
                    item.get("date") or "",
                    item.get("recorded_at") or "",
                    item.get("receipt_id") or "",
                ),
            )
            for receipt in ordered_receipts:
                if date and receipt.get("date") not in (date, None):
                    continue
                created_obligation, created_outbox = self._ensure_for_receipt(
                    obligations, outbox, receipt, now
                )
                if created_obligation:
                    obligations_created += 1
                if created_outbox:
                    outbox_created += 1
            self._save_map("obligations.json", obligations)
            self._save_map("outbox.json", outbox)
            delivered = 0
            duplicate_suppressed = 0
            fallback_deliveries = 0
            delivery_results = []
            if deliver:
                for oid in sorted(outbox):
                    entry = outbox[oid]
                    effect_exists = (
                        self.effects_dir / f"{oid}.json"
                    ).exists()
                    if effect_exists and entry.get("status") == "delivered":
                        continue
                    result = self._deliver_locked(
                        obligations, outbox, oid, sink=sink
                    )
                    delivery_results.append(
                        {
                            "obligation_id": oid,
                            "receipt_id": entry.get("receipt_id"),
                            "delivered": result["delivered"],
                            "duplicate_suppressed": result[
                                "duplicate_suppressed"
                            ],
                            "delivery_channel": result["delivery_channel"],
                        }
                    )
                    if result["delivered"]:
                        delivered += 1
                        if result["delivery_channel"] == "fallback":
                            fallback_deliveries += 1
                    elif result["duplicate_suppressed"]:
                        duplicate_suppressed += 1
                self._save_map("obligations.json", obligations)
                self._save_map("outbox.json", outbox)
            hashes_after = self._answer_hashes()
            if hashes_before != hashes_after:
                raise ObligationError(
                    "answers files changed during obligation reconciliation.",
                    "recovery must never roll back or rewrite accepted answers.",
                    "restore the answers files and report this as a reconciler bug.",
                )
            pending = sum(
                1 for entry in outbox.values() if entry.get("status") != "delivered"
            )
            effects = self._effects()
            report = {
                "ok": pending == 0,
                "reconcile_version": REPLY_OBLIGATION_VERSION,
                "answers_dir": str(self.answers_dir),
                "state_dir": str(self.state_dir),
                "answer_files_checked": answer_files_checked,
                "answer_commits_seen": answer_commits_seen,
                "receipts_total": len(receipts),
                "receipts_recovered": receipts_recovered,
                "obligations_total": len(obligations),
                "obligations_created": obligations_created,
                "outbox_total": len(outbox),
                "outbox_created": outbox_created,
                "effects_total": len(effects),
                "delivered": delivered,
                "duplicate_suppressed": duplicate_suppressed,
                "fallback_deliveries": fallback_deliveries,
                "pending": pending,
                "delivery_results": delivery_results,
                "answers_unchanged": hashes_before == hashes_after,
                "answer_file_hashes": hashes_after,
            }
            return report

    def deliver_pending(self, *, sink=None):
        """Fallback delivery: send every pending/effectless obligation once."""
        with self._locked():
            obligations = self._read_map("obligations.json")
            outbox = self._read_map("outbox.json")
            delivered = 0
            duplicate_suppressed = 0
            fallback_deliveries = 0
            results = []
            for oid in sorted(outbox):
                entry = outbox[oid]
                effect_exists = (self.effects_dir / f"{oid}.json").exists()
                if effect_exists and entry.get("status") == "delivered":
                    continue
                result = self._deliver_locked(
                    obligations, outbox, oid, sink=sink
                )
                results.append(
                    {
                        "obligation_id": oid,
                        "receipt_id": entry.get("receipt_id"),
                        "delivered": result["delivered"],
                        "duplicate_suppressed": result["duplicate_suppressed"],
                        "delivery_channel": result["delivery_channel"],
                    }
                )
                if result["delivered"]:
                    delivered += 1
                    if result["delivery_channel"] == "fallback":
                        fallback_deliveries += 1
                elif result["duplicate_suppressed"]:
                    duplicate_suppressed += 1
            self._save_map("obligations.json", obligations)
            self._save_map("outbox.json", outbox)
            pending = sum(
                1 for entry in outbox.values() if entry.get("status") != "delivered"
            )
            return {
                "ok": pending == 0,
                "delivered": delivered,
                "duplicate_suppressed": duplicate_suppressed,
                "fallback_deliveries": fallback_deliveries,
                "pending": pending,
                "effects_total": len(self._effect_ids()),
                "delivery_results": results,
            }

    def snapshot(self):
        """Return receipts, obligations, outbox, and effects for inspection."""
        with self._locked():
            receipts = self._read_map("receipts.json")
            obligations = self._read_map("obligations.json")
            outbox = self._read_map("outbox.json")
            effects = self._effects()
            confirmations = self._read_map(CONFIRMATIONS_FILE)
            return {
                "ok": True,
                "reply_obligation_version": REPLY_OBLIGATION_VERSION,
                "answers_dir": str(self.answers_dir),
                "state_dir": str(self.state_dir),
                "receipts": [receipts[key] for key in sorted(receipts)],
                "obligations": [
                    obligations[key] for key in sorted(obligations)
                ],
                "outbox": [outbox[key] for key in sorted(outbox)],
                "effects": effects,
                # "delivered" above means handed to the durable outbox. Only a
                # confirmation listed here means the person received the turn.
                "satisfied_obligation_ids": sorted(
                    oid
                    for oid, entry in confirmations.items()
                    if entry.get("confirmation")
                ),
            }


def record_turn(
    store,
    *,
    date,
    mode,
    payload,
    receipt_id=None,
    commit=None,
    request=None,
    sink=None,
    position=None,
):
    """Module-level hook so runner/test failpoints can wrap recording."""
    return store.record_turn(
        date=date,
        mode=mode,
        payload=payload,
        receipt_id=receipt_id,
        commit=commit,
        request=request,
        sink=sink,
        position=position,
    )


def record_refusal(store, message, *, date=None, receipt_id=None, sink=None):
    return store.record_refusal(
        message, date=date, receipt_id=receipt_id, sink=sink
    )


def resolve_answers_dir(arg):
    if arg:
        return Path(arg).expanduser()
    env_dir = os.environ.get("GET_WHAT_YOU_WANT_ANSWERS_DIR")
    if env_dir:
        return Path(env_dir).expanduser()
    config, _path = registry_mod.load_config(HERE)
    configured = (config.get("paths") or {}).get("answers_dir")
    if not configured:
        raise ObligationError(
            "no answers directory configured.",
            "obligations live beside the answers file and must use a real "
            "directory.",
            "pass --answers-dir or set GET_WHAT_YOU_WANT_ANSWERS_DIR.",
        )
    return Path(configured).expanduser()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("reconcile", "hook", "deliver", "outbox"))
    parser.add_argument("--answers-dir", help="answers directory holding state")
    parser.add_argument(
        "--date", help="optional YYYY-MM-DD filter for reconcile"
    )
    args = parser.parse_args(argv)
    try:
        answers_dir = resolve_answers_dir(args.answers_dir)
        if not answers_dir.exists() and args.command != "outbox":
            raise ObligationError(
                f"answers directory does not exist: {answers_dir}.",
                "the reconciler never invents an empty answers directory.",
                "pass the real answers directory or create it first.",
            )
        store = ObligationStore(answers_dir)
        if args.command in ("reconcile", "hook"):
            result = store.reconcile(date=args.date, deliver=True)
        elif args.command == "deliver":
            result = store.deliver_pending()
        else:
            result = store.snapshot()
    except (ObligationError, registry_mod.RegistryError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0 if result.get("ok", False) else 1


if __name__ == "__main__":
    sys.exit(main())
