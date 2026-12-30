#!/usr/bin/env python3
"""Delivery and response watchdogs for Get What You Want.

What this is: two timers that make sure a turn never just goes quiet.
  - delivery: no proof the turn reached the person, so deliver it again
  - response: the turn arrived but nothing came back, so ask it again
Each has an attempt limit. After the limit the person gets one plain message
(pause or escalation) saying their place is unchanged, and the timers stop.

Why it exists: a missed prompt or a long silence used to end the conversation
with nothing on either side.

Benefits: silence is always followed by a prompt or a clear stop, a restart
keeps every timer, and nobody is prompted without end.

How to use:
  from watchdog import Watchdog
  dog = Watchdog(store, date="2026-12-27", delivery=turn_delivery)
  dog.present()                 speak or send what is owed
  dog.handle_event(event)       pass every voice event through here
  dog.tick()                    call every few seconds
  dog.pause() / dog.resume()    when the person asks
  python3 flow/watchdog.py --answers-dir DIR --date DATE status
  python3 flow/watchdog.py --answers-dir DIR --date DATE tick|pause|resume
  python3 flow/watchdog.py --answers-dir DIR --date DATE confirm-notice \\
    --notice-id ID --message-id ID --text-sha256 SHA
Next step: run `status` for the current date to see which timer is running.
Watchdogs never log, skip, or advance a question, and never write an answers
file. Timers are rebuilt from the append-only operations journal
<answers_dir>/.reply-obligations/operations-DATE.jsonl, which holds ids and
times only, never answers. Portable: Python 3 + requirements.txt.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import crisis  # noqa: E402
import pause as pause_mod  # noqa: E402
import playback_confirmation as pc  # noqa: E402
import registry as registry_mod  # noqa: E402
import reply_obligations as ro  # noqa: E402
import voice_adapter as va  # noqa: E402
from ssot import loader  # noqa: E402

WATCHDOG_VERSION = "1.0.0"
_CONFIG = loader.load_config()
_WORDING = _CONFIG.wording
SAFE = _WORDING.watchdog_safe.format(place_unchanged=_WORDING.place_unchanged)
COPY = {
    "paused_by_user": _WORDING.watchdog_paused_by_user.format(safe=SAFE),
    "paused_no_response": _WORDING.watchdog_paused_no_response.format(safe=SAFE),
    "escalated": _WORDING.watchdog_escalated.format(safe=SAFE),
}
# seconds between tries while the channel is failing
MAX_OUTAGE_WAIT = _CONFIG.watchdog.max_outage_wait
PAUSES = ("paused_by_user", "paused_no_response")
# Journal events that restart whichever timer is running.
TIMER_EVENTS = frozenset(
    {
        "presented", "progress", "redelivery", "reprompt", "user_spoke",
        "resumed", "channel_available", "timer_restarted",
    }
)


class WatchdogError(ro.ObligationError):
    """Fail-closed error naming what failed, why, and the one fix."""


STATE_ERRORS = (ro.ObligationError, registry_mod.RegistryError, OSError)


@dataclass(frozen=True)
class Policy:
    """Waits in seconds, and how many times each watchdog may try again."""

    delivery_wait: float = _CONFIG.watchdog.delivery_wait
    delivery_retries: int = _CONFIG.watchdog.delivery_retries
    response_wait: float = _CONFIG.watchdog.response_wait
    response_retries: int = _CONFIG.watchdog.response_retries

    def __post_init__(self):
        waits = (self.delivery_wait, self.response_wait)
        retries = (self.delivery_retries, self.response_retries)
        if not all(
            isinstance(w, (int, float)) and not isinstance(w, bool)
            and 0 < w < float("inf")
            for w in waits
        ) or not all(
            isinstance(r, int) and not isinstance(r, bool) and r >= 0
            for r in retries
        ):
            raise WatchdogError(
                f"invalid watchdog policy {self}.",
                "a watchdog with no real wait or limit would nag or never act.",
                "use waits above 0 seconds and whole retry counts of 0 or more.",
            )


class OperationsJournal:
    """Append-only record of what the watchdogs saw and did for one date."""

    def __init__(self, store, date):
        self.store = store
        self.path = store.state_dir / f"operations-{pc.require_date(date)}.jsonl"

    @contextlib.contextmanager
    def locked(self):
        """Serialize deciding and recording, so two hosts never both act."""
        try:
            self.store.state_dir.mkdir(parents=True, exist_ok=True)
            handle = (self.store.state_dir / "operations.lock").open("a+")
        except OSError as exc:
            raise self._unusable(exc) from exc
        with handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            yield

    def _unusable(self, exc):
        return WatchdogError(
            f"cannot use the operations journal {self.path} (error: {exc}).",
            "timers and attempt limits are rebuilt from it.",
            "make the .reply-obligations folder readable and writable, or move "
            "a damaged journal file aside, then run status.",
        )

    def read(self):
        """Return every complete event. A line cut off by a crash is ignored."""
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return []
        except OSError as exc:
            raise self._unusable(exc) from exc
        events = []
        try:
            for line in data[: data.rfind(b"\n") + 1].decode("utf-8").splitlines():
                event = json.loads(line)
                if not (
                    isinstance(event["event"], str)
                    and isinstance(event["at"], (int, float))
                    and isinstance(event["root"], str)
                ):
                    raise TypeError("event has the wrong fields")
                events.append(event)
        except (ValueError, KeyError, TypeError) as exc:
            raise self._unusable(exc) from exc
        return events

    def append(self, event, *, at, root, **fields):
        """Add one event. Call with the lock held."""
        line = json.dumps(
            {"event": event, "at": at, "root": root, **fields}, sort_keys=True
        )
        try:
            with self.path.open("ab+") as handle:
                handle.seek(0)
                data = handle.read()
                complete = data.rfind(b"\n") + 1
                if complete != len(data):
                    handle.truncate(complete)  # half a line left by a crash
                handle.write(line.encode("utf-8") + b"\n")
                handle.flush()
                os.fsync(handle.fileno())
        except OSError as exc:
            raise self._unusable(exc) from exc


def _epoch(stamp):
    return datetime.fromisoformat(stamp).timestamp() if stamp else 0.0


class Watchdog:
    """Watch the current turn of one date.

    With `delivery` (a playback_confirmation.TurnDelivery) it re-prompts by
    voice or fallback itself. Without it, results list `send`: the exact texts
    the host must send and then confirm with flow/playback_confirmation.py.
    """

    def __init__(self, store, *, date, delivery=None, policy=None, clock=time.time):
        self.store = store
        self.date = pc.require_date(date)
        self.delivery = delivery
        self.policy = policy or Policy()
        self.clock = clock
        self.ledger = pc.ConfirmationLedger(store)
        self.journal = OperationsJournal(store, date)

    # -------------------------------------------------------------- state
    @pc.refuses_damaged_state
    def _view(self, now):
        """Rebuild everything about the current turn from durable state."""
        refusal, turn, ledger = self.ledger.current(self.date)
        if refusal is None and turn is None:
            return None

        def confirmed(item):
            entry = ledger.get(item["obligation_id"]) or {}
            return entry.get("confirmation")

        turn_owed = bool(turn and not confirmed(turn))
        # A pause belongs to the question, so a refused command cannot end it.
        if turn is None:
            root = refusal["obligation_id"]
        elif turn.get("mode") == pc.REPROMPT_MODE:
            root = turn["receipt_id"].split(":")[1]
        else:
            root = turn["obligation_id"]
        events = [e for e in self.journal.read() if e["root"] == root]
        stopped = None
        delivered = {}  # obligation_id -> redeliveries since the last restart
        failed = {}  # obligation_id -> redeliveries the channel could not take
        last_tried = {}  # obligation_id -> time of the latest redelivery
        response_tries = 0
        for index, event in enumerate(events):
            kind = event["event"]
            if kind in PAUSES or kind == "escalated":
                stopped = {**event, "notice_id": f"{root}:{index}"}
            elif kind == "resumed":
                stopped, delivered, failed, response_tries = None, {}, {}, 0
            elif kind == "channel_available":
                delivered, failed = {}, {}
                if stopped and stopped["event"] == "escalated":
                    stopped = None
            elif kind == "redelivery":
                target = event.get("subject")
                delivered[target] = delivered.get(target, 0) + 1
                last_tried[target] = event["at"]
            elif kind == "redelivery_failed":
                target = event.get("subject")
                failed[target] = failed.get(target, 0) + 1
            elif kind == "reprompt":
                response_tries += 1
        # The question comes first. A refusal with no channel to carry it stays
        # owed after its retries, but never stops the question being asked.
        target = turn if turn_owed else None
        if target is None and refusal and not confirmed(refusal):
            spent = delivered.get(refusal["obligation_id"], 0)
            if turn is None or spent < self.policy.delivery_retries:
                target = refusal
        subject = target["obligation_id"] if target else None
        if (
            stopped
            and stopped["event"] == "escalated"
            and stopped.get("subject") != subject
        ):
            stopped = None  # proof arrived after all

        action = turn["reply"]["turn_envelope"]["next_action"]["type"] if turn else None
        if target:
            phase, limit = "delivery", self.policy.delivery_retries
            wait, tries = self.policy.delivery_wait, delivered.get(subject, 0)
            starts = [_epoch(target["created_at"])]
        elif action in ("ask", "log"):
            phase, limit = "response", self.policy.response_retries
            wait, tries = self.policy.response_wait, response_tries
            starts = [_epoch(confirmed(turn)["confirmed_at"])]
        else:
            phase, limit, wait, tries, starts = "closed", 0, 0, 0, []
        starts += [e["at"] for e in events if e["event"] in TIMER_EVENTS]
        # A start in the future means the clock moved back. Ignore it, so a
        # clock change can never stop a timer.
        past = [start for start in starts if start <= now]
        waiting_refusal = None
        if refusal and not confirmed(refusal):
            oid = refusal["obligation_id"]
            waiting_refusal = {
                "obligation_id": oid,
                # As with a stop message, a failed send uses up no try.
                "tries": delivered.get(oid, 0) - failed.get(oid, 0),
                "failed": failed.get(oid, 0),
                "last_at": last_tried.get(oid, _epoch(refusal["created_at"])),
            }
        return {
            "root": root,
            "refusal": waiting_refusal,
            "turn": turn,
            "turn_owed": turn_owed,
            "subject": subject,
            "phase": phase,
            "tries": tries,
            "limit": limit,
            "due_at": (max(past) + wait) if past else None,
            "stopped": stopped,
            "notice": self._notice(stopped, events),
        }

    def _notice(self, stopped, events):
        """The pause or escalation message still waiting for proof, if any."""
        if stopped is None:
            return None
        mine = [e for e in events if e.get("notice_id") == stopped["notice_id"]]
        if any(e["event"] == "notice_confirmed" for e in mine):
            return None
        text = COPY[stopped["event"]]
        sends = [e["at"] for e in mine if e["event"] == "notice_sent"]
        failed = sum(e["event"] == "notice_failed" for e in mine)
        return {
            "notice_id": stopped["notice_id"],
            "kind": stopped["event"],
            "text": text,
            "text_sha256": va.sha256_text(text),
            # A send the channel refused reached nobody, so it uses up no try.
            "sends": len(sends) - failed,
            "failed": failed,
            "last_sent_at": sends[-1] if sends else None,
        }

    def _speaking(self):
        return bool(
            self.delivery and self.delivery.adapter.snapshot()["user_speaking"]
        )

    def _status(self, view, now):
        """Name the state without changing anything."""
        if view is None:
            return "nothing_to_watch"
        if view["stopped"]:
            return "escalated" if view["stopped"]["event"] == "escalated" else "paused"
        if self._speaking():
            return "user_speaking"
        if view["phase"] == "closed":
            return "closed"
        if view["due_at"] is not None and now < view["due_at"]:
            return "waiting"
        return "due"

    def _result(self, status, view, now, *, out=None, **extra):
        """One result shape for every call."""
        result = {
            "ok": True,
            "problem": None,
            "status": status,
            "phase": view["phase"] if view else None,
            "attempts": view["tries"] if view else 0,
            "attempt_limit": view["limit"] if view else 0,
            "due_in": None,
            "commands": [],
            "send": [],
            "notice": None,
        }
        if view and status == "waiting":
            result["due_in"] = round(view["due_at"] - now, 3)
        if out:
            result["commands"] = out["commands"]
            result["ok"], result["problem"] = out["ok"], out["problem"]
            result["delivery"] = out
        result.update(extra)
        return result

    def _refused(self, exc, commands=()):
        """State could not be used: say so, act on nothing, claim nothing."""
        return self._result(
            "cannot_read_state", None, 0, ok=False, problem=str(exc),
            commands=list(commands),
        )

    def _note(self, event, **fields):
        """Journal something that already happened for the current turn."""
        with self.journal.locked():
            view = self._view(self.clock())
            if view:
                self.journal.append(
                    event, at=self.clock(), root=view["root"], **fields
                )

    def _to_send(self):
        """Owed texts the host must carry: all, or with voice just refusals."""
        return [
            {k: item[k] for k in ("obligation_id", "text", "text_sha256")}
            for item in self.ledger.owed(self.date)
            if self.delivery is None or item["reply_kind"] == "refusal"
        ]

    @staticmethod
    def _public(notice):
        return notice and {
            key: notice[key] for key in ("notice_id", "kind", "text", "text_sha256")
        }

    # ------------------------------------------------------------- public
    def status(self):
        """Report the running timer without acting."""
        now = self.clock()
        try:
            view = self._view(now)
        except STATE_ERRORS as exc:
            return self._refused(exc)
        return self._result(
            self._status(view, now), view, now,
            notice=self._public(view and view["notice"]),
        )

    def tick(self):
        """Act if a timer has run out. Safe to call as often as you like."""
        now = self.clock()
        try:
            with self.journal.locked():
                view = self._view(now)
                status = self._status(view, now)
                if status == "due" and self._questions_held():
                    status = "waiting"  # they asked to stop, or help came first
                if status == "due":
                    status = self._claim(view, now)
                    view = self._view(now)
            return self._act(status, view, now)
        except STATE_ERRORS as exc:
            return self._refused(exc)

    def _questions_held(self):
        """True while a pause or a crisis hold keeps this day's questions back."""
        return any(hold.held(self.store.answers_dir, self.date)
                   for hold in (crisis, pause_mod))

    def _claim(self, view, now):
        """Record the action before taking it, so a crash still counts it."""
        root = view["root"]
        if view["due_at"] is None:
            self.journal.append("timer_restarted", at=now, root=root)
            return "waiting"
        if view["tries"] < view["limit"]:
            if view["phase"] == "delivery":
                self.journal.append(
                    "redelivery", at=now, root=root, subject=view["subject"]
                )
                return "redelivered"
            self.journal.append("reprompt", at=now, root=root)
            self._record_reprompt(view)
            return "reprompted"
        if view["phase"] == "delivery":
            self.journal.append(
                "escalated", at=now, root=root, subject=view["subject"]
            )
            return "escalated"
        self.journal.append("paused_no_response", at=now, root=root)
        return "paused"

    def _record_reprompt(self, view):
        """Owe the same question again. Same text, same place, no answer.

        Numbered from the saved obligations, not the journal: reusing an id
        would point at a turn already heard, and nothing would be said.
        """
        turn = view["turn"]
        prefix = f"{pc.REPROMPT_MODE}:{view['root']}:"
        with self.store._locked():
            saved = self.store._read_map("obligations.json").values()
        number = 1 + max(
            (
                int(item["receipt_id"][len(prefix):])
                for item in saved
                if item["receipt_id"].startswith(prefix)
            ),
            default=0,
        )
        commit = turn.get("commit")
        self.store.record_turn(
            date=self.date,
            mode=pc.REPROMPT_MODE,
            payload={"turn_envelope": turn["reply"]["turn_envelope"]},
            receipt_id=f"{prefix}{number}",
            position=commit["block_index"] if commit else turn.get("position"),
        )

    def _act(self, status, view, now, *, at_once=False):
        if status in ("paused", "escalated"):
            return self._result(
                status, view, now, commands=self._hold(),
                notice=self._offer_notice(), **self._answer_refusal(at_once=at_once),
            )
        if status not in ("redelivered", "reprompted"):
            return self._result(status, view, now)
        out = None
        if self.delivery and status == "redelivered":
            out = self.delivery.retry("watchdog_redelivered")
            self._note_failed(out, view["subject"])
        elif self.delivery:
            out = self.delivery.present()
        return self._result(status, view, now, out=out, send=self._to_send())

    def _hold(self):
        """While stopped, nothing plays. handle_event() holds route changes."""
        if self.delivery is None:
            return []
        if self.delivery.adapter.snapshot()["active_prompt_id"]:
            return self.delivery.silence("watchdog_stopped")
        return []

    def _wait(self, failed):
        """Wait before the next try: longer after each failure, never forever."""
        wait = self.policy.delivery_wait
        if not failed:
            return wait
        return max(wait, min(wait * 2 ** min(failed, 12), MAX_OUTAGE_WAIT))

    def _note_failed(self, out, subject):
        """Journal that the channel itself failed for a redelivery."""
        for sent in out["fallback"] or []:
            if sent.get("failed") and sent["obligation_id"] == subject:
                self._note("redelivery_failed", subject=subject)
                return

    def _offer_notice(self):
        """Hand out the stop message: spaced, limited, and to one caller only.

        Returns it for the host to pass on, or None if it is not due again or
        the fallback channel has just proved it arrived.
        """
        with self.journal.locked():
            now = self.clock()
            view = self._view(now)
            notice = view and view["notice"]
            if not notice or notice["sends"] > self.policy.delivery_retries:
                return None
            last = notice["last_sent_at"]
            if last is not None and 0 <= now - last < self._wait(notice["failed"]):
                return None
            self.journal.append(
                "notice_sent", at=now, root=view["root"],
                notice_id=notice["notice_id"],
            )
        if self.delivery and self.delivery.fallback:
            try:
                receipt = self.delivery.fallback(
                    {
                        "idempotency_key": notice["notice_id"],
                        "date": self.date,
                        "reply_kind": "notice",
                        "text": notice["text"],
                        "text_sha256": notice["text_sha256"],
                    }
                )
            except Exception:  # the channel failed, so nobody was reached
                with self.journal.locked():
                    self.journal.append(
                        "notice_failed", at=now, root=view["root"],
                        notice_id=notice["notice_id"],
                    )
                return self._public(notice)
            if isinstance(receipt, dict) and receipt.get("confirmed") is True:
                try:
                    self.confirm_notice(
                        notice["notice_id"], receipt.get("message_id"),
                        receipt.get("text_sha256"),
                    )
                    return None
                except WatchdogError:
                    pass  # it answered with unusable proof: a used-up try
        return self._public(notice)

    def _answer_refusal(self, *, at_once=False):
        """While stopped, still answer a refused command, within the limit."""
        with self.journal.locked():
            now = self.clock()
            view = self._view(now)
            refusal = view and view["refusal"]
            if not refusal or refusal["tries"] > self.policy.delivery_retries:
                return {}
            since = now - refusal["last_at"]
            if not at_once and 0 <= since < self._wait(refusal["failed"]):
                return {}
            self.journal.append(
                "redelivery", at=now, root=view["root"],
                subject=refusal["obligation_id"],
            )
        extra = {}
        if self.delivery:
            out = self.delivery.present_refusals()
            self._note_failed(out, refusal["obligation_id"])
            extra = {"delivery": out, "ok": out["ok"], "problem": out["problem"]}
        refused = refusal["obligation_id"]
        send = [
            item for item in self._to_send() if item["obligation_id"] == refused
        ]
        return {**extra, "send": send}

    def confirm_notice(self, notice_id, evidence_id, text_sha256):
        """Record proof that the pause or escalation message was received."""
        with self.journal.locked():
            view = self._view(self.clock())
            notice = view and view["notice"]
            if (
                not notice
                or notice["notice_id"] != notice_id
                or notice["text_sha256"] != text_sha256
                or not isinstance(evidence_id, str)
                or not evidence_id.strip()
            ):
                raise WatchdogError(
                    f"no waiting message matches {notice_id!r} with that proof.",
                    "a message counts as received only with an id for its exact text.",
                    "pass the notice_id and text_sha256 from status, and the id "
                    "the channel returned.",
                )
            self.journal.append(
                "notice_confirmed", at=self.clock(), root=view["root"],
                notice_id=notice_id, evidence_id=evidence_id,
            )

    def pause(self):
        """The person asked to stop. Holds all timers and says so."""
        now = self.clock()
        try:
            with self.journal.locked():
                view = self._require_turn(now)
                self.journal.append("paused_by_user", at=now, root=view["root"])
                view = self._view(now)
            return self._act("paused", view, now)
        except STATE_ERRORS as exc:
            return self._refused(exc)

    def resume(self):
        """The person is back: ask the current question again right away."""
        now = self.clock()
        try:
            with self.journal.locked():
                view = self._require_turn(now)
                if view["turn"] and not view["turn_owed"]:
                    self.journal.append("reprompt", at=now, root=view["root"])
                    self._record_reprompt(view)
                # Last, so asking again on request uses up no retry.
                self.journal.append("resumed", at=now, root=view["root"])
                view = self._view(now)
            out = self.delivery.present() if self.delivery else None
            return self._result("resumed", view, now, out=out, send=self._to_send())
        except STATE_ERRORS as exc:
            return self._refused(exc)

    def _require_turn(self, now):
        view = self._view(now)
        if view is None or not (view["turn"] or view["refusal"]):
            raise WatchdogError(
                f"no turn has started for {self.date}.",
                "there is nothing to pause or resume yet.",
                f"run flow_runner.py --date {self.date} --next first.",
            )
        return view

    def present(self):
        """Deliver what is owed and start its timer. Needs `delivery`."""
        now = self.clock()
        try:
            view = self._view(now)
            status = self._status(view, now)
            if status in ("paused", "escalated"):
                return self._act(status, view, now, at_once=True)
            out = self.delivery.present()
            self._note("presented")
            return self._result(
                out["status"], self._view(now), now, out=out, send=self._to_send()
            )
        except STATE_ERRORS as exc:
            return self._refused(exc)

    def _could_start(self, event):
        """True if this event could start, play, or send a waiting prompt."""
        adapter = self.delivery.adapter.snapshot()
        if not adapter["active_prompt_id"] or not isinstance(event, dict):
            return False
        if event.get("type") == "audio_frame":
            return adapter["user_speaking"] and event.get("speech") is False
        return event.get("type") in (
            "generation_complete", "speech_stop", "cancel",
            "generation_failed", "playback_failed",
        )

    def handle_event(self, event):
        """Pass one voice event through and journal what restarts a timer.

        Voice commands always come back, even when the journal cannot be used.
        """
        kind = event.get("type") if isinstance(event, dict) else None
        problem = None
        held = []
        if kind == "set_route" or self._could_start(event):
            try:
                if kind == "set_route" and event.get("enabled"):
                    self._note("channel_available")
                view = self._view(self.clock())
                self.delivery.held = bool(view and view["stopped"])
                if self.delivery.held:
                    held = self._hold()
            except STATE_ERRORS as exc:
                problem = str(exc)
                self.delivery.held = True  # it may be paused, so send nothing
                if kind == "set_route":
                    held = self._hold()
        out = self.delivery.handle_event(event)
        out["commands"] = held + out["commands"]
        types = {command["type"] for command in out["commands"]}
        if kind == "audio_frame" and not types and not problem:
            return self._result("event_handled", None, 0, out=out)
        try:
            if "endpoint" in types:
                self._note("user_spoke")
            if types & {"start_generation", "play"}:
                self._note("progress")
            now = self.clock()
            view = self._view(now)
        except STATE_ERRORS as exc:
            problem = problem or str(exc)
        if problem:
            result = self._refused(problem, out["commands"])
            result["delivery"] = out
            return result
        return self._result("event_handled", view, now, out=out)


def main(argv=None):
    default = Policy()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "tick", "pause", "resume", "confirm-notice"))
    parser.add_argument("--answers-dir", help="answers directory holding state")
    parser.add_argument("--date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--notice-id", help="for confirm-notice")
    parser.add_argument("--message-id", help="id the channel returned")
    parser.add_argument("--text-sha256", help="hash of the exact text sent")
    parser.add_argument("--delivery-wait", type=float, default=default.delivery_wait)
    parser.add_argument("--delivery-retries", type=int, default=default.delivery_retries)
    parser.add_argument("--response-wait", type=float, default=default.response_wait)
    parser.add_argument("--response-retries", type=int, default=default.response_retries)
    args = parser.parse_args(argv)
    try:
        answers_dir = ro.resolve_answers_dir(args.answers_dir)
        if not answers_dir.exists():
            raise WatchdogError(
                f"answers directory does not exist: {answers_dir}.",
                "timers live beside the answers file.",
                "pass the real answers directory or create it first.",
            )
        dog = Watchdog(
            ro.ObligationStore(answers_dir),
            date=args.date,
            policy=Policy(
                args.delivery_wait, args.delivery_retries,
                args.response_wait, args.response_retries,
            ),
        )
        if args.command == "confirm-notice":
            dog.confirm_notice(args.notice_id, args.message_id, args.text_sha256)
            result = dog.status()
        else:
            result = getattr(dog, args.command)()
    except (ro.ObligationError, registry_mod.RegistryError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    if not result["ok"]:
        print(f"REFUSED: {result['problem']}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
