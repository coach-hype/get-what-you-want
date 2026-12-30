#!/usr/bin/env python3
"""Meta-talk and control router with design pause.

What this is: a deterministic allowlisted router in `flow/meta_router.py` that
separates process talk from answers before any answer logging happens. It
recognizes status, repeat, skip, pause/resume, change, why/attribution, help,
and design talk; anything else routes as an answer candidate for the runner.

Why it exists: a person asks "what's left?", "can I skip this?", or talks about
how the system is designed. If that talk is logged as an answer, verbatim
answers and position break. If design talk silently builds something, the flow
and repository change without approval.

Benefits: meta talk is annotated and retained verbatim in an append-only
journal without filling an answer slot, position stays unchanged unless an
explicit control command is executed through the runner, and design talk
pauses the flow and records that no build is authorized.

How to use:
  python3 flow/meta_router.py --answers-dir DIR --date DATE route \\
    --utterance-file FILE [--execute] [--key KEY]
  python3 flow/meta_router.py --answers-dir DIR --date DATE status
  python3 flow/meta_router.py --answers-dir DIR --date DATE records
Next step: route the next utterance with `route` before logging; if it returns
intent `answer`, pass the verbatim words to flow_runner.py. Portable: Python 3
stdlib only.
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
import uuid
from datetime import timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import clock  # noqa: E402
import crisis  # noqa: E402
import registry as registry_mod  # noqa: E402
import repair_amend as ra  # noqa: E402
import reply_obligations as ro  # noqa: E402
from ssot import loader  # noqa: E402

META_ROUTER_VERSION = "1.0.0"
ALLOWED_INTENTS = ("answer", "meta", "control", "design_talk")
ALLOWED_CONTROLS = ("status", "repeat", "skip", "pause", "resume", "change")
_CONFIG = loader.load_config()
_WORDING = _CONFIG.wording
_REPLIES = _CONFIG.replies
_LAUNCH = _CONFIG.launch
LOW_CONFIDENCE = _CONFIG.router.low_confidence
# Which route each list of whole-sentence patterns in the SSOT leads to.
PATTERN_ROUTES = (
    ("pause_patterns", ("control", "pause", "control_pattern")),
    ("skip_patterns", ("control", "skip", "control_pattern")),
    ("repeat_patterns", ("control", "repeat", "control_pattern")),
    ("change_patterns", ("control", "change", "control_pattern")),
    ("late_addition_patterns", ("control", "change", "late_addition")),
    ("explain_patterns", ("meta", "explain", "meta_explain")),
)
ATTRIBUTION_LINKS = {
    "letter": _LAUNCH.letter_url,
    "x_post": _LAUNCH.x_post_url,
    "instagram": _LAUNCH.breakdown_url,
}
ATTRIBUTION_TEXT = _WORDING.attribution.format(
    article_title=_LAUNCH.article_title, letter_url=_LAUNCH.letter_url,
    x_post_url=_LAUNCH.x_post_url, breakdown_url=_LAUNCH.breakdown_url,
)
HELP_TEXT = _WORDING.help
DESIGN_PAUSE_TEXT = _WORDING.design_paused.format(
    place_unchanged=_WORDING.place_unchanged)
PAUSE_TEXT = _WORDING.paused.format(place_unchanged=_WORDING.place_unchanged)
RESUME_TEXT = _WORDING.resumed
UNSURE_TEXT = _WORDING.unsure


class MetaRouterError(ro.ObligationError):
    """Fail-closed error naming what failed, why, and the one fix."""


def utc_now():
    return clock.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalize(text):
    return re.sub(r"\s+", " ", text.strip().lower()).strip(" \t\n.!?,;:\"'")


def _registry_question(key):
    registry = registry_mod.load_registry(HERE)
    for phase in registry["phases"]:
        for question in phase["questions"]:
            if question["key"] == key:
                return phase, question
    return None, None


def _position(answers_dir, date):
    state = ra.effective_state(answers_dir, date)
    return state["position"]


def _last_asked(answers_dir, date, state):
    """The question last put to the person, while it is still unanswered.

    A check-in follows the clock, so it can sit past an unfinished morning.
    """
    receipts = ro.ObligationStore(answers_dir)._read_map("receipts.json").values()
    turns = [r for r in receipts if r.get("date") == date and r.get("reply_kind") != "refusal"]
    if not turns:
        return None
    last = max(turns, key=lambda r: (r.get("position") or 0, r.get("sequence") or 0))
    action = last["response"]["turn_envelope"]["next_action"]
    key = action.get("key") if action["type"] in ("ask", "log") else None
    if key in {a["key"] for a in state["answers"]} or any(a.get("open") for a in state["answers"]):
        return None  # answered already, or a reopened question comes first
    return key


def _current_action(answers_dir, date, registry):
    state = ra.effective_state(answers_dir, date)
    pos = state["position"]
    if crisis.held(answers_dir, date):
        return pos, crisis.action()
    key = _last_asked(answers_dir, date, state) or pos["next_key"]
    if key is None:
        return pos, {
            "type": "complete",
            "message": _REPLIES.day_complete_all_done.format(date=date),
        }
    phase, question = _registry_question(key)
    action = {
        "type": "ask",
        "id": question["id"],
        "key": question["key"],
        "phase": phase["phase"],
        "phase_label": phase.get("label", phase["phase"]),
        "question": question["question"],
    }
    if question.get("slots"):
        have = state["partials"].get(key, {}).get("slots", {})
        remaining = []
        slots = []
        for slot in question["slots"]:
            n = len(have.get(slot["name"], []))
            slots.append({
                "name": slot["name"], "filled": n, "min": slot["min"],
                "max": slot["max"],
            })
            if n < slot["min"]:
                remaining.append(
                    f"{slot['min'] - n} more {slot['name']} ({slot['label']})"
                )
        progress = {
            "slots": slots, "complete": not remaining,
            "remaining": remaining,
            "remaining_text": (
                "all slots full" if not remaining
                else "need " + " + ".join(remaining)
            ),
        }
        action["slot_progress"] = progress
        action["ask_for"] = progress["remaining_text"]
    return pos, action


class MetaJournal:
    """Append-only meta/control talk journal beside answers (no answer text)."""

    def __init__(self, store, date):
        self.store = store
        self.date = ra.require_date(date)
        self.path = store.state_dir / f"meta-{self.date}.jsonl"
        self.state_path = store.state_dir / f"router-{self.date}.json"

    def read(self):
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return []
        except OSError as exc:
            raise MetaRouterError(
                f"cannot read meta journal {self.path} (error: {exc}).",
                "meta talk must remain readable without touching answers.",
                "check permissions on the answers directory and retry.",
            ) from exc
        events = []
        complete = data[: data.rfind(b"\n") + 1]
        for line in complete.decode("utf-8").splitlines():
            if line.strip():
                events.append(json.loads(line))
        return events

    def append(self, record):
        self.store.state_dir.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n"
        with self.path.open("ab+") as handle:
            handle.seek(0)
            data = handle.read()
            complete = data.rfind(b"\n") + 1
            if complete != len(data):
                handle.truncate(complete)
            handle.write(line.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())

    def read_state(self):
        if not self.state_path.exists():
            return {"paused": False, "pause_reason": None, "updated_at": None}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise MetaRouterError(
                f"cannot read router pause state {self.state_path} (error: {exc}).",
                "design pause must be known before a prompt can fire.",
                "repair or move the damaged router state file aside, then run status.",
            ) from exc
        return {
            "paused": bool(data.get("paused")),
            "pause_reason": data.get("pause_reason"),
            "updated_at": data.get("updated_at"),
        }

    def write_state(self, *, paused, reason):
        if paused and crisis.held(self.store.answers_dir, self.date):
            reason = crisis.REASON  # only resume ends a crisis hold
        self.store.state_dir.mkdir(parents=True, exist_ok=True)
        data = {
            "paused": bool(paused),
            "pause_reason": reason if paused else None,
            "updated_at": utc_now(),
        }
        tmp = self.state_path.with_name(
            f".{self.state_path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
        )
        tmp.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n",
                       encoding="utf-8")
        os.replace(tmp, self.state_path)
        return data


def _without_leading_filler(text, filler):
    """Return text with one leading filler phrase removed, or None."""
    phrase = _normalize(filler) if isinstance(filler, str) else ""
    if not phrase or not text.startswith(phrase):
        return None
    end = len(phrase)
    if end < len(text) and text[end] not in " \t,.;:!?-'":
        return None
    rest = re.sub(r"\s+", " ", text[end:]).strip(" \t\n.!?,;:\"'")
    return rest or None


def classify(utterance):
    """Deterministic allowlist classifier. Returns (intent, control, matched)."""
    if not isinstance(utterance, str) or not utterance.strip():
        return "unclear", None, "empty"
    text = _normalize(utterance)
    result = _classify_normalized(text)
    if result[2] != "default_answer":
        return result
    for filler in _CONFIG.router.leading_fillers or ():
        stripped = _without_leading_filler(text, filler)
        if stripped is None:
            continue
        result = _classify_normalized(stripped)
        if result[2] != "default_answer":
            return result
    return result


def _classify_normalized(text):
    # Design talk is checked before generic meta so it always pauses the flow.
    design_patterns = (
        r"^design talk\b",
        r"\b(talk|speak) (about|on) the design\b",
        r"\bthe design of (this|the) (system|flow|app|repo)\b",
        r"^how would you (build|design|architect)\b",
        r"\bsystem (design|architecture)\b",
        r"\b(architecture|implementation) (plan|of this|for this)\b",
        r"\b(build|redesign) (the )?(app|system|flow|repo|website)\b",
        r"^can we design\b",
        r"\bdesign (talk|pause)\b",
    )
    if any(re.search(pattern, text) for pattern in design_patterns):
        return "design_talk", None, "design_talk"
    # Meta questions about process/talk never become controls or answers.
    meta_patterns = (
        r"^can i skip\b",
        r"^should i skip\b",
        r"^what does .+ mean\b",
        r"^what is this (question|asking)\b",
        r"^why (are you|is this|do you) (asking|ask)\b",
        r"^where (is this|does this come) from\b",
        r"^who (made|wrote|created) this\b",
        r"^what'?s left\b",
        r"^what is left\b",
        r"^how many (questions )?(are )?(left|remain)\b",
        r"^where am i\b",
        r"^(status|progress)\b$",
        r"^help\b",
        r"^how (do|does) (i|this) (use|work)\b",
        r"^what'?s next\b",
        r"^what is the next question\b",
        r"^can you repeat\b",
        r"^say that again\b",
        r"^repeat\b",
        r"^why this question\b",
    )
    for pattern in meta_patterns:
        if re.search(pattern, text):
            if re.search(r"^(can i skip|should i skip)", text):
                return "meta", "skip_meta", "meta_skip"
            if re.search(r"^(where (is this|does this come) from|who (made|wrote|created) this)", text):
                return "meta", "attribution", "meta_attribution"
            if re.search(r"^(what'?s left|what is left|how many (questions )?(are )?(left|remain)|where am i|status|progress)", text):
                return "control", "status", "status"
            if re.search(r"^(repeat|can you repeat|say that again|what was the question|what is the next question)", text):
                return "control", "repeat", "repeat"
            if re.search(r"^(help|how (do|does) (i|this) (use|work))", text):
                return "meta", "help", "meta_help"
            if re.search(r"^(why this question|what does .+ mean|what is this (question|asking))", text):
                return "meta", "explain", "meta_explain"
            if re.search(r"^(why (are you|is this|do you) (asking|ask))", text):
                return "meta", "explain", "meta_explain"
            return "meta", "process", "meta"
    for name, routed in PATTERN_ROUTES:
        if any(re.fullmatch(p, text) for p in getattr(_CONFIG.router, name) or ()):
            return routed
    control_map = {
        "skip": "skip",
        "skip this": "skip",
        "skip it": "skip",
        "skip this question": "skip",
        "pause": "pause",
        "pause the flow": "pause",
        "resume": "resume",
        "resume the flow": "resume",
        "continue": "resume",
        "status": "status",
        "what's left": "status",
        "whats left": "status",
        "progress": "status",
        "repeat": "repeat",
        "repeat that": "repeat",
        "say that again": "repeat",
        "change": "change",
        "change that": "change",
        "change my answer": "change",
        "change answer": "change",
        "amend that": "change",
        "fix my answer": "change",
        "why this question": "meta",
        "help": "control_help",
        "design talk": "design_talk",
    }
    if text in control_map:
        value = control_map[text]
        if value in ALLOWED_CONTROLS:
            return "control", value, "control_exact"
        if value in ("meta", "control_help"):
            return "meta", value, "meta_exact"
        if value == "design_talk":
            return "design_talk", None, "design_talk"
    skip_key = re.match(r"^skip ([a-z0-9_]+)$", text)
    if skip_key and skip_key.group(1) not in ("this", "it", "question"):
        if _registry_question(skip_key.group(1))[1] is not None:
            return "control", "skip", "control_skip_key"
    change_key = re.match(r"^(change|amend) ([a-z0-9_]+)$", text)
    if change_key:
        return "control", "change", "control_change_key"
    return "answer", None, "default_answer"


class MetaRouter:
    """Route one utterance without logging meta talk as an answer."""

    def __init__(self, answers_dir, *, date):
        self.answers_dir = Path(answers_dir).expanduser()
        self.date = ra.require_date(date)
        self.store = ro.ObligationStore(self.answers_dir)
        self.journal = MetaJournal(self.store, self.date)
        self.registry = registry_mod.load_registry(HERE)

    def _record(self, utterance, utt_sha, intent, control, matched, *, confidence,
                position_before, position_after, design_talk, paused,
                response, builds_authorized=False):
        record = {
            "meta_version": META_ROUTER_VERSION,
            "record_id": "meta_" + uuid.uuid4().hex[:16],
            "date": self.date,
            "at": utc_now(),
            "intent": intent,
            "control": control,
            "matched": matched,
            "confidence": confidence,
            "design_talk": bool(design_talk),
            "flow_paused": bool(paused),
            "position_before": position_before,
            "position_after": position_after,
            "position_unchanged": position_before == position_after,
            "answer_written": False,
            "fills_answer_slot": False,
            "builds_authorized": bool(builds_authorized),
            "response": response,
            "utterance": utterance,
            "utterance_sha256": utt_sha,
        }
        self.journal.append(record)
        return record

    def _last_logged_key(self):
        path = self.answers_dir / f"answers-{self.date}.md"
        if not path.exists():
            return None
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return None
        logged = [
            block for block in ro.parse_answer_blocks(text)
            if block.get("kind") == "log" and block.get("key")
        ]
        return logged[-1]["key"] if logged else None

    def route(self, utterance, *, classifier=None, execute=False, key=None):
        """Classify and annotate one utterance. Never writes an answer."""
        if not isinstance(utterance, str) or not utterance.strip():
            raise MetaRouterError(
                "empty utterance.",
                "a router turn needs spoken or written words to route.",
                "pass the verbatim utterance, then retry.",
            )
        utt_sha = sha256_text(utterance)
        pos_before = _position(self.answers_dir, self.date)
        if crisis.has_phrase(utterance):
            return self._crisis(utt_sha, pos_before)
        intent, control, matched = classify(utterance)
        confidence = 1.0 if matched != "default_answer" else 0.5  # ssot-ok: a different ratio
        clarify = None
        if classifier is not None:
            try:
                result = classifier(utterance)
                label = result.get("label") if isinstance(result, dict) else None
                conf = float(result.get("confidence", 0)) if isinstance(result, dict) else 0.0
            except Exception:
                label, conf = None, 0.0
            if label not in ALLOWED_INTENTS or conf < LOW_CONFIDENCE:
                clarify = UNSURE_TEXT
                intent, control, matched = "clarify", None, "low_confidence"
                confidence = conf
            elif intent == "answer":
                intent, confidence = label, conf
                if label == "control":
                    control = None
                    matched = "classifier_control"
                elif label == "meta":
                    matched = "classifier_meta"
                elif label == "design_talk":
                    matched = "classifier_design_talk"
        self.journal.read_state()  # refuse a damaged record before acting on it
        response = ""
        design_talk = intent == "design_talk"
        executed = False
        runner_receipt = None
        status_after = None
        next_action = None
        target_key = None
        commands = []
        build_authorized = False
        if intent == "answer":
            response = _REPLIES.answer_routed
        elif clarify is not None:
            response = clarify
        elif intent == "design_talk":
            with self.store._locked():
                status_after = self.journal.write_state(
                    paused=True, reason="design_talk"
                )
            response = DESIGN_PAUSE_TEXT
            commands = []
        elif intent == "meta":
            if control == "help":
                response = HELP_TEXT
            elif control == "attribution":
                response = ATTRIBUTION_TEXT
            elif control == "skip_meta":
                response = _REPLIES.skip_needs_command
            elif control == "explain":
                response = _REPLIES.meta_retained
            else:
                response = _REPLIES.process_talk_retained
        elif intent == "control":
            if control == "status":
                pos, action = _current_action(
                    self.answers_dir, self.date, self.registry
                )
                response = (
                    _REPLIES.status_next.format(
                        date=self.date, id=action.get("id"),
                        key=action.get("key"))
                    if action.get("type") == "ask"
                    else action.get("message", _REPLIES.day_complete_short)
                )
            elif control == "repeat":
                pos, action = _current_action(
                    self.answers_dir, self.date, self.registry
                )
                if action.get("type") == "ask":
                    response = action["question"]
                else:
                    response = action.get(
                        "message", _REPLIES.day_complete_short)
            elif control == "pause":
                if execute:
                    with self.store._locked():
                        status_after = self.journal.write_state(
                            paused=True, reason="user_pause"
                        )
                    executed = True
                response = PAUSE_TEXT
            elif control == "resume":
                if execute:
                    with self.store._locked():
                        status_after = self.journal.write_state(
                            paused=False, reason=None
                        )
                    executed = True
                response = RESUME_TEXT
            elif control == "change":
                if matched == "late_addition":
                    target_key = key or self._last_logged_key()
                    response = _REPLIES.change_needs_target
                    commands = [
                        f"python3 flow/repair_amend.py amend --key {target_key} "
                        "--append --answer-file FILE --said-file SAID_FILE"
                        if target_key else
                        "python3 flow/repair_amend.py amend --answer-file FILE "
                        "--said-file SAID_FILE"
                    ]
                else:
                    response = _REPLIES.change_needs_target
                    commands = [
                        "python3 flow/repair_amend.py amend --answer-file FILE "
                        "--said-file SAID_FILE"
                    ]
            elif control == "skip":
                target_key = key
                if target_key is None:
                    m = re.match(r"^skip ([a-z0-9_]+)$", _normalize(utterance))
                    if m and _registry_question(m.group(1))[1] is not None:
                        target_key = m.group(1)
                if execute:
                    if self.journal.read_state()["paused"]:
                        raise MetaRouterError(
                            f"cannot skip on {self.date}: the flow is paused.",
                            "design talk or an explicit pause holds the flow.",
                            "say resume and run resume --execute first, then skip.",
                        )
                    pos, action = _current_action(
                        self.answers_dir, self.date, self.registry
                    )
                    if action.get("type") != "ask":
                        raise MetaRouterError(
                            f"cannot skip on {self.date}: the day is complete.",
                            "there is no current question to skip.",
                            f"run flow_runner.py --date {self.date} --status.",
                        )
                    target_key = target_key or action["key"]
                    env = dict(os.environ)
                    env["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(self.answers_dir)
                    proc = subprocess.run(
                        [sys.executable, str(HERE / "flow_runner.py"),
                         "--date", self.date, "--skip", target_key],
                        env=env, capture_output=True, text=True,
                    )
                    if proc.returncode != 0:
                        raise MetaRouterError(
                            f"runner refused skip {target_key}: {proc.stderr.strip()}",
                            "only the runner changes position, and only for the current question.",
                            "run status, then skip the exact current key explicitly.",
                        )
                    runner_receipt = json.loads(proc.stdout)
                    executed = True
                    response = _REPLIES.skipped_as_commanded.format(
                        key=runner_receipt.get("skipped"))
                else:
                    response = _REPLIES.skip_recognized
            else:
                response = _REPLIES.control_recognized
        pos_after = _position(self.answers_dir, self.date)
        paused_after = (
            status_after["paused"] if isinstance(status_after, dict)
            else self.journal.read_state()["paused"]
        )
        if intent == "answer" or clarify is not None:
            # Answer candidates are not retained in the meta journal.
            pass
        else:
            self._record(
                utterance, utt_sha, intent, control, matched, confidence=confidence,
                position_before=pos_before, position_after=pos_after,
                design_talk=design_talk, paused=paused_after,
                response=response, builds_authorized=build_authorized,
            )
        if paused_after and not design_talk:
            commands = []
            next_action = None
        elif intent in ("meta", "control", "design_talk", "clarify"):
            if intent == "design_talk":
                next_action = None
            else:
                _pos, next_action = _current_action(
                    self.answers_dir, self.date, self.registry
                )
        result = {
            "ok": True,
            "meta_router_version": META_ROUTER_VERSION,
            "date": self.date,
            "intent": intent,
            "control": control,
            "matched": matched,
            "confidence": confidence,
            "utterance_sha256": utt_sha,
            "annotated": intent != "answer",
            "meta_retained": intent != "answer",
            "answer_written": False,
            "fills_answer_slot": False,
            "position_before": pos_before,
            "position_after": pos_after,
            "position_unchanged": pos_before == pos_after,
            "flow_paused": bool(paused_after),
            "paused": bool(paused_after),
            "design_talk": bool(design_talk),
            "build_authorized": build_authorized,
            "executed": executed,
            "response": response,
            "clarifying_question": clarify,
            "commands": commands,
            "next_action": next_action,
            "target_key": target_key,
            "runner_receipt": runner_receipt,
        }
        return result

    def _crisis(self, utt_sha, position):
        """Help is the whole reply. The words are not kept in the meta journal."""
        crisis.hold(self.answers_dir, self.date)
        return {
            "ok": True,
            "meta_router_version": META_ROUTER_VERSION,
            "date": self.date,
            "intent": crisis.REASON,
            "control": None,
            "matched": "crisis_phrase",
            "confidence": 1.0,  # ssot-ok: a certain match
            "utterance_sha256": utt_sha,
            "annotated": False,
            "meta_retained": False,
            "answer_written": False,
            "fills_answer_slot": False,
            "position_before": position,
            "position_after": position,
            "position_unchanged": True,
            "flow_paused": True,
            "paused": True,
            "design_talk": False,
            "build_authorized": False,
            "executed": False,
            "response": crisis.help_text(),
            "clarifying_question": None,
            "commands": [],
            "next_action": crisis.action(),
            "target_key": None,
            "runner_receipt": None,
        }

    def status(self):
        pos, action = _current_action(self.answers_dir, self.date, self.registry)
        state = self.journal.read_state()
        return {
            "ok": True,
            "meta_router_version": META_ROUTER_VERSION,
            "date": self.date,
            "paused": state["paused"],
            "pause_reason": state["pause_reason"],
            "updated_at": state["updated_at"],
            "position": pos,
            "next_action": action,
            "meta_records": len(self.journal.read()),
        }

    def records(self):
        return {
            "ok": True,
            "meta_router_version": META_ROUTER_VERSION,
            "date": self.date,
            "records": self.journal.read(),
            "state": self.journal.read_state(),
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("route", "status", "records"))
    parser.add_argument("--answers-dir", help="answers directory holding state")
    parser.add_argument("--date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--utterance-file", help="verbatim utterance file")
    parser.add_argument("--key", help="explicit question key for a skip command")
    parser.add_argument("--execute", action="store_true",
                        help="execute an explicit control command through the runner")
    parser.add_argument("--classifier-label", choices=ALLOWED_INTENTS,
                        help="optional LLM/classifier label from the allowlist")
    parser.add_argument("--confidence", type=float,
                        help="confidence for --classifier-label")
    args = parser.parse_args(argv)
    try:
        answers_dir = ro.resolve_answers_dir(args.answers_dir)
        if not answers_dir.exists():
            raise MetaRouterError(
                f"answers directory does not exist: {answers_dir}.",
                "meta records and position live beside the answers file.",
                "pass the real answers directory or create it first.",
            )
        router = MetaRouter(answers_dir, date=args.date)
        if args.command == "status":
            result = router.status()
        elif args.command == "records":
            result = router.records()
        else:
            if not args.utterance_file:
                raise MetaRouterError(
                    "route needs --utterance-file.",
                    "verbatim words must be passed safely without shell mangling.",
                    "write the utterance to a file and pass --utterance-file.",
                )
            path = Path(args.utterance_file)
            if not path.exists() or not path.is_file():
                raise MetaRouterError(
                    f"utterance file not found: {path}.",
                    "meta routing reads the exact spoken words from a real file.",
                    "write the utterance to a file and retry.",
                )
            classifier = None
            if args.classifier_label:
                label = args.classifier_label
                conf = args.confidence if args.confidence is not None else 1.0
                def classifier(_text):
                    return {"label": label, "confidence": conf}
            result = router.route(
                path.read_text(encoding="utf-8"),
                classifier=classifier,
                execute=args.execute,
                key=args.key,
            )
    except (ro.ObligationError, registry_mod.RegistryError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if result.get("ok", False) else 1


if __name__ == "__main__":
    sys.exit(main())
