#!/usr/bin/env python3
"""Get What You Want flow runner — deterministic session state machine.

What this is: the only way to ask/log Get What You Want questions.
Why it exists: LLM turns are stateless, there is no session state machine
in conversation, and context dilutes — so agents improvise questions and
logging lags behind a mode switch (Dec 24, 2026 drift). This runner holds
state outside the model: exact questions and slots from the canonical
registry (ssot/registry.json), schedule times and timezone from configuration
(config.json when present, else ssot/config.example.json), position derived
from the append-only answers file, sequential-only logging.
Slot filling (v2.0.0, Dec 24, 2026): multi-part questions carry required
slots in the registry. A partial answer ("Lack of money." = 1 of 3
complaints) is appended verbatim with --partial and the question stays
open across turns, calls, and compaction; --log refuses until every slot
reaches its minimum, then logs the complete answer once with a hash receipt.
Late/backfill (v2.1.0): a missed slot/question can be filled out of order
with --late (appended with late: true) or skipped with --skip; --nudge
prints the current question once per day (deduped in the answers file).
Graceful failures (v2.2.0): refuses malformed inputs with one fix line,
validates calendar dates and HH:MM, refuses future --late, refuses ambiguous
mode flags, warns on malformed answers-file blocks and orphaned partials,
and names a missing/unreadable answer file instead of tracebacking.
One-leg logging (v2.3.0): answers file via flow_runner.py is the sole source
of truth; logging means file write plus hash receipt, nothing else required.
Space mirror may lag and never blocks logging; Dropbox state_patch obligation
removed; position derives from the file.
Registry/config + timezone timestamps (v2.4.0): question content comes from
ssot/registry.json, schedule and timezone come from configuration, and new answer
headers carry timezone-aware ISO-8601 timestamps plus the configured IANA
zone. Legacy answer files with HH:MM headers remain fully readable.
Turn envelope + composer (dialogue remediation): every JSON output also carries
dialogue_state and a turn_envelope with acknowledgement, progress, and one
next_action (ask/log/phase_complete/complete). Emitted question wording is
compared byte-for-byte against ssot/registry.json. Existing output fields remain
unchanged during transition.
How to use:
  flow_runner.py --date YYYY-MM-DD --next [--phase morning_excavation]
  flow_runner.py --date YYYY-MM-DD --partial KEY --slot NAME [--actual-at TIMESTAMP] --answer-file FILE [--late]
  flow_runner.py --date YYYY-MM-DD --log KEY [--actual-at TIMESTAMP] [--answer-file FILE] [--late]
  flow_runner.py --date YYYY-MM-DD --skip KEY
  flow_runner.py --due                       the check-in that fits the time now
  add --say to any mode for the short output a voice turn needs
  flow_runner.py --date YYYY-MM-DD --nudge
  flow_runner.py --date YYYY-MM-DD --status
  flow_runner.py --date YYYY-MM-DD --proof   which check-ins ran, arrived and were answered
  flow_runner.py --date YYYY-MM-DD --arrived KEY --message-id ID [--channel text]
  (--answer-file is required for non-slot questions; for slot questions it
  is optional — without it, --log assembles the verbatim partial fragments.
   --actual-at accepts HH:MM or an ISO-8601 timestamp and defaults to now in
   the configured timezone; --actual-et HH:MM is kept as a compatibility
   alias.)
Next step: ask only the exact question --next prints; if it shows slots
remaining, ask for exactly those parts; log verbatim; confirm.
Attribution: adapted from Dan Koe, "How to fix your entire life in 1 day";
see ssot/registry.json _about. Portable: Python 3 + requirements.txt, LLM-agnostic.
Answers dir comes from GET_WHAT_YOU_WANT_ANSWERS_DIR when set, else
config.paths.answers_dir.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import checkin_proof  # noqa: E402
import clock  # noqa: E402
import crisis  # noqa: E402
import due  # noqa: E402
import pause as pause_mod  # noqa: E402
import private_files  # noqa: E402
import registry as registry_mod  # noqa: E402
import dialogue_state as dialogue_state_mod  # noqa: E402
import reply_obligations as reply_obligations_mod  # noqa: E402
from ssot import loader  # noqa: E402

try:
    REGISTRY = registry_mod.load_registry(HERE)
    CONFIG, CONFIG_PATH = registry_mod.load_config(HERE)
    SCHEDULE = registry_mod.schedule_config(CONFIG, REGISTRY)
except registry_mod.RegistryError as e:
    sys.exit(f"REFUSED: {e}")
PHASES = registry_mod.phases_with_schedule(REGISTRY, SCHEDULE)
REGISTRY_COUNTS = registry_mod.derive_counts(REGISTRY)

def _answers_dir():
    env_dir = os.environ.get("GET_WHAT_YOU_WANT_ANSWERS_DIR")
    configured = env_dir or (CONFIG.get("paths") or {}).get("answers_dir")
    if not configured:
        sys.exit("REFUSED: no answers directory configured. Why: answers files are "
                 "the sole state source and must live in a real directory. Fix: set "
                 "GET_WHAT_YOU_WANT_ANSWERS_DIR or paths.answers_dir in config.")
    return Path(configured).expanduser()

ANSWERS_DIR = _answers_dir()
REPLIES = loader.load_config().replies
WORDING = loader.load_config().wording
ALL = [(p["phase"], p["label"], q) for p in PHASES for q in p["questions"]]
KEY_INDEX = {q["key"]: i for i, (_, _, q) in enumerate(ALL)}
KEY_BY_KEY = {q["key"]: q for _, _, q in ALL}
KEY_BY_ID = {q["id"]: q for _, _, q in ALL}
# Legacy morning headers used "### Q1 pain_tolerate"; accept both.
LEGACY = {f"Q{i+1}": q["id"] for i, q in enumerate(PHASES[0]["questions"])}
PARTIAL_RE = re.compile(
    r"^#### partial (\S+) (\S+) slot=(\S+) — actual (.+?)\n(.*?)(?=^#### partial |^#### nudge |^### |\Z)",
    re.M | re.S)
LOGGED_RE = re.compile(r"^### (\S+) (\S+) — (.+)$", re.M)
NUDGE_RE = re.compile(r"^#### nudge (\S+).*$", re.M)
REOPEN_RE = re.compile(r"^#### reopen (\S+) (\S+) — \{.*\}$", re.M)
CLOCK_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
LEGACY_ZONE_RE = re.compile(r"^[A-Za-z]{2,6}\.?$")

TZ_NAME = SCHEDULE["timezone"]
TZ = ZoneInfo(TZ_NAME)
TZ_LABEL = SCHEDULE["timezone_label"]

# Set once arguments parse, so a refusal is owed on the day it belongs to.
ACTIVE_DATE = None
# Answers position read before the reply is built, so a commit made by another
# process in between outranks this reply instead of being hidden by it.
INPUT_POSITION = None
# --now replaces the clock for this run.
NOW = None
# Set when the words handed in hold a crisis phrase, so a refusal still helps.
IN_CRISIS = False
# --say prints only the words to speak and the command that saves the reply.
SAY = False

def _record_refusal_obligation(final_text):
    """Best-effort durable refusal; the refusal line itself still prints."""
    try:
        store = reply_obligations_mod.ObligationStore(ANSWERS_DIR)
        reply_obligations_mod.record_refusal(store, final_text, date=ACTIVE_DATE)
    except (OSError, reply_obligations_mod.ObligationError):
        pass

def refuse(msg):
    if "Why:" not in msg:
        head, _, fix = msg.partition("Fix:")
        msg = (f"{head.strip()} Why: the runner fails closed so answers stay verbatim and in order. "
               f"Fix:{fix}" if fix else f"{msg} Why: the runner fails closed so answers stay verbatim and in order.")
    final = f"REFUSED: {msg}"
    _record_refusal_obligation(final)
    if IN_CRISIS:
        print(json.dumps({"say": crisis.help_text(), "next_action": crisis.action()}, indent=2))
    sys.exit(final)

def now_local():
    return NOW or clock.now(TZ).replace(microsecond=0)

def format_actual(dt):
    return f"{dt.isoformat(timespec='seconds')} {TZ_NAME}"

def parse_actual_text(text):
    """Parse legacy HH:MM headers and new ISO-8601 + IANA zone headers.

    Returns {"clock": "HH:MM", "iso": str|None, "timezone": str|None,
    "legacy": bool} or None.
    """
    if text is None:
        return None
    value = text.strip()
    if value.endswith("(late)"):
        value = value[:-6].strip()
    parts = value.split()
    if not parts:
        return None
    if CLOCK_RE.match(parts[0]) and len(parts) in (1, 2):
        if len(parts) == 2 and not LEGACY_ZONE_RE.match(parts[1]):
            return None
        return {"clock": parts[0], "iso": None,
                "timezone": parts[1] if len(parts) == 2 else None,
                "legacy": True}
    if len(parts) in (1, 2):
        try:
            dt = datetime.fromisoformat(parts[0])
        except ValueError:
            return None
        return {"clock": dt.strftime("%H:%M"), "iso": parts[0],
                "timezone": parts[1] if len(parts) == 2 else None,
                "legacy": False}
    return None

def parse_logged_rest(rest):
    value = rest.strip()
    skipped = value.lower().startswith("skipped") or "skipped" in value.lower().split()
    if skipped:
        return {"scheduled": "", "actual": None, "late": False, "skipped": True}
    late = value.endswith("(late)")
    if late:
        value = value[:-6].strip()
    marker = ", actual "
    idx = value.rfind(marker)
    if idx != -1:
        sched = value[:idx]
        if sched.startswith("scheduled "):
            sched = sched[len("scheduled "):]
        actual = parse_actual_text(value[idx + len(marker):])
    else:
        sched = ""
        actual = parse_actual_text(value[len("actual "):] if value.startswith("actual ") else value)
    return {"scheduled": sched, "actual": actual, "late": late, "skipped": False}

class Parser(argparse.ArgumentParser):
    def error(self, message):
        final = (f"REFUSED: invalid arguments ({message}). "
                 f"Why: the runner needs a real --date (YYYY-MM-DD), valid "
                 f"--actual-at/--actual-et time, and exactly one mode flag. "
                 f"Fix: correct the named argument and re-run; --help shows the shape.")
        _record_refusal_obligation(final)
        self.exit(1, final + "\n")

def valid_date(s):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        raise argparse.ArgumentTypeError("date must be YYYY-MM-DD")
    try:
        datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(f"{s} is not a real calendar date")
    return s

def valid_time(s):
    if not CLOCK_RE.match(s):
        raise argparse.ArgumentTypeError(
            f"actual time must be HH:MM 24h (00:00-23:59), got {s}")
    return s

def valid_actual_arg(s):
    if CLOCK_RE.match(s):
        return s
    try:
        datetime.fromisoformat(s)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"actual timestamp must be HH:MM or ISO-8601, got {s}")
    return s

def resolve_actual(actual_arg, date):
    if actual_arg is None:
        return now_local()
    if CLOCK_RE.match(actual_arg):
        return datetime.strptime(f"{date} {actual_arg}", "%Y-%m-%d %H:%M").replace(
            tzinfo=TZ)
    dt = datetime.fromisoformat(actual_arg)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ).replace(microsecond=0)

def answers_path(date): return ANSWERS_DIR / f"answers-{date}.md"

def read_answers(date):
    p = answers_path(date)
    if not p.exists():
        return ""
    try:
        return p.read_text()
    except OSError as e:
        refuse(f"cannot read answers file {p} (error: {e}). "
               f"Why: the answers file is the only state source and is unreadable to this process. "
               f"Fix: check permissions on {ANSWERS_DIR}.")

def _reopened_keys(text):
    """Keys whose latest record is an explicit reopen (open again until re-logged)."""
    closes = {}
    for m in LOGGED_RE.finditer(text):
        closes[m.group(2)] = m.start()
    reopens = {}
    for m in REOPEN_RE.finditer(text):
        if m.start() > reopens.get(m.group(2), -1):
            reopens[m.group(2)] = m.start()
    return {key for key, pos in reopens.items() if pos > closes.get(key, -1)}

def logged(date):
    text = read_answers(date)
    out = {}
    for m in LOGGED_RE.finditer(text):
        qid = LEGACY.get(m.group(1), m.group(1))
        rest = parse_logged_rest(m.group(3))
        actual = rest["actual"]
        skipped = rest["skipped"]
        entry = {"id": qid, "scheduled": rest["scheduled"],
                 "actual_et": actual["clock"] if actual else ("skipped" if skipped else ""),
                 "actual_at": actual["iso"] if actual else None,
                 "actual_timezone": actual["timezone"] if actual else None,
                 "late": rest["late"],
                 "skipped": skipped}
        out[m.group(2)] = entry
    for key in _reopened_keys(text):
        out.pop(key, None)
    return out

def partials(date):
    """{key: {slot_name: [verbatim fragments in append order]}}"""
    out = {}
    for m in PARTIAL_RE.finditer(read_answers(date)):
        out.setdefault(m.group(2), {}).setdefault(m.group(3), []).append(m.group(5).strip())
    return out

def validate_answers(date):
    """Graceful integrity report: never raises; returns list of warning strings."""
    text = read_answers(date)
    warnings = []
    seen = {}
    for m in LOGGED_RE.finditer(text):
        qid, key, rest = m.group(1), m.group(2), m.group(3)
        real_qid = LEGACY.get(qid, qid)
        if key not in KEY_BY_KEY:
            warnings.append(f"unknown key in answers file: ### {qid} {key}")
            continue
        expected = KEY_BY_KEY[key]["id"]
        if real_qid != expected:
            warnings.append(f"id/key mismatch: header has {qid}, {key} belongs to {expected}")
        if key in seen:
            warnings.append(f"duplicate header for {key} (position uses the later one)")
        seen[key] = True
        parsed = parse_logged_rest(rest)
        if not parsed["skipped"] and parsed["actual"] is None:
            warnings.append(f"malformed actual time in header for {key}: {rest}")
    for m in PARTIAL_RE.finditer(text):
        qid, key, slot = m.group(1), m.group(2), m.group(3)
        q = KEY_BY_KEY.get(key)
        if parse_actual_text(m.group(4)) is None:
            warnings.append(f"malformed actual time in partial for {key}: {m.group(4)}")
        if not q:
            warnings.append(f"partial for unknown key: {key}")
            continue
        names = [s["name"] for s in q.get("slots", [])]
        if slot not in names:
            warnings.append(f"partial for unknown slot {slot} on {key}")
    for m in NUDGE_RE.finditer(text):
        if m.group(1) not in KEY_BY_KEY:
            warnings.append(f"nudge marker for unknown key: {m.group(1)}")
    for key in partials(date):
        q = KEY_BY_KEY.get(key)
        if q and key in seen and logged(date).get(key, {}).get("skipped"):
            warnings.append(f"{key} was skipped but has partial fragments (backfill with --late or ignore)")
    return warnings

def slot_progress(date, q):
    """Progress dict for a question's slots, or None if it has none."""
    if not q.get("slots"):
        return None
    have = partials(date).get(q["key"], {})
    slots, remaining = [], []
    for s in q["slots"]:
        n = len(have.get(s["name"], []))
        slots.append({"name": s["name"], "label": s["label"],
                      "filled": n, "min": s["min"], "max": s["max"]})
        if n < s["min"]:
            remaining.append(f"{s['min'] - n} more {s['name']} ({s['label']})")
    return {"slots": slots, "complete": not remaining,
            "remaining": remaining,
            "remaining_text": ("all slots full" if not remaining else
                               "need " + " + ".join(remaining))}

def spoken_turn(payload):
    """The few fields a voice turn needs, cut from the full output."""
    action = payload["turn_envelope"]["next_action"]
    out = {"saved": payload.get("logged") or payload.get("partial_logged") or payload.get("skipped"),
           "kind": action["type"]}
    if action["type"] == pause_mod.OUTCOME:
        out.update(
            kind=pause_mod.OUTCOME, say=None,
            next=WORDING.paused_next.format(date=payload.get("date") or ""),
        )
    elif payload.get("nudge") == "day_off":
        out.update(kind="day_off", say=payload["message"])
    elif "nudge" in payload and payload["nudge"] != "sent" and action["type"] != "crisis":
        out.update(kind="quiet", say=None)  # nothing due, or asked already
    elif action["type"] == "log":
        out.update(say=None, key=action["key"], next=f"--log {action['key']}")
    elif action["type"] == "ask":
        key = action["key"]
        out.update(lead_in=loader.load_config().wording.spoken_lead_in, say=action["question"], key=key)
        progress = action.get("slot_progress")
        if progress:
            slot = next(s for s in progress["slots"] if s["filled"] < s["min"])
            out["parts_left"] = progress["remaining_text"]
            out["next"] = f"--partial {key} --slot {slot['name']} --answer-file FILE"
        else:
            out["next"] = f"--log {key} --answer-file FILE"
    else:
        out["say"] = action["message"]
    return {name: value for name, value in out.items() if value is not None or name == "say"}

def emit(payload):
    print(json.dumps(spoken_turn(payload) if SAY else payload, indent=2, ensure_ascii=not SAY))

def build_turn_state(date, next_info, phase_scope=None, warnings=None):
    return dialogue_state_mod.build_dialogue_state(
        date=date,
        timezone=TZ_NAME,
        questions_version=REGISTRY.get("version"),
        phases=PHASES,
        done=logged(date),
        next_info=next_info,
        phase_scope=phase_scope,
        counts=REGISTRY_COUNTS,
        warnings=warnings if warnings is not None else validate_answers(date),
        registry=REGISTRY,
    )


def attach_turn(
    payload,
    date,
    *,
    turn,
    outcome,
    acknowledgement,
    next_info=None,
    phase_scope=None,
    slot_progress=None,
    next_action=None,
    next_action_type=None,
    warnings=None,
    state=None,
):
    if state is None:
        state = build_turn_state(
            date, next_info, phase_scope=phase_scope, warnings=warnings
        )
    if crisis.held(ANSWERS_DIR, date):
        # Help is the only thing to say, and no question goes with it.
        state = {**state, "current": None}
        outcome, next_action, slot_progress = crisis.OUTCOME, crisis.action(), None
        acknowledgement = dialogue_state_mod.make_acknowledgement(
            crisis.OUTCOME, crisis.help_text())
        for field in ("next_in_phase", "next_step", "next"):
            payload.pop(field, None)
        payload["say"] = crisis.help_text()
    elif turn in ("next", "due", "nudge", "log", "partial", "skip") and pause_mod.held(ANSWERS_DIR, date):
        # A pause holds the question. A saved answer keeps its honest outcome
        # and acknowledgement, and no next question follows.
        state = {**state, "current": None}
        next_action, slot_progress = pause_mod.action(), None
        if turn in ("next", "due", "nudge"):
            outcome = pause_mod.OUTCOME
            acknowledgement = dialogue_state_mod.make_acknowledgement(
                pause_mod.OUTCOME, pause_mod.message())
        for field in ("next_in_phase", "next_step", "next"):
            payload.pop(field, None)
        if turn != "next":
            for field in ("next_question", "next_key", "next_id"):
                payload.pop(field, None)
        payload["say"] = None
    envelope = dialogue_state_mod.compose_turn_envelope(
        turn=turn,
        outcome=outcome,
        dialogue_state=state,
        acknowledgement=acknowledgement,
        slot_progress=slot_progress,
        next_action=next_action,
        next_action_type=next_action_type,
        registry=REGISTRY,
    )
    payload["dialogue_state"] = state
    payload["turn_envelope"] = envelope
    return payload


def record_reply_obligation(
    payload,
    date,
    mode,
    *,
    request=None,
    commit_path=None,
    sink=None,
):
    """Persist the durable reply obligation and deliver it through the gate."""
    store = reply_obligations_mod.ObligationStore(ANSWERS_DIR)
    commit = None
    receipt_id = None
    if commit_path is not None:
        commit = reply_obligations_mod.latest_commit_identity(
            commit_path, date
        )
        receipt_id = commit["receipt_id"]
    return reply_obligations_mod.record_turn(
        store,
        date=date,
        mode=mode,
        payload=payload,
        receipt_id=receipt_id,
        commit=commit,
        request=request,
        sink=sink,
        position=INPUT_POSITION,
    )


def status(date):
    done = logged(date)
    phases = []
    for p in PHASES:
        qs = p["questions"]
        phases.append({"phase": p["phase"], "label": p["label"],
                       "done": [q["key"] for q in qs if q["key"] in done],
                       "remaining": [q["key"] for q in qs if q["key"] not in done]})
    part = {}
    for ph, label, q in ALL:
        if q["key"] not in done and q.get("slots"):
            prog = slot_progress(date, q)
            if any(s["filled"] for s in prog["slots"]):
                part[q["key"]] = prog
    payload = {"date": date, "timezone": TZ_NAME,
               "questions_version": REGISTRY.get("version"),
               "counts": REGISTRY_COUNTS,
               "phases": phases, "partials": part,
               "warnings": validate_answers(date),
               "paused": pause_mod.held(ANSWERS_DIR, date),
               "pause_reason": pause_mod.reason(ANSWERS_DIR, date),
               "next": next_question(date)}
    state = build_turn_state(
        date, payload["next"], warnings=payload["warnings"]
    )
    ack = dialogue_state_mod.make_acknowledgement(
        "status_reported",
        REPLIES.status_report.format(
            date=date, done=state["completed_questions"],
            total=state["total_questions"]),
        completed_questions=state["completed_questions"],
        total_questions=state["total_questions"],
    )
    attach_turn(
        payload, date, turn="status", outcome="status_reported",
        acknowledgement=ack, warnings=payload["warnings"], state=state,
    )
    record_reply_obligation(
        payload, date, "status", request={"mode": "status", "date": date}
    )
    return payload


def question_info(date, key):
    ph, label, q = ALL[KEY_INDEX[key]]
    sched = q.get("scheduled") or next(p["scheduled"] for p in PHASES if p["phase"] == ph)
    out = {"date": date, "phase": ph, "phase_label": label,
           "next_id": q["id"], "next_key": key,
           "scheduled": sched, "next_question": q["question"]}
    prog = slot_progress(date, q)
    if prog:
        out["slot_progress"] = prog
    return out

def nudged(date):
    """Keys of the questions a check-in already asked on this date."""
    return {m.group(1) for m in NUDGE_RE.finditer(read_answers(date))}

def show_proof(date):
    """Print whether each timed check-in ran, arrived and was answered."""
    asked = {m.group(1): m.group(0).split(" — ")[-1] for m in NUDGE_RE.finditer(read_answers(date))}
    store = reply_obligations_mod.ObligationStore(ANSWERS_DIR)
    off = bool(day_off_for(date))
    rows = [] if off else checkin_proof.report(
        store, PHASES, SCHEDULE, date, now_local(), asked, logged(date))
    print(json.dumps({"date": date, "day_off": off, "check_ins": rows,
                      "ok": not any(row["problem"] for row in rows)}, indent=2, ensure_ascii=False))

def save_arrival(date, key, channel, message_id):
    find(key)
    store = reply_obligations_mod.ObligationStore(ANSWERS_DIR)
    print(json.dumps({"key": key, **checkin_proof.confirm(store, date, key, channel, message_id)},
                     indent=2))

def due_key(date):
    """The question due now, or None. The clock only speaks for its own day."""
    now = now_local()
    if date != now.date().isoformat():
        return None
    return next(iter(due.open_keys(PHASES, SCHEDULE, logged(date), now)), None)

def is_open_checkin(date, key):
    """True for a daytime check-in that was asked, or is due, and has no answer.

    A daytime question stands alone, so earlier missed ones never block it.
    """
    return (ALL[KEY_INDEX[key]][0] == due.DAYTIME and key not in logged(date)
            and (key in nudged(date) or key == due_key(date)))

def follow_on(date, phase):
    """(question info, action) after an answer: finish the phase, then the clock.

    On any day but today there is no clock, so the order of the questions holds.
    """
    overall = next_question(date)
    if overall["next_key"] is None or date != now_local().date().isoformat():
        return overall, None
    if phase != due.DAYTIME:
        same = next_question(date, phase)
        if same["next_key"]:
            return same, None
    key = due_key(date)
    if key:
        return question_info(date, key), None
    return overall, nothing_due()

def nothing_due():
    return {"type": "phase_complete", "message": REPLIES.nothing_due}

def next_question(date, phase=None):
    done = logged(date)
    for ph, label, q in ALL:
        if phase and ph != phase:
            continue
        if q["key"] not in done:
            return question_info(date, q["key"])
    return {"date": date, "phase": phase, "next_id": None,
            "next_key": None, "next_question": None}

def find(key):
    match = [(ph, label, q) for ph, label, q in ALL if q["key"] == key]
    if not match:
        refuse(f"unknown key {key}. Fix: run --status and use the next_key it names.")
    return match[0]

def require_next(date, key, verb, late=False):
    ph, label, q = find(key)
    if late:
        info = logged(date).get(key)
        if info and not info.get("skipped"):
            refuse(f"{q['id']} {key} already logged. Fix: python3 flow/repair_amend.py --date {date} amend --key {key} --answer-file FILE --said-file SAID_FILE --reason TEXT (or reopen --key {key} to answer it again).")
        nxt_all = next_question(date)
        if nxt_all["next_key"] is not None and KEY_INDEX[key] > KEY_INDEX[nxt_all["next_key"]]:
            refuse(f"{q['id']} {key} is not missed yet — current next is "
                   f"{nxt_all['next_id']} {nxt_all['next_key']}. "
                   f"Fix: --late only backfills earlier missed/skipped questions; log in order.")
        sched = q.get("scheduled") or next(p["scheduled"] for p in PHASES if p["phase"] == ph)
        return ph, label, q, {"scheduled": sched, "next_key": key,
                              "next_id": q["id"], "phase": ph}
    if is_open_checkin(date, key):
        return ph, label, q, question_info(date, key)
    nxt = next_question(date, ph)
    if nxt["next_key"] is None:
        refuse(f"phase {ph} already complete for {date}. Fix: run --status.")
    if key != nxt["next_key"]:
        refuse(f"out of order in {ph}. Next is {nxt['next_id']} {nxt['next_key']}, got {key}. "
               f"Fix: ask and {verb} {nxt['next_key']} first; never skip or invent.")
    return ph, label, q, nxt

def append_block(date, block):
    try:
        ANSWERS_DIR.mkdir(parents=True, exist_ok=True)
        p = answers_path(date)
        header = "" if p.exists() else f"# Answers {date}\n"
        with p.open("a") as f:
            f.write(header + block)
        private_files.lock(ANSWERS_DIR)
    except OSError as e:
        refuse(f"cannot write answers file in {ANSWERS_DIR} (error: {e}). "
               f"Why: position and receipts cannot be recorded without a writable answers file. "
               f"Fix: check GET_WHAT_YOU_WANT_ANSWERS_DIR exists and is writable.")
    return p

def read_answer_file(path):
    p = Path(path)
    if not p.exists():
        refuse(f"answer file not found: {p}. "
               f"Why: verbatim answers come from a file; the runner will not invent or accept a missing answer. "
               f"Fix: write the verbatim answer to a file, then pass --answer-file.")
    if not p.is_file():
        refuse(f"answer file is not a regular file: {p}. "
               f"Why: the runner needs a single verbatim text file to read. "
               f"Fix: pass a file path.")
    try:
        return p.read_text()
    except OSError as e:
        refuse(f"cannot read answer file {p} (error: {e}). "
               f"Why: the answer file exists but this process cannot read it. "
               f"Fix: check permissions, then retry.")

def log_partial(date, key, slot, actual_dt, fragment, late=False):
    ph, label, q, nxt = require_next(date, key, "fill", late=late)
    if not q.get("slots"):
        refuse(f"{q['id']} {key} has no slots; it is a single-part question. "
               f"Fix: log the complete verbatim answer with --log.")
    names = [s["name"] for s in q["slots"]]
    if slot not in names:
        refuse(f"unknown slot {slot} for {q['id']} {key}. Slots: {', '.join(names)}. "
               f"Fix: re-run --partial with one of those slot names.")
    if not fragment.strip():
        refuse("empty fragment. Fix: pass the verbatim fragment, meandering included.")
    spec = next(s for s in q["slots"] if s["name"] == slot)
    filled = len(partials(date).get(key, {}).get(slot, []))
    if filled >= spec["max"]:
        refuse(f"slot {slot} for {q['id']} {key} is already full "
               f"({filled} of max {spec['max']}). Fix: fill a remaining slot or --log.")
    late_tag = " (late)" if late else ""
    actual_text = format_actual(actual_dt)
    p = append_block(date, f"\n#### partial {q['id']} {key} slot={slot} — actual {actual_text}{late_tag}\n"
                           f"{fragment.strip()}\n")
    prog = slot_progress(date, q)
    receipt = {
        "partial_logged": f"{q['id']} {key} slot={slot}" + (" (late)" if late else ""),
        "phase": ph, "date": date,
        "actual_et": actual_dt.strftime("%H:%M"),
        "actual_at": actual_dt.isoformat(timespec="seconds"),
        "timezone": TZ_NAME, "file": str(p),
        "file_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "fragment_sha256": hashlib.sha256(fragment.strip().encode()).hexdigest(),
        "slot_progress": prog,
        "question_still_open": not prog["complete"],
        "warnings": validate_answers(date),
        "next_step": ("--log " + key + " to complete" if prog["complete"]
                      else "ask for exactly: " + prog["remaining_text"]),
    }
    action_type = "log" if prog["complete"] else "ask"
    action = dialogue_state_mod.question_action(
        REGISTRY, key, scheduled=nxt["scheduled"], slot_progress=prog,
        action_type=action_type, phase=ph, phase_label=label,
    )
    state = build_turn_state(date, next_question(date), warnings=receipt["warnings"])
    ack = dialogue_state_mod.make_acknowledgement(
        "partial_logged",
        (REPLIES.partial_recorded_late if late
         else REPLIES.partial_recorded).format(
             id=q["id"], key=key, slot=slot),
        question_id=q["id"], question_key=key, slot=slot, late=bool(late),
        slots_complete=bool(prog["complete"]),
    )
    attach_turn(
        receipt, date, turn="partial", outcome="partial_logged",
        acknowledgement=ack, slot_progress=prog, next_action=action,
        warnings=receipt["warnings"], state=state,
    )
    record_reply_obligation(
        receipt, date, "partial", commit_path=p,
        request={"mode": "partial", "date": date, "key": key, "slot": slot,
                 "late": bool(late)},
    )
    emit(receipt)

def assemble_from_partials(date, q):
    have = partials(date).get(q["key"], {})
    parts = []
    for s in q["slots"]:
        parts.append(f"[{s['name']}]\n" + "\n".join(have.get(s["name"], [])))
    return "\n\n".join(parts)

def warn_if_installed_skill_is_old():
    """Name the fix when an installed copy of the skill no longer matches.

    An old copy can name commands that have since moved to flow/, so say so
    before the first question. One stderr line; the question is unchanged.
    """
    for folder in (CONFIG.get("install") or {}).get("skill_dirs", ()):
        folder = Path(folder).expanduser()
        try:
            ours = (folder / "BUNDLE_DIR").read_text("utf-8").strip() == str(HERE)
            old = (folder / "SKILL.md").read_bytes() != (HERE / "SKILL.md").read_bytes()
        except OSError:
            continue
        if ours and old:
            print(f"WARNING: the installed skill in {folder} is out of date, so some "
                  "of its commands may have moved. Fix: python3 scripts/install_skill.py, "
                  "then read SKILL.md again.", file=sys.stderr)

def file_commitments(date, key, index_ok=True):
    """File commitments from a committed answer.

    The answers file is already saved and stays the authority, so a failure
    here is one stderr line. It never changes the receipt or the exit code.
    """
    if not (HERE / "flow/commitment_ledger.py").exists():
        return
    try:
        import commitment_ledger
        commitment_ledger.extract(ANSWERS_DIR, date, key)
    except (Exception, SystemExit) as exc:
        if not index_ok:
            return
        print(f"WARNING: the answer is saved, but its commitments were not "
              f"filed ({exc}). Fix: python3 flow/commitment_ledger.py extract "
              f"--date {date} --key {key}", file=sys.stderr)

def refresh_capacity(date):
    """Return an earlier day's capacity row to the default at day start.

    The missing module returns quietly in an extracted bundle, and any
    problem stays silent so no receipt or question output changes.
    """
    if not (HERE / "flow/capacity.py").exists():
        return
    try:
        import capacity
        import store
        if date != clock.now(TZ).date().isoformat():
            return
        if not store.database_path(ANSWERS_DIR).exists():
            return
        capacity.start_of_day(ANSWERS_DIR)
    except (Exception, SystemExit):
        return


def day_off_for(date):
    """Return the day-off standby status for a date, or None.

    The missing module returns quietly in an extracted bundle, and any
    problem stays silent so no receipt or question output changes.
    """
    if not (HERE / "flow/unschedule.py").exists():
        return None
    try:
        import unschedule
        return unschedule.day_off_status(ANSWERS_DIR, date)
    except (Exception, SystemExit):
        return None


def log_answer(date, key, actual_dt, answer, late=False):
    ph, label, q, nxt = require_next(date, key, "log", late=late)
    if q.get("slots"):
        prog = slot_progress(date, q)
        if not prog["complete"]:
            refuse(f"{q['id']} {key} is incomplete — {prog['remaining_text']}. "
                   f"Fix: log each missing part verbatim with --partial {key} --slot <name>, "
                   f"then --log. The question stays open; never log a partial as complete.")
        if answer is None:
            answer = assemble_from_partials(date, q)
    elif answer is None:
        refuse(f"{q['id']} {key} is a single-part question and needs --answer-file. "
               f"Fix: pass --answer-file <verbatim file> (or use --partial if it has slots).")
    if answer is None or not answer.strip():
        refuse("empty answer. Fix: log the verbatim answer, meandering included.")
    sched = nxt["scheduled"]
    late_tag = " (late)" if late else ""
    actual_text = format_actual(actual_dt)
    block = f"### {q['id']} {key} — scheduled {sched}, actual {actual_text}{late_tag}\n{answer.strip()}\n"
    p = append_block(date, block)
    after = next_question(date, ph)
    receipt = {
        "logged": f"{q['id']} {key}" + (" (late)" if late else ""),
        "phase": ph, "date": date,
        "scheduled": sched,
        "actual_et": actual_dt.strftime("%H:%M"),
        "actual_at": actual_dt.isoformat(timespec="seconds"),
        "timezone": TZ_NAME, "file": str(p),
        "file_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "answer_sha256": hashlib.sha256(answer.strip().encode()).hexdigest(),
        "slots": slot_progress(date, q),
        "next_in_phase": after,
        "warnings": validate_answers(date),
    }
    following, close = follow_on(date, ph)
    state = build_turn_state(date, following, warnings=receipt["warnings"])
    ack = dialogue_state_mod.make_acknowledgement(
        "answer_logged",
        (REPLIES.answer_logged_late if late
         else REPLIES.answer_logged).format(id=q["id"], key=key),
        question_id=q["id"], question_key=key, late=bool(late),
    )
    attach_turn(
        receipt, date, turn="log", outcome="answer_logged", next_action=close,
        acknowledgement=ack, warnings=receipt["warnings"], state=state,
    )
    record_reply_obligation(
        receipt, date, "log", commit_path=p,
        request={"mode": "log", "date": date, "key": key,
                 "late": bool(late)},
    )
    index_ok = reply_obligations_mod.index_answer(p)
    file_commitments(date, key, index_ok=index_ok)
    emit(receipt)

def skip_answer(date, key):
    ph, label, q = find(key)
    if key in logged(date):
        refuse(f"{q['id']} {key} already logged/skipped. Fix: cannot skip twice.")
    nxt = question_info(date, key) if is_open_checkin(date, key) else next_question(date, ph)
    if nxt["next_key"] is None or key != nxt["next_key"]:
        refuse(f"can only skip the current question in {ph}. "
               f"Next is {nxt.get('next_id')} {nxt.get('next_key')}, got {key}. "
               f"Fix: skip in order, or run --status.")
    p = append_block(date, f"### {q['id']} {key} — skipped (no answer)\n")
    after = next_question(date, ph)
    warn = []
    if partials(date).get(key):
        warn.append(f"{key} skipped with existing partial fragments; backfill later with --late")
    receipt = {
        "skipped": f"{q['id']} {key}", "phase": ph, "date": date, "file": str(p),
        "next_in_phase": after,
        "warnings": warn + validate_answers(date),
    }
    following, close = follow_on(date, ph)
    state = build_turn_state(date, following, warnings=receipt["warnings"])
    ack = dialogue_state_mod.make_acknowledgement(
        "question_skipped",
        REPLIES.question_skipped.format(id=q["id"], key=key),
        question_id=q["id"], question_key=key,
    )
    attach_turn(
        receipt, date, turn="skip", outcome="question_skipped", next_action=close,
        acknowledgement=ack, warnings=receipt["warnings"], state=state,
    )
    record_reply_obligation(
        receipt, date, "skip", commit_path=p,
        request={"mode": "skip", "date": date, "key": key},
    )
    emit(receipt)

def help_first(date, turn):
    """While a crisis hold is on, every ask is the help text and nothing else."""
    payload = {"date": date}
    attach_turn(payload, date, turn=turn, outcome=crisis.OUTCOME,
                acknowledgement=dialogue_state_mod.make_acknowledgement(
                    crisis.OUTCOME, crisis.help_text()),
                state=build_turn_state(date, None))
    record_reply_obligation(payload, date, turn, request={"mode": turn, "date": date})
    emit(payload)

def paused_turn(date, turn):
    """While an ordinary pause is on, ask nothing and record no obligation."""
    nxt = next_question(date)
    payload = dict(nxt) if turn == "next" else {"date": date}
    attach_turn(payload, date, turn=turn, outcome=pause_mod.OUTCOME,
                acknowledgement=dialogue_state_mod.make_acknowledgement(
                    pause_mod.OUTCOME, pause_mod.message()),
                state=build_turn_state(date, nxt))
    emit(payload)

def ask_due(date):
    """Offer the check-in that fits the time, once for each slot."""
    if date != now_local().date().isoformat():
        refuse(f"--due reads the clock, and {date} is not today in {TZ_NAME}. "
               "Fix: leave --date out, or use --next for another day.")
    key = due_key(date)
    if key or day_off_for(date) or next_question(date)["next_key"] is None:
        return nudge(date, key)
    # Nothing is owed at a quiet time, so nothing goes in the reply ledger.
    payload = {"nudge": None, "date": date, "message": REPLIES.nothing_due,
               "next_step": "Stay quiet unless the person is here and asks. Then run --next."}
    attach_turn(payload, date, turn="due", outcome="nothing_due",
                acknowledgement=dialogue_state_mod.make_acknowledgement(
                    "nothing_due", REPLIES.nothing_due),
                next_action=nothing_due(), state=build_turn_state(date, next_question(date)))
    emit(payload)

def already_asked(date, key, by_slot):
    """A daytime slot is one question; any other slot is its whole phase."""
    ph = ALL[KEY_INDEX[key]][0]
    if not by_slot or ph == due.DAYTIME:
        return key in nudged(date)
    return any(ALL[KEY_INDEX[k]][0] == ph for k in nudged(date) if k in KEY_INDEX)

def nudge(date, due_now=None):
    standby = day_off_for(date)
    if standby:
        payload = {
            "nudge": "day_off",
            "date": date,
            "message": standby["standby_line"],
            "next_step": (
                "Say the message and ask nothing. If the person chooses to "
                "talk today, run --next --choose-to-talk."
            ),
        }
        nxt = next_question(date)
        state = build_turn_state(date, nxt)
        ack = dialogue_state_mod.make_acknowledgement(
            "day_off", standby["standby_line"],
        )
        attach_turn(
            payload, date, turn="nudge", outcome="day_off",
            acknowledgement=ack, state=state,
        )
        emit(payload)
        return
    nxt = question_info(date, due_now) if due_now else next_question(date)
    if nxt["next_key"] is None:
        payload = {"nudge": None, "message": REPLIES.day_complete_short,
                   "date": date}
        state = build_turn_state(date, nxt)
        ack = dialogue_state_mod.make_acknowledgement(
            "day_complete",
            REPLIES.day_complete_no_nudge.format(date=date),
        )
        attach_turn(
            payload, date, turn="nudge", outcome="day_complete",
            acknowledgement=ack, state=state,
        )
        record_reply_obligation(
            payload, date, "nudge",
            request={"mode": "nudge", "date": date},
        )
        emit(payload)
        return
    key = nxt["next_key"]
    state = build_turn_state(date, nxt)
    if already_asked(date, key, by_slot=bool(due_now)):
        payload = {"nudge": "already_sent", "date": date,
                   "next_id": nxt["next_id"], "next_key": key}
        ack = dialogue_state_mod.make_acknowledgement(
            "nudge_already_sent",
            REPLIES.nudge_already_sent.format(id=nxt["next_id"], key=key),
            question_id=nxt["next_id"], question_key=key,
        )
        attach_turn(
            payload, date, turn="nudge", outcome="nudge_already_sent",
            acknowledgement=ack, state=state,
        )
        record_reply_obligation(
            payload, date, "nudge",
            request={"mode": "nudge", "date": date},
        )
        emit(payload)
        return
    sent_at = now_local()
    block_path = append_block(
        date, f"\n#### nudge {key} — {format_actual(sent_at)}\n"
    )
    payload = {"nudge": "sent", "date": date,
               "next_id": nxt["next_id"], "next_key": key,
               "actual_et": sent_at.strftime("%H:%M"),
               "actual_at": sent_at.isoformat(timespec="seconds"),
               "timezone": TZ_NAME,
               "next_question": nxt["next_question"],
               "slot_progress": nxt.get("slot_progress")}
    ack = dialogue_state_mod.make_acknowledgement(
        "nudge_sent",
        REPLIES.nudge_sent.format(id=nxt["next_id"], key=key),
        question_id=nxt["next_id"], question_key=key,
    )
    attach_turn(
        payload, date, turn="nudge", outcome="nudge_sent",
        acknowledgement=ack, state=state,
    )
    record_reply_obligation(
        payload, date, "nudge", commit_path=block_path,
        request={"mode": "nudge", "date": date, "key": key},
    )
    emit(payload)

if __name__ == "__main__":
    ap = Parser(description=__doc__)
    ap.add_argument("--date", type=valid_date,
                    help=f"YYYY-MM-DD in configured timezone ({TZ_NAME}); --due uses today")
    ap.add_argument("--phase", choices=[p["phase"] for p in PHASES])
    ap.add_argument("--next", action="store_true")
    ap.add_argument("--choose-to-talk", action="store_true",
                    help="with --next on a day off: the person asked for a question")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--log", metavar="KEY")
    ap.add_argument("--partial", metavar="KEY")
    ap.add_argument("--skip", metavar="KEY")
    ap.add_argument("--nudge", action="store_true")
    ap.add_argument("--due", action="store_true",
                    help="ask the check-in that fits the time now, once")
    ap.add_argument("--proof", action="store_true",
                    help="show which check-ins ran, arrived and were answered")
    ap.add_argument("--arrived", metavar="KEY",
                    help="save proof that a check-in reached the person; needs --message-id")
    ap.add_argument("--message-id", help="the id the channel returned for the message")
    ap.add_argument("--channel", default="text", help="where the message went (default: text)")
    ap.add_argument("--say", action="store_true",
                    help="print only the words to speak and the command that saves the reply")
    ap.add_argument("--now", type=valid_actual_arg,
                    help="HH:MM or ISO-8601 time to use in place of the clock")
    ap.add_argument("--late", action="store_true",
                    help="allow out-of-order fill for a missed/skipped slot/question")
    ap.add_argument("--slot", help="slot name for --partial (see ssot/registry.json)")
    ap.add_argument("--actual-at", type=valid_actual_arg,
                    help="HH:MM or ISO-8601 timestamp (defaults to now in configured timezone)")
    ap.add_argument("--actual-et", type=valid_time,
                    help="compatibility alias for --actual-at HH:MM in configured timezone")
    ap.add_argument("--answer-file", help="file containing the verbatim answer/fragment")
    a = ap.parse_args()
    if not a.date:
        if not a.due:
            ap.error("the following arguments are required: --date")
        a.date = now_local().date().isoformat()
    ACTIVE_DATE = a.date
    SAY = a.say
    if a.now:
        NOW = resolve_actual(a.now, a.date)
    try:
        INPUT_POSITION = reply_obligations_mod.ObligationStore(
            ANSWERS_DIR
        ).answers_position(a.date)
    except reply_obligations_mod.ObligationError:
        pass  # the mode below reads the same file and refuses with one fix
    modes = [x for x in (a.status, a.next, a.nudge, a.due, a.proof, bool(a.arrived), bool(a.skip), bool(a.partial), bool(a.log)) if x]
    if len(modes) != 1:
        refuse("pick exactly one of --status/--next/--due/--nudge/--skip/--partial/--log/--proof/--arrived. Fix: run one command.")
    if a.slot and not a.partial:
        refuse("--slot only applies to --partial. Fix: use --partial KEY --slot NAME --answer-file FILE.")
    if a.actual_at and a.actual_et:
        refuse("use one of --actual-at or --actual-et, not both. Fix: pass --actual-at TIMESTAMP.")
    actual_arg = a.actual_at if a.actual_at else a.actual_et
    words = read_answer_file(a.answer_file) if a.answer_file and (a.log or a.partial) else None
    if crisis.has_phrase(words):
        # Before anything can refuse: help first, and the next question waits.
        IN_CRISIS = True
        crisis.hold(ANSWERS_DIR, a.date)
    if (a.next or a.nudge or a.due) and crisis.held(ANSWERS_DIR, a.date):
        help_first(a.date, "due" if a.due else "nudge" if a.nudge else "next")
    elif (a.next or a.nudge or a.due) and pause_mod.held(ANSWERS_DIR, a.date):
        paused_turn(a.date, "due" if a.due else "nudge" if a.nudge else "next")
    elif a.proof or a.arrived:
        try:
            if a.proof:
                show_proof(a.date)
            else:
                save_arrival(a.date, a.arrived, a.channel, a.message_id)
        except reply_obligations_mod.ObligationError as error:
            refuse(str(error))
    elif a.status:
        emit(status(a.date))
    elif a.next and not a.choose_to_talk and day_off_for(a.date):
        nudge(a.date)
    elif a.next:
        warn_if_installed_skill_is_old()
        refresh_capacity(a.date)
        nxt = next_question(a.date, a.phase)
        payload = dict(nxt)
        state = build_turn_state(a.date, nxt, phase_scope=a.phase)
        action = dialogue_state_mod.next_action_from_state(
            state, registry=REGISTRY
        )
        if action["type"] == "ask":
            outcome = "question_ready"
            ack = dialogue_state_mod.make_acknowledgement(
                "question_presented",
                REPLIES.question_ready.format(
                    id=action["id"], key=action["key"], phase=action["phase"]),
                question_id=action["id"], question_key=action["key"],
            )
        elif action["type"] == "complete":
            outcome = "day_complete"
            ack = dialogue_state_mod.make_acknowledgement(
                "day_complete",
                REPLIES.day_complete.format(date=a.date),
            )
        else:
            outcome = "phase_complete"
            ack = dialogue_state_mod.make_acknowledgement(
                "phase_complete",
                REPLIES.phase_complete.format(phase=action["phase"], date=a.date),
                phase=action["phase"],
            )
        attach_turn(
            payload, a.date, turn="next", outcome=outcome,
            acknowledgement=ack, phase_scope=a.phase,
            next_action=action, state=state,
        )
        record_reply_obligation(
            payload, a.date, "next",
            request={"mode": "next", "date": a.date, "phase": a.phase},
        )
        emit(payload)
    elif a.due:
        warn_if_installed_skill_is_old()
        refresh_capacity(a.date)
        ask_due(a.date)
    elif a.nudge:
        refresh_capacity(a.date)
        nudge(a.date)
    elif a.skip:
        skip_answer(a.date, a.skip)
    elif a.partial:
        if not (a.slot and a.answer_file):
            refuse("--partial needs --slot and --answer-file. Fix: pass both.")
        log_partial(a.date, a.partial, a.slot, resolve_actual(actual_arg, a.date),
                    words, a.late)
    elif a.log:
        log_answer(a.date, a.log, resolve_actual(actual_arg, a.date),
                   words, a.late)
    else:
        ap.print_help()
        sys.exit(2)
