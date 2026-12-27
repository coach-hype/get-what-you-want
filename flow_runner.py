#!/usr/bin/env python3
"""Get What You Want flow runner — deterministic session state machine.

What this is: the only way to ask/log Get What You Want questions.
Why it exists: LLM turns are stateless, there is no session state machine
in conversation, and context dilutes — so agents improvise questions and
logging lags behind a mode switch (Dec 24, 2026 drift). This runner holds
state outside the model: exact questions from questions.json (SSOT),
position derived from the append-only answers file, sequential-only logging.
Slot filling (v2.0.0, Dec 24, 2026): multi-part questions carry required
slots in questions.json. A partial answer ("Lack of money." = 1 of 3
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
How to use:
  flow_runner.py --date YYYY-MM-DD --next [--phase morning_excavation]
  flow_runner.py --date YYYY-MM-DD --partial KEY --slot NAME [--actual-et HH:MM] --answer-file FILE [--late]
  flow_runner.py --date YYYY-MM-DD --log KEY [--actual-et HH:MM] [--answer-file FILE] [--late]
  flow_runner.py --date YYYY-MM-DD --skip KEY
  flow_runner.py --date YYYY-MM-DD --nudge
  flow_runner.py --date YYYY-MM-DD --status
  (--answer-file is required for non-slot questions; for slot questions it
  is optional — without it, --log assembles the verbatim partial fragments.
   --actual-et defaults to now ET when omitted.)
Next step: ask only the exact question --next prints; if it shows slots
remaining, ask for exactly those parts; log verbatim; confirm.
Attribution: adapted from Dan Koe, "How to fix your entire life in 1 day";
see questions.json _about. Portable: Python 3 stdlib only, LLM-agnostic.
Answers dir defaults to ~/workspace/daily-questions; override with
GET_WHAT_YOU_WANT_ANSWERS_DIR when porting.
"""
import argparse, hashlib, json, os, re, sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ANSWERS_DIR = Path(os.environ.get("GET_WHAT_YOU_WANT_ANSWERS_DIR",
                                  Path.home() / "workspace/daily-questions"))
try:
    DATA = json.loads((HERE / "questions.json").read_text())
    PHASES = DATA["phases"]
except Exception as e:
    sys.exit(f"REFUSED: cannot load questions.json next to runner ({HERE}). "
             f"Why: questions.json is the wording/order SSOT and the runner will not ask from memory. "
             f"Error: {e}. Fix: restore questions.json in this folder.")
ALL = [(p["phase"], p["label"], q) for p in PHASES for q in p["questions"]]
KEY_INDEX = {q["key"]: i for i, (_, _, q) in enumerate(ALL)}
KEY_BY_KEY = {q["key"]: q for _, _, q in ALL}
KEY_BY_ID = {q["id"]: q for _, _, q in ALL}
# Legacy morning headers used "### Q1 pain_tolerate"; accept both.
LEGACY = {f"Q{i+1}": q["id"] for i, q in enumerate(PHASES[0]["questions"])}
PARTIAL_RE = re.compile(
    r"^#### partial (\S+) (\S+) slot=(\S+) — actual (\S+) ET.*?\n(.*?)(?=^#### partial |^### |\Z)",
    re.M | re.S)
LOGGED_RE = re.compile(r"^### (\S+) (\S+) — (.+)$", re.M)
NUDGE_RE = re.compile(r"^#### nudge (\S+).*$", re.M)

ET = ZoneInfo("America/New_York")

def refuse(msg):
    if "Why:" not in msg:
        head, _, fix = msg.partition("Fix:")
        msg = (f"{head.strip()} Why: the runner fails closed so answers stay verbatim and in order. "
               f"Fix:{fix}" if fix else f"{msg} Why: the runner fails closed so answers stay verbatim and in order.")
    sys.exit(f"REFUSED: {msg}")

def now_et():
    return datetime.now(ET).strftime("%H:%M")

class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(1, f"REFUSED: invalid arguments ({message}). "
                     f"Why: the runner needs a real --date (YYYY-MM-DD), valid --actual-et (HH:MM), "
                     f"and exactly one mode flag. "
                     f"Fix: correct the named argument and re-run; --help shows the shape.\n")

def valid_date(s):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        raise argparse.ArgumentTypeError("date must be YYYY-MM-DD")
    try:
        datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(f"{s} is not a real calendar date")
    return s

def valid_time(s):
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", s):
        raise argparse.ArgumentTypeError(f"actual-et must be HH:MM 24h (00:00-23:59), got {s}")
    return s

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

def logged(date):
    out = {}
    for m in LOGGED_RE.finditer(read_answers(date)):
        qid = LEGACY.get(m.group(1), m.group(1))
        rest = m.group(3)
        skipped = rest.lower().startswith("skipped") or "skipped" in rest.lower().split()
        am = re.search(r"actual (\S+) ET", rest)
        actual = am.group(1) if am else ("skipped" if skipped else "")
        sm = re.search(r"scheduled (.+?)(?:,|$)", rest)
        sched = sm.group(1).strip() if sm else ""
        out[m.group(2)] = {"id": qid, "scheduled": sched, "actual_et": actual,
                           "skipped": skipped}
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
    for m in PARTIAL_RE.finditer(text):
        qid, key, slot = m.group(1), m.group(2), m.group(3)
        q = KEY_BY_KEY.get(key)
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
    return {"date": date, "questions_version": DATA.get("version"),
            "phases": phases, "partials": part,
            "warnings": validate_answers(date),
            "next": next_question(date)}

def next_question(date, phase=None):
    done = logged(date)
    for ph, label, q in ALL:
        if phase and ph != phase: continue
        if q["key"] not in done:
            sched = q.get("scheduled") or next(p["scheduled"] for p in PHASES if p["phase"] == ph)
            out = {"date": date, "phase": ph, "phase_label": label,
                   "next_id": q["id"], "next_key": q["key"],
                   "scheduled": sched, "next_question": q["question"]}
            prog = slot_progress(date, q)
            if prog:
                out["slot_progress"] = prog
            return out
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
            refuse(f"{q['id']} {key} already logged. Fix: edit the answers file manually to revise.")
        nxt_all = next_question(date)
        if nxt_all["next_key"] is not None and KEY_INDEX[key] > KEY_INDEX[nxt_all["next_key"]]:
            refuse(f"{q['id']} {key} is not missed yet — current next is "
                   f"{nxt_all['next_id']} {nxt_all['next_key']}. "
                   f"Fix: --late only backfills earlier missed/skipped questions; log in order.")
        sched = q.get("scheduled") or next(p["scheduled"] for p in PHASES if p["phase"] == ph)
        return ph, label, q, {"scheduled": sched, "next_key": key,
                              "next_id": q["id"], "phase": ph}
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
        with p.open("a") as f: f.write(header + block)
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

def log_partial(date, key, slot, actual_et, fragment, late=False):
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
    p = append_block(date, f"\n#### partial {q['id']} {key} slot={slot} — actual {actual_et} ET{late_tag}\n"
                           f"{fragment.strip()}\n")
    prog = slot_progress(date, q)
    print(json.dumps({
        "partial_logged": f"{q['id']} {key} slot={slot}" + (" (late)" if late else ""),
        "phase": ph, "date": date,
        "actual_et": actual_et, "file": str(p),
        "file_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "fragment_sha256": hashlib.sha256(fragment.strip().encode()).hexdigest(),
        "slot_progress": prog,
        "question_still_open": not prog["complete"],
        "warnings": validate_answers(date),
        "next_step": ("--log " + key + " to complete" if prog["complete"]
                      else "ask for exactly: " + prog["remaining_text"]),
    }, indent=2))

def assemble_from_partials(date, q):
    have = partials(date).get(q["key"], {})
    parts = []
    for s in q["slots"]:
        parts.append(f"[{s['name']}]\n" + "\n".join(have.get(s["name"], [])))
    return "\n\n".join(parts)

def log_answer(date, key, actual_et, answer, late=False):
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
    block = f"### {q['id']} {key} — scheduled {sched}, actual {actual_et} ET{late_tag}\n{answer.strip()}\n"
    p = append_block(date, block)
    after = next_question(date, ph)
    print(json.dumps({
        "logged": f"{q['id']} {key}" + (" (late)" if late else ""),
        "phase": ph, "date": date,
        "scheduled": sched, "actual_et": actual_et, "file": str(p),
        "file_sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
        "answer_sha256": hashlib.sha256(answer.strip().encode()).hexdigest(),
        "slots": slot_progress(date, q),
        "next_in_phase": after,
        "warnings": validate_answers(date),
    }, indent=2))

def skip_answer(date, key):
    ph, label, q = find(key)
    if key in logged(date):
        refuse(f"{q['id']} {key} already logged/skipped. Fix: cannot skip twice.")
    nxt = next_question(date, ph)
    if nxt["next_key"] is None or key != nxt["next_key"]:
        refuse(f"can only skip the current question in {ph}. "
               f"Next is {nxt.get('next_id')} {nxt.get('next_key')}, got {key}. "
               f"Fix: skip in order, or run --status.")
    p = append_block(date, f"### {q['id']} {key} — skipped (no answer)\n")
    after = next_question(date, ph)
    warn = []
    if partials(date).get(key):
        warn.append(f"{key} skipped with existing partial fragments; backfill later with --late")
    print(json.dumps({
        "skipped": f"{q['id']} {key}", "phase": ph, "date": date, "file": str(p),
        "next_in_phase": after,
        "warnings": warn + validate_answers(date),
    }, indent=2))

def nudge(date):
    nxt = next_question(date)
    if nxt["next_key"] is None:
        print(json.dumps({"nudge": None, "message": "day complete", "date": date}))
        return
    key = nxt["next_key"]
    if any(m.group(1) == key for m in NUDGE_RE.finditer(read_answers(date))):
        print(json.dumps({"nudge": "already_sent", "date": date,
                          "next_id": nxt["next_id"], "next_key": key}))
        return
    append_block(date, f"\n#### nudge {key} — {now_et()} ET\n")
    print(json.dumps({"nudge": "sent", "date": date,
                      "next_id": nxt["next_id"], "next_key": key,
                      "next_question": nxt["next_question"],
                      "slot_progress": nxt.get("slot_progress")}, indent=2))

if __name__ == "__main__":
    ap = Parser(description=__doc__)
    ap.add_argument("--date", required=True, type=valid_date, help="YYYY-MM-DD ET")
    ap.add_argument("--phase", choices=[p["phase"] for p in PHASES])
    ap.add_argument("--next", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--log", metavar="KEY")
    ap.add_argument("--partial", metavar="KEY")
    ap.add_argument("--skip", metavar="KEY")
    ap.add_argument("--nudge", action="store_true")
    ap.add_argument("--late", action="store_true",
                    help="allow out-of-order fill for a missed/skipped slot/question")
    ap.add_argument("--slot", help="slot name for --partial (see questions.json)")
    ap.add_argument("--actual-et", type=valid_time, help="HH:MM 24h (defaults to now ET)")
    ap.add_argument("--answer-file", help="file containing the verbatim answer/fragment")
    a = ap.parse_args()
    modes = [x for x in (a.status, a.next, a.nudge, bool(a.skip), bool(a.partial), bool(a.log)) if x]
    if len(modes) != 1:
        refuse("pick exactly one of --status/--next/--nudge/--skip/--partial/--log. Fix: run one command.")
    if a.slot and not a.partial:
        refuse("--slot only applies to --partial. Fix: use --partial KEY --slot NAME --answer-file FILE.")
    if a.status:
        print(json.dumps(status(a.date), indent=2))
    elif a.next:
        print(json.dumps(next_question(a.date, a.phase), indent=2))
    elif a.nudge:
        nudge(a.date)
    elif a.skip:
        skip_answer(a.date, a.skip)
    elif a.partial:
        if not (a.slot and a.answer_file):
            refuse("--partial needs --slot and --answer-file. Fix: pass both.")
        log_partial(a.date, a.partial, a.slot, a.actual_et or now_et(),
                    read_answer_file(a.answer_file), a.late)
    elif a.log:
        log_answer(a.date, a.log, a.actual_et or now_et(),
                   read_answer_file(a.answer_file) if a.answer_file else None, a.late)
    else:
        ap.print_help(); sys.exit(2)
