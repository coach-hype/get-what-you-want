#!/usr/bin/env python3
"""Playback confirmation and channel fallback for Get What You Want.

What this is: the rule that a reply is satisfied only when there is proof the
person received it. Proof is one of two things:
  - voice: a playback_finished event for the exact generation that was playing
  - fallback: a channel receipt naming the exact text that was sent
Everything else (handed to the outbox, generated, started playing, cancelled,
sent without a receipt, failed) leaves the turn owed.

Why it exists: flow/reply_obligations.py marks a reply "delivered" when it reaches
the durable outbox. That is a handoff, not proof. A prompt cut off by speech, a
dead speaker, or a failed text send would otherwise look finished, and the
person would be left in silence after a save.

Benefits: an interrupted turn is never lost, a restart picks up the same owed
turn, and a satisfied turn is never repeated.

How to use:
  from playback_confirmation import TurnDelivery
  delivery = TurnDelivery(store, date="2026-12-27", fallback=send_text)
  delivery.present()                 speak (or send) what is owed
  delivery.handle_event(event)       pass every voice event through here
  delivery.resume()                  re-present the owed turn after a cancel
  python3 flow/playback_confirmation.py --answers-dir DIR --date DATE owed
  python3 flow/playback_confirmation.py --answers-dir DIR --date DATE confirm \\
    --obligation-id ID --channel NAME --message-id ID --text-sha256 SHA
Next step: run `owed` for the current date to see what still needs proof.
State lives in <answers_dir>/.reply-obligations/confirmations.json. Answers
files are only ever read. Portable: Python 3 + requirements.txt.
"""
from __future__ import annotations

import argparse
import functools
import json
import sys
import uuid
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import registry as registry_mod  # noqa: E402
import reply_obligations as ro  # noqa: E402
import voice_adapter as va  # noqa: E402

PLAYBACK_CONFIRMATION_VERSION = "1.0.0"
VOICE_CHANNEL = "voice"
REPROMPT_MODE = "watchdog"  # turns re-asked by flow/watchdog.py after silence


class ConfirmationError(ro.ObligationError):
    """Fail-closed error naming what failed, why, and the one fix."""


def reply_text(reply):
    """Exact text owed to the person; question wording is never altered."""
    if reply["reply_kind"] == "refusal":
        return reply["refusal"]["one_line"]
    return va.prompt_text_from_envelope(reply["turn_envelope"])


def is_voice(channel):
    """True for any spelling of the voice channel, such as "Voice "."""
    return isinstance(channel, str) and channel.strip().casefold() == VOICE_CHANNEL


def require_date(date):
    """Refuse a date that does not exist, so it never looks satisfied."""
    try:
        if datetime.strptime(date, "%Y-%m-%d").strftime("%Y-%m-%d") == date:
            return date
    except (TypeError, ValueError):
        pass
    raise ConfirmationError(
        f"invalid date {date!r}.",
        "a date that does not exist has no turns, so it would look finished.",
        "pass a real date as YYYY-MM-DD.",
    )


def recorded_order(obligation):
    """Order turns were recorded in; those with no sequence are older."""
    sequence = obligation.get("sequence")
    return (1, sequence, "") if sequence else (0, 0, obligation.get("created_at") or "")


def refuses_damaged_state(method):
    """Turn records of the wrong shape into one clear refusal, not a crash."""

    @functools.wraps(method)
    def wrapper(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except ro.ObligationError:
            raise
        except (registry_mod.RegistryError, va.VoiceAdapterError) as exc:
            detail = str(exc).partition(" Why:")[0]
            raise ConfirmationError(
                f"cannot work out the owed turn ({detail})",
                "the registry, config, and saved replies must all be readable.",
                "repair the registry, config, or .reply-obligations file named "
                "above, then call resume().",
            ) from exc
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ConfirmationError(
                f"saved reply state is damaged ({type(exc).__name__}: {exc}).",
                "a damaged record cannot show what the person has received.",
                "repair or remove the damaged file in .reply-obligations and "
                "run flow/reply_obligations.py reconcile.",
            ) from exc

    return wrapper


def capacity_mode_for(store):
    """Return the saved capacity mode, or FULL when flow/capacity.py is absent."""
    if not (HERE / "flow/capacity.py").exists():
        return "FULL"
    import capacity
    return capacity.current(store.answers_dir)


class ConfirmationLedger:
    """Durable delivery attempts and confirmations for reply obligations."""

    def __init__(self, store):
        self.store = store

    def _entry(self, ledger, obligation_id):
        return ledger.setdefault(
            obligation_id,
            {
                "obligation_id": obligation_id,
                "attempts": [],
                "confirmation": None,
            },
        )

    def _obligation(self, obligation_id):
        obligation = self.store._read_map("obligations.json").get(obligation_id)
        if obligation is None:
            raise ConfirmationError(
                f"unknown obligation {obligation_id!r}.",
                "only a recorded reply can be attempted or confirmed.",
                "use an obligation_id printed by the owed command.",
            )
        return obligation

    @refuses_damaged_state
    def current(self, date):
        """Return (refusal, turn, ledger): the live replies for a date.

        Both may already be satisfied. Either is None when there is none.
        """
        self.store.recover_unrecorded(require_date(date))
        with self.store._locked():
            obligations = self.store._read_map("obligations.json")
            ledger = self.store._read_map(ro.CONFIRMATIONS_FILE)

        turns = []
        refusals = []
        for item in obligations.values():
            if item["reply_kind"] != "refusal":
                turns.append(item)
            elif item["date"] in (date, None):
                refusals.append(item)

        def position(item):
            """(answers position, input after commit, recorded order)."""
            commit = item.get("commit")
            if commit:
                return (commit["block_index"], 0, recorded_order(item))
            place = item.get("position")
            if place is None:  # written before obligations carried a position
                place = max(
                    (
                        other["commit"]["block_index"]
                        for other in turns
                        if other.get("commit")
                        and other.get("date") == item.get("date")
                        and not other.get("recovered")
                        and recorded_order(other) <= recorded_order(item)
                    ),
                    default=0,
                )
            return (place, 1, recorded_order(item))

        turn = max(
            (item for item in turns if item["date"] == date),
            key=position,
            default=None,
        )
        refusal = max(refusals, key=recorded_order, default=None)
        # A later turn answers a refusal. A recovered commit does not count:
        # it was recorded late, so it says nothing about what came after. Nor
        # does a watchdog re-prompt: the person has not said anything new.
        if refusal and any(
            recorded_order(item) > recorded_order(refusal)
            for item in turns
            if not item.get("recovered")
            and item.get("mode") != REPROMPT_MODE
            and refusal.get("date") in (item.get("date"), None)
        ):
            refusal = None
        return refusal, turn, ledger

    @refuses_damaged_state
    def owed(self, date):
        """Return unsatisfied current replies for a date, in speaking order.

        A newer turn replaces older turns, because it carries the current
        position. A refusal never replaces an owed question: both stay owed,
        refusal first. A saved answer with no recorded reply is recovered
        first, so a crash right after a save never looks like nothing is owed.
        """
        refusal, turn, ledger = self.current(date)
        items = []
        for obligation in (refusal, turn):
            if obligation is None:
                continue
            obligation_id = obligation["obligation_id"]
            entry = ledger.get(obligation_id) or {}
            if entry.get("confirmation"):
                continue
            text = reply_text(obligation["reply"])
            items.append(
                {
                    "obligation_id": obligation_id,
                    "receipt_id": obligation["receipt_id"],
                    "date": obligation.get("date"),
                    "reply_kind": obligation["reply_kind"],
                    "text": text,
                    "text_sha256": va.sha256_text(text),
                    "attempts": len(entry.get("attempts") or []),
                    "reply": obligation["reply"],
                }
            )
        return items

    def entry(self, obligation_id):
        with self.store._locked():
            return self.store._read_map(ro.CONFIRMATIONS_FILE).get(obligation_id)

    @refuses_damaged_state
    def mark_attempt(self, obligation_id, attempt_id, channel, status, reason=None):
        """Create or advance one delivery attempt. Never satisfies the turn."""
        with self.store._locked():
            self._obligation(obligation_id)
            ledger = self.store._read_map(ro.CONFIRMATIONS_FILE)
            entry = self._entry(ledger, obligation_id)
            attempt = next(
                (a for a in entry["attempts"] if a["attempt_id"] == attempt_id),
                None,
            )
            if attempt is None:
                attempt = {
                    "attempt_id": attempt_id,
                    "channel": channel,
                    "started_at": ro.utc_now(),
                }
                entry["attempts"].append(attempt)
            attempt["status"] = status
            attempt["reason"] = reason
            attempt["updated_at"] = ro.utc_now()
            self.store._save_map(ro.CONFIRMATIONS_FILE, ledger)

    @refuses_damaged_state
    def confirm(self, obligation_id, *, channel, evidence_id, text_sha256):
        """Satisfy one obligation from proof of receipt, exactly once.

        Voice proof must name an attempt that is playing right now. Fallback
        proof must carry a channel message id. Both must name the exact text.
        """
        if not isinstance(channel, str) or not channel.strip():
            raise ConfirmationError(
                "confirmation names no channel.",
                "proof of receipt must say where the person received the turn.",
                "pass the channel name, such as text.",
            )
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ConfirmationError(
                "confirmation has no message id or generation id.",
                "a send without a receipt is not proof the person received it.",
                "pass the id the channel returned for this message.",
            )
        channel = VOICE_CHANNEL if is_voice(channel) else channel.strip()
        with self.store._locked():
            obligation = self._obligation(obligation_id)
            expected = va.sha256_text(reply_text(obligation["reply"]))
            if text_sha256 != expected:
                raise ConfirmationError(
                    f"confirmed text does not match obligation {obligation_id}.",
                    "exact wording is owed, so other text cannot satisfy it.",
                    "send the exact text printed by the owed command and "
                    "confirm with its text_sha256.",
                )
            ledger = self.store._read_map(ro.CONFIRMATIONS_FILE)
            entry = self._entry(ledger, obligation_id)
            if entry["confirmation"]:
                return {"satisfied": True, "duplicate": True, **entry["confirmation"]}
            attempt = next(
                (a for a in entry["attempts"] if a["attempt_id"] == evidence_id),
                None,
            )
            if channel == VOICE_CHANNEL:
                if (
                    attempt is None
                    or attempt["channel"] != VOICE_CHANNEL
                    or attempt["status"] != "playing"
                ):
                    raise ConfirmationError(
                        f"no playing voice attempt {evidence_id!r}.",
                        "only audio that was playing can finish playing.",
                        "resume the owed turn and wait for its playback_finished "
                        "event.",
                    )
                attempt["status"] = "confirmed"
                attempt["updated_at"] = ro.utc_now()
            entry["confirmation"] = {
                "channel": channel,
                "evidence_id": evidence_id,
                "text_sha256": expected,
                "confirmed_at": ro.utc_now(),
            }
            self.store._save_map(ro.CONFIRMATIONS_FILE, ledger)
            return {"satisfied": True, "duplicate": False, **entry["confirmation"]}


class TurnDelivery:
    """Drive owed turns through voice, with a confirmed fallback channel.

    `fallback` is a callable taking {"idempotency_key", "date", "reply_kind",
    "text", "text_sha256"} and returning a receipt {"confirmed": True,
    "message_id": str, "text_sha256": str, "channel": optional str}. Any other
    return value, or an exception, leaves the turn owed.
    """

    def __init__(self, store, *, date, adapter=None, fallback=None):
        self.store = store
        self.date = require_date(date)
        self.ledger = ConfirmationLedger(store)
        self.adapter = adapter or va.VoiceAdapter(
            registry=store.registry(),
            capacity_mode=lambda: capacity_mode_for(store),
        )
        # Unique per session, even for an adapter the host passed in, so a late
        # callback from an earlier session cannot match a new prompt.
        self.adapter.generation_prefix = (
            f"{uuid.uuid4().hex[:12]}-{self.adapter.generation_prefix}"
        )
        self.fallback = fallback
        self._bound = {}  # prompt_id -> obligation_id
        self._problem = None  # first state failure in the current call
        self.held = False  # while paused, no event sends or starts a turn

    # ------------------------------------------------------------- helpers
    def _voice_obligation(self):
        """Obligation the voice adapter is still working on, if any."""
        state = self.adapter.snapshot()
        prompt_id = state["active_prompt_id"]
        if not prompt_id:
            return None
        if state["prompts"][prompt_id]["status"] not in va.ACTIVE_PROMPT_STATES:
            return None
        return self._bound.get(prompt_id)

    def _note_problem(self, exc):
        """Keep the first state failure so the current call can report it."""
        text = str(exc)
        if not isinstance(exc, ro.ObligationError):
            text = str(
                ConfirmationError(
                    f"cannot use the saved reply state (error: {exc}).",
                    "proof of receipt must be saved before a turn is satisfied.",
                    "make the .reply-obligations folder readable and writable, "
                    "then call resume().",
                )
            )
        self._problem = self._problem or text

    def _mark(self, *attempt):
        """Record a delivery attempt; False if it could not be saved.

        Never raises. The adapter has already acted by now, so the host must
        still get its commands. An unsaved attempt cannot be confirmed, which
        leaves the turn owed.
        """
        try:
            self.ledger.mark_attempt(*attempt)
            return True
        except (ro.ObligationError, OSError) as exc:
            self._note_problem(exc)
            return False

    def _feed(self, event, obligation_id=None):
        """Send one event to the adapter and record what it did to attempts."""
        result = self.adapter.handle_event(event)
        if event["type"] == "turn":
            self._bound[result["payload"]["prompt_id"]] = obligation_id
        statuses = {
            "start_generation": "generating",
            "play": "playing",
            "cancel_playback": "cancelled",
            "cancel_generation": "cancelled",
        }
        for command in result["commands"]:
            status = statuses.get(command["type"])
            owner = self._bound.get(command.get("prompt_id"))
            if status and owner:
                self._mark(
                    owner,
                    command["generation_id"],
                    VOICE_CHANNEL,
                    status,
                    command.get("reason"),
                )
        return result

    def _owed(self):
        """Return (owed items, problem). A problem never means satisfied.

        Unreadable state must not raise here: the voice adapter still has to
        get its event, or audio would keep playing over the person.
        """
        try:
            return self.ledger.owed(self.date), None
        except (ro.ObligationError, OSError) as exc:
            self._note_problem(exc)
            return [], self._problem

    def _drop_unowed(self):
        """Cancel a voice prompt whose turn is satisfied or replaced.

        Covers a prompt that is held, queued, or waiting to replay after noise,
        so it can never be spoken once it is no longer owed.
        """
        obligation_id = self._bound.get(self.adapter.snapshot()["active_prompt_id"])
        if obligation_id is None:
            return []
        owed, problem = self._owed()
        if problem or obligation_id in {item["obligation_id"] for item in owed}:
            return []
        return self._feed({"type": "cancel", "reason": "no_longer_owed"})["commands"]

    def _report(self, commands, **extra):
        owed, _unreadable = self._owed()
        problem, self._problem = self._problem, None
        return {
            "ok": problem is None,
            "problem": problem,
            "commands": commands,
            "confirmed": None,
            "fallback": None,
            "owed_obligation_ids": [item["obligation_id"] for item in owed],
            "satisfied": not owed and problem is None,
            **extra,
        }

    def _send_fallback(self, item):
        """Try the fallback channel once; satisfied only by a valid receipt."""
        obligation_id = item["obligation_id"]
        if self.fallback is None:
            return {
                "obligation_id": obligation_id,
                "confirmed": False,
                "reason": "no_fallback_channel",
            }
        attempt_id = f"fallback-{uuid.uuid4().hex}"
        channel = "fallback"
        if not self._mark(obligation_id, attempt_id, channel, "sent"):
            # Sending now could never be confirmed, so it would be sent again.
            return {
                "obligation_id": obligation_id,
                "confirmed": False,
                "reason": "attempt_not_saved",
            }
        failed = True  # until the channel answers, nobody has been reached
        try:
            receipt = self.fallback(
                {
                    "idempotency_key": obligation_id,
                    "date": self.date,
                    "reply_kind": item["reply_kind"],
                    "text": item["text"],
                    "text_sha256": item["text_sha256"],
                }
            )
            failed = False
            if not isinstance(receipt, dict) or receipt.get("confirmed") is not True:
                raise ConfirmationError(
                    "fallback channel returned no confirmation.",
                    "a send without a receipt is not proof of receipt.",
                    "return confirmed: true with the channel's message_id.",
                )
            channel = receipt.get("channel") or channel
            if is_voice(channel):
                raise ConfirmationError(
                    "fallback channel called itself voice.",
                    "voice is confirmed only by playback_finished.",
                    "name the fallback channel, such as text.",
                )
            confirmation = self.ledger.confirm(
                obligation_id,
                channel=channel,
                evidence_id=receipt.get("message_id"),
                text_sha256=receipt.get("text_sha256"),
            )
        except Exception as exc:  # an unproven send must stay owed, not crash
            self._mark(
                obligation_id,
                attempt_id,
                "fallback",
                "unconfirmed",
                f"{type(exc).__name__}: {exc}",
            )
            return {
                "obligation_id": obligation_id,
                "confirmed": False,
                "failed": failed,
                "reason": f"{type(exc).__name__}: {exc}",
            }
        self._mark(obligation_id, attempt_id, "fallback", "confirmed")
        return {
            "obligation_id": obligation_id,
            "confirmed": True,
            "confirmation": confirmation,
        }

    def _fallback_all(self, commands):
        """Send every owed reply to the fallback channel, then quiet voice."""
        results = [self._send_fallback(item) for item in self._owed()[0]]
        commands += self._drop_unowed()
        return results

    # -------------------------------------------------------------- public
    def present(self):
        """Present what is owed: by voice when possible, else by fallback."""
        self._problem = None  # a past call may have raised before reporting
        commands = self._drop_unowed()
        owed, problem = self._owed()
        if problem:
            return self._report(commands, status="cannot_read_state")
        if not owed:
            return self._report(commands, status="nothing_owed")
        fallback = []
        turn = next((i for i in owed if i["reply_kind"] != "refusal"), None)
        if not self.adapter.liveness()["route_enabled"]:
            fallback = self._fallback_all(commands)
        else:
            # The voice adapter speaks turn envelopes only, so a refusal goes
            # to the fallback channel and stays owed if there is none.
            fallback = [
                self._send_fallback(i) for i in owed if i["reply_kind"] == "refusal"
            ]
        if turn and not any(
            r["confirmed"] and r["obligation_id"] == turn["obligation_id"]
            for r in fallback
        ):
            if self._voice_obligation() == turn["obligation_id"]:
                held = not self.adapter.liveness()["route_enabled"]
                return self._report(
                    commands,
                    status="waiting_for_channel" if held else "in_progress",
                    fallback=fallback or None,
                )
            commands += self._feed(
                {"type": "turn", "envelope": turn["reply"]["turn_envelope"]},
                turn["obligation_id"],
            )["commands"]
        # Never claim a presentation nobody could have received.
        waiting = not commands and not any(r["confirmed"] for r in fallback)
        return self._report(
            commands,
            status="waiting_for_channel" if waiting else "presented",
            fallback=fallback or None,
        )

    def resume(self):
        """Re-present the owed turn after a cancel, interruption, or restart.

        A prompt cut off by real speech is not replayed on its own, because the
        speech may be the answer. The host calls resume() when no new turn came.
        """
        return self.present()

    def silence(self, reason):
        """Stop any prompt that is playing, queued, or held; it stays owed."""
        return self._feed({"type": "cancel", "reason": reason})["commands"]

    def present_refusals(self):
        """Send owed refusals only, for a person who paused the questions."""
        self._problem = None
        sent = []
        if self.fallback:
            sent = [
                self._send_fallback(item)
                for item in self._owed()[0]
                if item["reply_kind"] == "refusal"
            ]
        return self._report([], status="refusals_only", fallback=sent or None)

    def retry(self, reason):
        """Give up on the current attempt and deliver the owed turn again.

        With voice on and a fallback channel set, the fallback is tried first:
        voice has already had its chance without proof.
        """
        self._problem = None
        commands = self.silence(reason)
        sent = []
        if self.fallback and self.adapter.liveness()["route_enabled"]:
            sent = [
                self._send_fallback(item)
                for item in self._owed()[0]
                if item["reply_kind"] != "refusal"
            ]
        earlier = self._problem
        shown = self.present()
        self._problem = earlier or shown["problem"]
        return self._report(
            commands + shown["commands"],
            status="presented" if any(r["confirmed"] for r in sent) else shown["status"],
            fallback=(sent + (shown["fallback"] or [])) or None,
        )

    def handle_event(self, event):
        """Pass one voice event through and settle confirmations from it.

        Accepts every voice_adapter event plus generation_failed and
        playback_failed ({"generation_id", optional "reason"}).
        """
        self._problem = None
        event_type = event.get("type") if isinstance(event, dict) else None
        if event_type == "turn":
            raise ConfirmationError(
                "turn events cannot be fed directly.",
                "a turn with no recorded obligation could never be confirmed.",
                "record the turn with reply_obligations, then call present().",
            )
        if event_type in ("generation_failed", "playback_failed"):
            return self._on_failure(event)

        # A finished playback starts nothing, and its proof is still true.
        dropped = [] if event_type == "playback_finished" else self._drop_unowed()
        result = self._feed(event)
        commands = dropped + result["commands"]
        payload = result["payload"]
        confirmed = None
        if event_type == "playback_finished" and payload.get("completed"):
            obligation_id = self._bound.get(payload["prompt_id"])
            if obligation_id:
                prompt = self.adapter.prompt(payload["prompt_id"])
                try:
                    confirmed = self.ledger.confirm(
                        obligation_id,
                        channel=VOICE_CHANNEL,
                        evidence_id=payload["generation_id"],
                        text_sha256=prompt["text_sha256"],
                    )
                except (ro.ObligationError, OSError) as exc:
                    self._note_problem(exc)
        fallback = None
        if event_type == "set_route":
            if self.held:
                pass
            elif not event.get("enabled"):
                fallback = self._fallback_all(commands)
            elif self._voice_obligation() is None and self._owed()[0]:
                earlier = self._problem
                resumed = self.present()
                commands += resumed["commands"]
                fallback = resumed["fallback"]
                self._problem = earlier or resumed["problem"]
        return self._report(
            commands,
            status="event_handled",
            confirmed=confirmed,
            fallback=fallback,
            adapter=result,
        )

    def _on_failure(self, event):
        """A voice failure cancels that audio and tries the fallback channel."""
        generation_id = event.get("generation_id")
        state = self.adapter.snapshot()
        prompt = state["prompts"].get(state["active_prompt_id"] or "")
        if (
            not generation_id
            or prompt is None
            or prompt["generation_id"] != generation_id
            or prompt["status"] not in ("generating", "playing")
        ):
            return self._report([], status="stale_failure_ignored")
        reason = f"{event['type']}: {event.get('reason') or 'no reason given'}"
        commands = list(self._feed({"type": "cancel", "reason": reason})["commands"])
        fallback = None if self.held else self._fallback_all(commands)
        return self._report(commands, status="voice_failed", fallback=fallback)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("owed", "confirm"))
    parser.add_argument("--answers-dir", help="answers directory holding state")
    parser.add_argument("--date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--obligation-id")
    parser.add_argument("--channel", help="fallback channel name, such as text")
    parser.add_argument("--message-id", help="id the channel returned")
    parser.add_argument("--text-sha256", help="hash of the exact text sent")
    args = parser.parse_args(argv)
    try:
        answers_dir = ro.resolve_answers_dir(args.answers_dir)
        if not answers_dir.exists():
            raise ConfirmationError(
                f"answers directory does not exist: {answers_dir}.",
                "owed turns live beside the answers file.",
                "pass the real answers directory or create it first.",
            )
        ledger = ConfirmationLedger(ro.ObligationStore(answers_dir))
        if args.command == "owed":
            owed = ledger.owed(args.date)
            result = {"ok": True, "satisfied": not owed, "owed": owed}
        else:
            if is_voice(args.channel):
                raise ConfirmationError(
                    "voice cannot be confirmed from the command line.",
                    "voice is confirmed only by a live playback_finished event.",
                    "pass playback events to TurnDelivery.handle_event().",
                )
            result = {
                "ok": True,
                **ledger.confirm(
                    args.obligation_id,
                    channel=args.channel,
                    evidence_id=args.message_id,
                    text_sha256=args.text_sha256,
                ),
            }
    except (ro.ObligationError, registry_mod.RegistryError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
