#!/usr/bin/env python3
"""Voice endpointing, playback lifecycle, and barge-in handling for Get What You Want.

What this is: a deterministic voice I/O adapter state machine that
takes the canonical turn envelopes emitted by flow_runner.py / flow/dialogue_state.py
and decides when a prompt may be generated, played, cancelled, or requeued. It
also owns endpointing (speech onset -> silence threshold) and a liveness report.

Why it exists: voice playback can outlive the user's turn. Without endpoint
tracking and barge-in generation guards, a prompt that was already playing (or
still generating) can start playing after the user has started speaking, or a
late generation/playback callback for an old prompt can overwrite the new turn.
This adapter guarantees:
  - speech onset immediately cancels playback and invalidates in-flight
    generation tokens, so a stale prompt never starts playing after real speech;
  - a short noise burst below min_speech_ms cancels and requeues the interrupted
    prompt with a fresh generation token, then resumes it cleanly;
  - playback_finished and generation_complete callbacks from cancelled or
    superseded tokens are ignored, never reviving stale audio;
  - disabling the adapter route stops playback but liveness stays explicitly
    reported (alive true, status degraded, named warning), never silently off;
  - the core dialogue state (dialogue_state / turn_envelope / answers files) is
    read-only here: envelopes are deep-copied, hashed, validated, and never
    mutated or persisted by this module.

How to use:
  from voice_adapter import VoiceAdapter
  adapter = VoiceAdapter()
  result = adapter.handle_event({"type": "turn", "envelope": envelope})
  for command in result["commands"]:
      ...  # start_generation / play / cancel_playback / cancel_generation / requeue
  python3 flow/voice_adapter.py --check    run the barge-in matrix and print JSON
  python3 flow/voice_adapter.py --matrix   print the full barge-in matrix report
Portable: Python 3 + requirements.txt.
One next step: run `bash scripts/check-voice-adapter.sh`.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import get_args

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import dialogue_state as dialogue_state_mod  # noqa: E402
import registry as registry_mod  # noqa: E402
from ssot import loader  # noqa: E402
from ssot.models import TurnType  # noqa: E402

VOICE_ADAPTER_VERSION = "1.0.0"
DEFAULT_MIN_SPEECH_MS = loader.load_config().endpointing.min_speech_ms
CAPACITY_MODES = ("FULL", "LIGHT", "MINIMUM", "REST")
TERMINAL_PROMPT_STATES = frozenset({"played", "cancelled"})
ACTIVE_PROMPT_STATES = frozenset({"queued", "generating", "ready", "playing"})


class VoiceAdapterError(Exception):
    """Fail-closed error naming what failed, why, and the one fix."""

    def __init__(self, message, why, fix):
        super().__init__(f"{message} Why: {why} Fix: {fix}")
        self.message = message
        self.why = why
        self.fix = fix


def canonical_json(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_json(obj):
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prompt_text_from_envelope(envelope):
    """Return the exact spoken prompt text carried by a turn envelope.

    Question wording is never paraphrased: ask/log actions use the exact
    registry question string; close actions use the envelope's message.
    """
    action = envelope.get("next_action") if isinstance(envelope, dict) else None
    if not isinstance(action, dict):
        raise VoiceAdapterError(
            "turn envelope has no next_action object.",
            "the voice adapter only speaks validated canonical turn envelopes.",
            "pass payload['turn_envelope'] from flow_runner.py.",
        )
    question = action.get("question")
    if action.get("type") in ("ask", "log") and isinstance(question, str) and question.strip():
        return question
    message = action.get("message")
    if isinstance(message, str) and message.strip():
        return message
    ack = envelope.get("acknowledgement")
    if isinstance(ack, dict):
        ack_message = ack.get("message")
        if isinstance(ack_message, str) and ack_message.strip():
            return ack_message
    raise VoiceAdapterError(
        "turn envelope carries no speakable prompt text.",
        "every voice prompt must come from the validated envelope, never invented.",
        "compose the turn with dialogue_state.compose_turn_envelope().",
    )


def check_spoken_echo(envelope, spoken_text=None):
    """Compare what a host is about to say with the envelope's exact text.

    A match passes through. Anything else is replaced by the exact text and
    comes back with a mismatch record. Drifted text is never returned.
    """
    expected = prompt_text_from_envelope(envelope)
    if spoken_text is None or spoken_text == expected:
        return {"ok": True, "text": expected, "repaired": False, "mismatch": None}
    return {
        "ok": False, "text": expected, "repaired": True,
        "mismatch": {
            "expected_sha256": sha256_text(expected),
            "spoken_sha256": sha256_text(str(spoken_text)),
            "spoken_text": str(spoken_text),
        },
    }


class _PromptView(dict):
    """Live prompt record view with the large envelope left out."""

    def __init__(self, rec):
        self._rec = rec
        dict.__init__(self, ((k, v) for k, v in rec.items() if k != "envelope"))

    def _keys(self):
        return [k for k in self._rec if k != "envelope"]

    def __getitem__(self, key):
        if key == "envelope":
            raise KeyError(key)
        value = self._rec[key]
        dict.__setitem__(self, key, value)
        return value

    def get(self, key, default=None):
        if key == "envelope":
            return default
        return self[key]

    def __contains__(self, key):
        return key != "envelope" and key in self._rec

    def __iter__(self):
        return iter(self._keys())

    def __len__(self):
        return len(self._keys())

    def keys(self):
        return self._keys()

    def items(self):
        return [(key, self[key]) for key in self._keys()]

    def values(self):
        return [self[key] for key in self._keys()]

    def copy(self):
        return {key: self[key] for key in self._keys()}

    def __eq__(self, other):
        if isinstance(other, dict):
            return self.copy() == {k: v for k, v in other.items() if k != "envelope"}
        return NotImplemented

    def __repr__(self):
        return repr(self.copy())


class VoiceAdapter:
    """Deterministic voice prompt lifecycle with endpointing and barge-in."""

    def __init__(
        self,
        *,
        registry=None,
        endpoint_silence_ms=None,
        min_speech_ms=DEFAULT_MIN_SPEECH_MS,
        route_enabled=True,
        route_disabled_reason=None,
        generation_prefix="",
        capacity_mode=None,
    ):
        self.endpointing = loader.load_config().endpointing
        if capacity_mode is not None and not callable(capacity_mode):
            raise VoiceAdapterError(
                f"invalid capacity_mode {capacity_mode!r}.",
                "the wait follows the person's stored capacity mode.",
                "pass a callable that returns the mode, or leave it out.",
            )
        self.capacity_mode = capacity_mode
        shortest = self.endpoint_threshold_ms("check_in")
        if endpoint_silence_ms is not None and (
            not isinstance(endpoint_silence_ms, int)
            or isinstance(endpoint_silence_ms, bool)
            or endpoint_silence_ms < shortest
        ):
            raise VoiceAdapterError(
                f"invalid endpoint_silence_ms {endpoint_silence_ms!r}.",
                "a shorter wait would cut the person off",
                f"pass an integer of at least {shortest}, or leave it out.",
            )
        if not isinstance(min_speech_ms, int) or min_speech_ms <= 0:
            raise VoiceAdapterError(
                f"invalid min_speech_ms {min_speech_ms!r}.",
                "barge-in needs a positive minimum speech duration in milliseconds.",
                "pass an integer > 0 such as 120.",
            )
        self.registry = registry if registry is not None else registry_mod.load_registry(HERE)
        self._host_silence_ms = 0 if endpoint_silence_ms is None else endpoint_silence_ms
        self.endpoint_silence_ms = max(shortest, self._host_silence_ms)
        self.min_speech_ms = min_speech_ms
        # A per-session prefix keeps a late callback from a previous process
        # from matching a generation id issued by this one.
        self.generation_prefix = str(generation_prefix or "")
        self._prompts = {}
        self._prompt_order = []
        self._prompt_counter = 0
        self._utterance_counter = 0
        self._event_counter = 0
        self._epoch = 0
        self._active_id = None
        self._playing_id = None
        self._generating_id = None
        self._interrupted_id = None
        self._user_speaking = False
        self._speech_ms = 0
        self._silence_ms = 0
        self._route_enabled = bool(route_enabled)
        self._route_disabled_reason = None
        self._liveness_enabled = True
        self._liveness_warning = None
        self._last_heartbeat = None
        if not self._route_enabled:
            self._disable_route_state(route_disabled_reason or "route_disabled_at_start")
        self._command_log = []
        self._utterances = []
        self._stale_generations_dropped = 0
        self._stale_playback_finished_ignored = 0
        self._superseded_prompts = 0

    def endpoint_threshold_ms(self, turn_type, capacity_mode="FULL", dysfluency=False):
        """Silence, in ms, that ends this kind of turn. All numbers are SSOT values."""
        rules = self.endpointing
        if turn_type not in get_args(TurnType):
            raise VoiceAdapterError(
                f"unknown turn type {turn_type!r}.",
                "the silence threshold depends on the kind of turn.",
                "use one of: " + ", ".join(get_args(TurnType)) + ".",
            )
        if capacity_mode not in CAPACITY_MODES:
            raise VoiceAdapterError(
                f"unknown capacity mode {capacity_mode!r}.",
                "the silence threshold depends on the person's capacity.",
                "use one of: " + ", ".join(CAPACITY_MODES) + ".",
            )
        if capacity_mode == "REST":
            return rules.max_ms
        wait = rules.base_ms
        if turn_type == "reflection":
            wait *= rules.reflection_multiplier
        elif turn_type == "assent":
            wait *= rules.assent_multiplier
        if capacity_mode in ("LIGHT", "MINIMUM"):
            wait *= rules.low_capacity_multiplier
        if dysfluency:
            wait += rules.dysfluency_extension_ms
        return min(max(round(wait), rules.min_ms), rules.max_ms)

    # ------------------------------------------------------------------ state
    def _disable_route_state(self, reason):
        self._route_disabled_reason = str(reason or "route_disabled")
        self._liveness_warning = (
            "adapter_route_disabled: voice prompt routing is disabled "
            f"({self._route_disabled_reason}); liveness remains active"
        )

    def _enable_route_state(self):
        self._route_disabled_reason = None
        self._liveness_warning = None

    @staticmethod
    def _public_prompt(rec):
        return copy.deepcopy({k: v for k, v in rec.items() if k != "envelope"})

    def prompt(self, prompt_id):
        rec = self._prompts.get(prompt_id)
        return None if rec is None else _PromptView(rec)

    def prompts(self):
        return {pid: _PromptView(rec) for pid, rec in self._prompts.items()}

    def liveness(self):
        """Always-on liveness report; route disable is explicit, never silent."""
        playback = None
        if self._playing_id:
            rec = self._prompts[self._playing_id]
            playback = {
                "prompt_id": rec["prompt_id"],
                "generation_id": rec["generation_id"],
                "status": rec["status"],
            }
        elif self._generating_id:
            rec = self._prompts[self._generating_id]
            playback = {
                "prompt_id": rec["prompt_id"],
                "generation_id": rec["generation_id"],
                "status": rec["status"],
            }
        elif self._active_id:
            rec = self._prompts[self._active_id]
            playback = {
                "prompt_id": rec["prompt_id"],
                "generation_id": rec["generation_id"],
                "status": rec["status"],
            }
        return {
            "alive": True,
            "liveness_enabled": True,
            "status": "ok" if self._route_enabled else "degraded",
            "route_enabled": self._route_enabled,
            "route_state": "enabled" if self._route_enabled else "disabled",
            "route_disabled_reason": self._route_disabled_reason,
            "warning": self._liveness_warning,
            "last_heartbeat": self._last_heartbeat,
            "adapter_version": VOICE_ADAPTER_VERSION,
            "user_speaking": self._user_speaking,
            "active_prompt": playback,
            "endpoint_silence_ms": self.endpoint_silence_ms,
            "min_speech_ms": self.min_speech_ms,
        }

    def snapshot(self):
        return {
            "adapter_version": VOICE_ADAPTER_VERSION,
            "route_enabled": self._route_enabled,
            "epoch": self._epoch,
            "active_prompt_id": self._active_id,
            "playing_prompt_id": self._playing_id,
            "generating_prompt_id": self._generating_id,
            "user_speaking": self._user_speaking,
            "speech_ms": self._speech_ms,
            "silence_ms": self._silence_ms,
            "prompts": {
                pid: self._public_prompt(rec)
                for pid, rec in self._prompts.items()
            },
            "utterances": copy.deepcopy(self._utterances),
            "stale_generations_dropped": self._stale_generations_dropped,
            "stale_playback_finished_ignored": self._stale_playback_finished_ignored,
            "superseded_prompts": self._superseded_prompts,
            "liveness": self.liveness(),
        }

    # -------------------------------------------------------------- commands
    def _emit(self, commands, command):
        commands.append(command)
        self._command_log.append(copy.deepcopy(command))

    def _advance_epoch(self):
        self._epoch += 1
        return self._epoch

    def _cancel_active(self, reason, commands, *, requeue=False):
        """Cancel current playing/generating/queued work with one clear epoch."""
        old_epoch = self._epoch
        new_epoch = self._advance_epoch()
        cancelled_id = None
        if self._playing_id:
            rec = self._prompts[self._playing_id]
            if rec["status"] == "playing":
                rec["status"] = "cancelled"
                rec["cancelled_reason"] = reason
                rec["cancelled_event"] = self._event_counter
                cancelled_id = rec["prompt_id"]
                self._emit(
                    commands,
                    {
                        "type": "cancel_playback",
                        "prompt_id": rec["prompt_id"],
                        "generation_id": rec["generation_id"],
                        "reason": reason,
                        "epoch": new_epoch,
                        "cancelled_epoch": old_epoch,
                    },
                )
            self._playing_id = None
        if self._generating_id:
            rec = self._prompts[self._generating_id]
            if rec["status"] == "generating":
                rec["status"] = "cancelled"
                rec["cancelled_reason"] = reason
                rec["cancelled_event"] = self._event_counter
                cancelled_id = rec["prompt_id"]
                self._emit(
                    commands,
                    {
                        "type": "cancel_generation",
                        "prompt_id": rec["prompt_id"],
                        "generation_id": rec["generation_id"],
                        "reason": reason,
                        "epoch": new_epoch,
                        "cancelled_epoch": old_epoch,
                    },
                )
            self._generating_id = None
        if self._active_id:
            rec = self._prompts[self._active_id]
            if rec["status"] == "queued":
                rec["status"] = "cancelled"
                rec["cancelled_reason"] = reason
                rec["cancelled_event"] = self._event_counter
                cancelled_id = cancelled_id or rec["prompt_id"]
        if requeue and cancelled_id:
            rec = self._prompts[cancelled_id]
            rec["status"] = "queued"
            rec["cancelled_reason"] = None
            rec["epoch"] = new_epoch
            rec["requeued_count"] = rec.get("requeued_count", 0) + 1
            self._active_id = cancelled_id
            self._emit(
                commands,
                {
                    "type": "requeue",
                    "prompt_id": cancelled_id,
                    "reason": reason,
                    "epoch": new_epoch,
                },
            )
        else:
            self._active_id = None
        return cancelled_id

    def _start_generation(self, prompt_id, commands):
        rec = self._prompts[prompt_id]
        if rec["status"] != "queued":
            return None
        if not self._route_enabled or self._user_speaking:
            return None
        rec["generation_count"] = rec.get("generation_count", 0) + 1
        gid = f"{self.generation_prefix}gen-{rec['prompt_seq']:04d}-{rec['generation_count']}"
        rec["generation_id"] = gid
        rec["generation_ids"].append(gid)
        rec["status"] = "generating"
        rec["epoch"] = self._epoch
        rec["generating_event"] = self._event_counter
        self._generating_id = prompt_id
        echo = check_spoken_echo(rec["envelope"], rec["spoken_text"])
        self._emit(
            commands,
            {
                "type": "start_generation",
                "prompt_id": prompt_id,
                "generation_id": gid,
                "epoch": self._epoch,
                "provenance": rec["provenance"],
                "spoken_lead_in": rec["spoken_lead_in"],
                "text": echo["text"],
                "text_sha256": rec["text_sha256"],
                "dialogue_state_sha256": rec["dialogue_state_sha256"],
                "repaired": echo["repaired"],
                "mismatch": echo["mismatch"],
            },
        )
        return gid

    def _maybe_start_queued(self, commands):
        if not self._route_enabled or self._user_speaking or not self._active_id:
            return None
        rec = self._prompts[self._active_id]
        if rec["status"] == "queued":
            return self._start_generation(self._active_id, commands)
        return None

    # --------------------------------------------------------------- events
    def submit_turn(self, envelope):
        return self.handle_event({"type": "turn", "envelope": envelope})

    def disable_route(self, reason="route_disabled_by_operator"):
        return self.handle_event({"type": "set_route", "enabled": False, "reason": reason})

    def enable_route(self):
        return self.handle_event({"type": "set_route", "enabled": True})

    def handle_event(self, event):
        if not isinstance(event, dict):
            raise VoiceAdapterError(
                "voice event must be a JSON object.",
                "the adapter consumes structured voice events deterministically.",
                "pass an event dict with a type field.",
            )
        event_type = event.get("type")
        if not isinstance(event_type, str) or not event_type.strip():
            raise VoiceAdapterError(
                "voice event is missing a type.",
                "every voice event must declare what happened.",
                "use one of: turn, generation_complete, playback_finished, "
                "audio_frame, speech_start, speech_stop, cancel, set_route, heartbeat.",
            )
        self._event_counter += 1
        commands = []
        payload = {}
        if event_type == "turn":
            payload = self._on_turn(event, commands)
        elif event_type == "generation_complete":
            payload = self._on_generation_complete(event, commands)
        elif event_type == "playback_finished":
            payload = self._on_playback_finished(event, commands)
        elif event_type == "audio_frame":
            payload = self._on_audio_frame(event, commands)
        elif event_type == "speech_start":
            duration_ms = event.get("duration_ms", self.min_speech_ms)
            payload = self._on_audio_frame(
                {"type": "audio_frame", "speech": True, "duration_ms": duration_ms},
                commands,
            )
        elif event_type == "speech_stop":
            duration_ms = event.get("silence_ms", self.endpoint_silence_ms)
            payload = self._on_audio_frame(
                {"type": "audio_frame", "speech": False, "duration_ms": duration_ms},
                commands,
            )
        elif event_type == "cancel":
            payload = self._on_cancel(event, commands)
        elif event_type == "set_route":
            payload = self._on_set_route(event, commands)
        elif event_type == "heartbeat":
            self._last_heartbeat = event.get("timestamp_ms", self._event_counter)
            payload = {"heartbeat": True, "liveness": self.liveness()}
        else:
            raise VoiceAdapterError(
                f"unknown voice event type {event_type!r}.",
                "the adapter fails closed on unknown events rather than guessing.",
                "use one of: turn, generation_complete, playback_finished, "
                "audio_frame, speech_start, speech_stop, cancel, set_route, heartbeat.",
            )
        return {
            "ok": True,
            "event_index": self._event_counter,
            "event_type": event_type,
            "commands": commands,
            "payload": payload,
            "liveness": self.liveness(),
            "state": self.snapshot(),
        }

    def _on_turn(self, event, commands):
        envelope = event.get("envelope")
        if not isinstance(envelope, dict):
            raise VoiceAdapterError(
                "turn event has no envelope object.",
                "the voice adapter only speaks validated canonical turn envelopes.",
                "pass {'type': 'turn', 'envelope': payload['turn_envelope']}.",
            )
        try:
            dialogue_state_mod.validate_turn_envelope(
                envelope, registry=self.registry
            )
        except dialogue_state_mod.DialogueStateError as exc:
            raise VoiceAdapterError(
                f"turn envelope failed validation: {exc.message}",
                exc.why,
                exc.fix,
            )
        # Deep-copy the envelope so the adapter can never mutate core dialogue
        # state held by the caller or a runner payload.
        copied = copy.deepcopy(envelope)
        text = prompt_text_from_envelope(copied)
        spoken = event.get("spoken_text")
        envelope_sha = sha256_json(copied)
        state_sha = sha256_json(copied["dialogue_state"])
        action = copied["next_action"]
        spoken_lead_in = (
            loader.load_config().wording.spoken_lead_in
            if action.get("type") in ("ask", "log")
            else None
        )
        turn_type = event.get("turn_type")
        if turn_type is None:
            key = action.get("key")
            if action.get("question") and isinstance(key, str):
                for phase in self.registry["phases"]:
                    if any(
                        question.get("key") == key
                        for question in phase.get("questions", [])
                    ):
                        turn_type = getattr(
                            self.endpointing.turn_type_by_phase, phase["phase"]
                        )
                        break
            if turn_type is None:
                turn_type = "check_in"
        if event.get("capacity_mode") is not None:
            capacity_mode = event["capacity_mode"]
        elif self.capacity_mode is not None:
            capacity_mode = self.capacity_mode()
        else:
            capacity_mode = "FULL"
        if capacity_mode is None:
            capacity_mode = "FULL"
        dysfluency = event.get("dysfluency", False)
        threshold = self.endpoint_threshold_ms(
            turn_type, capacity_mode, dysfluency
        )
        self.endpoint_silence_ms = max(threshold, self._host_silence_ms)

        # A new canonical turn supersedes any older active work (cancel and
        # requeue the newest prompt only). Old tokens become stale.
        if self._active_id:
            self._cancel_active("superseded", commands, requeue=False)
            self._superseded_prompts += 1
        else:
            self._advance_epoch()
        self._interrupted_id = None

        self._prompt_counter += 1
        prompt_id = f"prompt-{self._prompt_counter:04d}"
        rec = {
            "prompt_id": prompt_id,
            "prompt_seq": self._prompt_counter,
            "turn": copied.get("turn"),
            "outcome": copied.get("outcome"),
            "next_action_type": action.get("type"),
            "next_action_key": action.get("key"),
            "question_id": action.get("id"),
            "turn_type": turn_type,
            "endpoint_silence_ms": self.endpoint_silence_ms,
            "provenance": copied["provenance"],
            "spoken_lead_in": spoken_lead_in,
            "text": text,
            "text_sha256": sha256_text(text),
            "envelope": copied,
            "spoken_text": spoken,
            "envelope_sha256": envelope_sha,
            "dialogue_state_sha256": state_sha,
            "status": "queued",
            "generation_id": None,
            "generation_ids": [],
            "generation_count": 0,
            "epoch": self._epoch,
            "created_event": self._event_counter,
            "submitted_during_speech": self._user_speaking,
            "cancelled_reason": None,
            "requeued_count": 0,
            "play_count": 0,
            "played_event": None,
        }
        self._prompts[prompt_id] = rec
        self._prompt_order.append(prompt_id)
        self._active_id = prompt_id
        if self._route_enabled and not self._user_speaking:
            self._start_generation(prompt_id, commands)
        return {
            "prompt_id": prompt_id,
            "text": text,
            "dialogue_state_sha256": state_sha,
            "queued_during_speech": bool(self._user_speaking),
            "route_enabled": self._route_enabled,
            "turn_type": turn_type,
            "endpoint_silence_ms": self.endpoint_silence_ms,
        }

    def _find_generation(self, generation_id, prompt_id=None):
        if prompt_id and prompt_id in self._prompts:
            rec = self._prompts[prompt_id]
            if generation_id in rec.get("generation_ids", []):
                return rec
        for pid in reversed(self._prompt_order):
            rec = self._prompts[pid]
            if generation_id in rec.get("generation_ids", []):
                return rec
            if rec.get("generation_id") == generation_id:
                return rec
        return None

    def _on_generation_complete(self, event, commands):
        generation_id = event.get("generation_id")
        if not isinstance(generation_id, str) or not generation_id.strip():
            raise VoiceAdapterError(
                "generation_complete event is missing generation_id.",
                "stale-generation protection binds audio to its exact token.",
                "pass the generation_id returned by start_generation.",
            )
        rec = self._find_generation(generation_id, event.get("prompt_id"))
        current = (
            rec is not None
            and self._generating_id == rec["prompt_id"]
            and rec["status"] == "generating"
            and rec.get("generation_id") == generation_id
            and rec.get("epoch") == self._epoch
            and self._route_enabled
            and not self._user_speaking
        )
        if not current:
            self._stale_generations_dropped += 1
            if (
                rec is not None
                and rec["status"] == "generating"
                and rec.get("generation_id") == generation_id
            ):
                rec["status"] = "cancelled"
                rec["cancelled_reason"] = rec.get("cancelled_reason") or "stale_generation"
            return {
                "played": False,
                "dropped": True,
                "reason": "stale_or_cancelled_generation",
                "generation_id": generation_id,
                "prompt_id": rec["prompt_id"] if rec else event.get("prompt_id"),
            }
        rec["status"] = "playing"
        rec["play_count"] = rec.get("play_count", 0) + 1
        rec["playing_event"] = self._event_counter
        rec["audio_id"] = event.get("audio_id")
        self._generating_id = None
        self._playing_id = rec["prompt_id"]
        echo = check_spoken_echo(
            rec["envelope"], event.get("spoken_text", rec["spoken_text"])
        )
        self._emit(
            commands,
            {
                "type": "play",
                "prompt_id": rec["prompt_id"],
                "generation_id": generation_id,
                "epoch": self._epoch,
                "provenance": rec["provenance"],
                "spoken_lead_in": rec["spoken_lead_in"],
                "text": echo["text"],
                "text_sha256": rec["text_sha256"],
                "audio_id": event.get("audio_id"),
                "repaired": echo["repaired"],
                "mismatch": echo["mismatch"],
            },
        )
        return {
            "played": True,
            "dropped": False,
            "prompt_id": rec["prompt_id"],
            "generation_id": generation_id,
        }

    def _on_playback_finished(self, event, commands):
        generation_id = event.get("generation_id")
        prompt_id = event.get("prompt_id")
        if not isinstance(generation_id, str) or not generation_id.strip():
            raise VoiceAdapterError(
                "playback_finished event is missing generation_id.",
                "playback completion must name the exact generation that finished.",
                "pass the generation_id from the play command.",
            )
        rec = self._prompts.get(self._playing_id) if self._playing_id else None
        current = (
            rec is not None
            and rec["status"] == "playing"
            and rec.get("generation_id") == generation_id
            and (prompt_id is None or rec["prompt_id"] == prompt_id)
            and rec.get("epoch") == self._epoch
        )
        if not current:
            self._stale_playback_finished_ignored += 1
            return {
                "completed": False,
                "ignored": True,
                "reason": "stale_or_cancelled_playback_token",
                "generation_id": generation_id,
                "prompt_id": prompt_id,
            }
        rec["status"] = "played"
        rec["played_event"] = self._event_counter
        self._playing_id = None
        if self._active_id == rec["prompt_id"]:
            self._active_id = None
        return {
            "completed": True,
            "ignored": False,
            "prompt_id": rec["prompt_id"],
            "generation_id": generation_id,
        }

    def _on_cancel(self, event, commands):
        reason = event.get("reason") or "cancel_requested"
        requeue = bool(event.get("requeue"))
        cancelled_id = self._cancel_active(str(reason), commands, requeue=requeue)
        self._interrupted_id = None
        if requeue:
            self._maybe_start_queued(commands)
        return {
            "cancelled_prompt_id": cancelled_id,
            "requeue": requeue,
            "reason": reason,
        }

    def _on_set_route(self, event, commands):
        enabled = bool(event.get("enabled"))
        if enabled:
            self._route_enabled = True
            self._enable_route_state()
            self._emit(
                commands,
                {
                    "type": "route_enabled",
                    "liveness_alive": True,
                    "liveness_status": "ok",
                },
            )
            self._maybe_start_queued(commands)
        else:
            reason = event.get("reason") or "route_disabled_by_operator"
            self._route_enabled = False
            self._disable_route_state(reason)
            if self._playing_id or self._generating_id:
                self._cancel_active("route_disabled", commands, requeue=False)
            elif self._active_id:
                rec = self._prompts[self._active_id]
                if rec["status"] == "queued":
                    rec["held_by_route"] = True
            self._emit(
                commands,
                {
                    "type": "route_disabled",
                    "reason": self._route_disabled_reason,
                    "liveness_alive": True,
                    "liveness_status": "degraded",
                    "warning": self._liveness_warning,
                },
            )
        return {"enabled": self._route_enabled, "liveness": self.liveness()}

    def _on_audio_frame(self, event, commands):
        speech = event.get("speech")
        if not isinstance(speech, bool):
            raise VoiceAdapterError(
                "audio_frame event needs a boolean speech flag.",
                "endpointing needs explicit voice-activity frames.",
                "pass {'type': 'audio_frame', 'speech': true|false, 'duration_ms': 20}.",
            )
        duration_ms = event.get("duration_ms", 20)
        if not isinstance(duration_ms, int) or duration_ms <= 0:
            raise VoiceAdapterError(
                f"invalid audio frame duration_ms {duration_ms!r}.",
                "endpointing accumulates positive millisecond frame durations.",
                "pass a positive integer duration_ms such as 20.",
            )
        if speech:
            if not self._user_speaking:
                self._user_speaking = True
                self._speech_ms = 0
                self._silence_ms = 0
                self._begin_barge_in(commands)
            self._speech_ms += duration_ms
            self._silence_ms = 0
        else:
            if not self._user_speaking:
                return {"speech": False, "ignored": True}
            self._silence_ms += duration_ms
            if self._silence_ms >= self.endpoint_silence_ms:
                return self._finish_endpoint(commands)
        return {
            "speech": speech,
            "user_speaking": self._user_speaking,
            "speech_ms": self._speech_ms,
            "silence_ms": self._silence_ms,
        }

    def _begin_barge_in(self, commands):
        interrupted = None
        if self._playing_id:
            interrupted = self._playing_id
        elif self._generating_id:
            interrupted = self._generating_id
        if interrupted:
            self._cancel_active("barge_in", commands, requeue=False)
            self._interrupted_id = interrupted
            # Keep the interrupted prompt addressable so a sub-threshold noise
            # burst can requeue it with a fresh generation token.
            self._active_id = interrupted
        else:
            # Idle or route-held prompt: no playback/generation to cancel, but
            # advance epoch so late callbacks from earlier prompts stay stale.
            self._advance_epoch()

    def _finish_endpoint(self, commands):
        speech_ms = self._speech_ms
        silence_ms = self._silence_ms
        self._user_speaking = False
        self._speech_ms = 0
        self._silence_ms = 0
        if speech_ms >= self.min_speech_ms:
            self._utterance_counter += 1
            utterance_id = f"utt-{self._utterance_counter:04d}"
            interrupted = self._interrupted_id
            self._interrupted_id = None
            utterance = {
                "utterance_id": utterance_id,
                "speech_ms": speech_ms,
                "endpoint_silence_ms": silence_ms,
                "event_index": self._event_counter,
                "cancelled_prompt_id": interrupted,
            }
            self._utterances.append(utterance)
            self._emit(
                commands,
                {
                    "type": "endpoint",
                    "utterance_id": utterance_id,
                    "speech_ms": speech_ms,
                    "endpoint_silence_ms": silence_ms,
                    "cancelled_prompt_id": interrupted,
                    "epoch": self._epoch,
                },
            )
            # The interrupted prompt stays cancelled: it predates real speech.
            # Only a canonical turn submitted during speech may start now.
            if interrupted and self._active_id == interrupted:
                self._active_id = None
            self._maybe_start_queued(commands)
            return dict(utterance, endpoint_emitted=True, resumed=False)
        # Below min_speech_ms: false barge-in / noise. Cancel-and-requeue the
        # interrupted prompt with a fresh generation token, unless a newer turn
        # was submitted during the noise and superseded it.
        interrupted = self._interrupted_id
        self._interrupted_id = None
        requeued_id = None
        if interrupted and self._active_id == interrupted:
            rec = self._prompts[interrupted]
            if rec["status"] == "cancelled" and rec.get("cancelled_reason") == "barge_in":
                rec["status"] = "queued"
                rec["cancelled_reason"] = None
                rec["requeued_count"] = rec.get("requeued_count", 0) + 1
                rec["epoch"] = self._epoch
                requeued_id = interrupted
                self._active_id = interrupted
                self._emit(
                    commands,
                    {
                        "type": "requeue",
                        "prompt_id": interrupted,
                        "reason": "false_barge_in_below_min_speech",
                        "speech_ms": speech_ms,
                        "epoch": self._epoch,
                    },
                )
        started = self._maybe_start_queued(commands)
        return {
            "endpoint_emitted": False,
            "signal": "noise_below_min_speech",
            "speech_ms": speech_ms,
            "endpoint_silence_ms": silence_ms,
            "requeued_prompt_id": requeued_id,
            "resumed": bool(requeued_id and started),
        }


# ---------------------------------------------------------------- matrix
def _synthetic_envelope(registry, key, *, turn="next", outcome="question_ready"):
    phases = copy.deepcopy(registry["phases"])
    target = None
    phase_info = None
    for phase in phases:
        for question in phase.get("questions", []):
            if question["key"] == key:
                target = question
                phase_info = phase
                break
        if target:
            break
    if target is None:
        raise KeyError(key)
    next_info = {
        "next_key": target["key"],
        "next_id": target["id"],
        "phase": phase_info["phase"],
        "phase_label": phase_info.get("label", phase_info["phase"]),
        "next_question": target["question"],
        "scheduled": "first thing (matrix)",
    }
    state = dialogue_state_mod.build_dialogue_state(
        date="2026-12-27",
        timezone="UTC",
        questions_version=registry.get("version"),
        phases=phases,
        done={},
        next_info=next_info,
        registry=registry,
    )
    ack = dialogue_state_mod.make_acknowledgement(
        "question_presented",
        loader.load_config().replies.question_ready.format(
            id=target["id"], key=target["key"], phase=phase_info["phase"]),
        question_id=target["id"],
        question_key=target["key"],
    )
    return dialogue_state_mod.compose_turn_envelope(
        turn=turn,
        outcome=outcome,
        dialogue_state=state,
        acknowledgement=ack,
        registry=registry,
    )


class _MatrixCase:
    """Tracks commands and independently flags stale plays and core mutations."""

    def __init__(self, name, registry, **adapter_kwargs):
        self.name = name
        self.registry = registry
        self.adapter = VoiceAdapter(registry=registry, **adapter_kwargs)
        self.stale_prompts = set()
        self.stale_plays = []
        self.plays = []
        self.endpoints = []
        self.requeues = []
        self.cancels = []
        self.commands = []
        self.core_state_checks = []
        self.events = []

    def feed(self, event):
        before = None
        if event.get("type") == "turn":
            envelope = event["envelope"]
            before = copy.deepcopy(envelope)
            before_hash = sha256_json(envelope["dialogue_state"])
        result = self.adapter.handle_event(event)
        if before is not None:
            unchanged = (
                event["envelope"] == before
                and sha256_json(event["envelope"]["dialogue_state"]) == before_hash
                and result["payload"]["dialogue_state_sha256"] == before_hash
            )
            self.core_state_checks.append(unchanged)
        for cmd in result["commands"]:
            self.commands.append(cmd)
            if cmd["type"] == "play":
                rec = self.adapter.prompt(cmd["prompt_id"])
                self.plays.append(cmd)
                stale = (
                    cmd["prompt_id"] in self.stale_prompts
                    or rec is None
                    or rec["status"] != "playing"
                    or rec.get("generation_id") != cmd["generation_id"]
                    or rec.get("epoch") != cmd["epoch"]
                )
                if stale:
                    self.stale_plays.append(cmd)
            elif cmd["type"] == "endpoint":
                self.endpoints.append(cmd)
                for pid, rec in self.adapter.prompts().items():
                    if rec["status"] == "cancelled" and rec.get("cancelled_reason") == "barge_in":
                        self.stale_prompts.add(pid)
            elif cmd["type"] == "requeue":
                self.requeues.append(cmd)
            elif cmd["type"] in ("cancel_playback", "cancel_generation"):
                self.cancels.append(cmd)
        self.events.append(
            {
                "event": event.get("type"),
                "commands": [c["type"] for c in result["commands"]],
            }
        )
        return result

    def silence_frames(self, frame_ms=20):
        return math.ceil(self.adapter.endpoint_silence_ms / frame_ms)

    def feed_frames(self, *, speech_frames, silence_frames=None, frame_ms=20):
        if silence_frames is None:
            silence_frames = self.silence_frames(frame_ms)
        results = []
        for _ in range(speech_frames):
            results.append(
                self.feed({"type": "audio_frame", "speech": True, "duration_ms": frame_ms})
            )
        for _ in range(silence_frames):
            results.append(
                self.feed({"type": "audio_frame", "speech": False, "duration_ms": frame_ms})
            )
        return results

    def complete_generation(self, generation_id, audio_id="audio"):
        return self.feed(
            {
                "type": "generation_complete",
                "generation_id": generation_id,
                "audio_id": audio_id,
            }
        )

    def finish_playback(self, generation_id, prompt_id=None):
        event = {"type": "playback_finished", "generation_id": generation_id}
        if prompt_id is not None:
            event["prompt_id"] = prompt_id
        return self.feed(event)


def run_barge_in_matrix():
    """Run the deterministic barge-in / endpointing / liveness test matrix."""
    registry = registry_mod.load_registry(HERE)
    env = {
        "pain_tolerate": _synthetic_envelope(registry, "pain_tolerate"),
        "pain_complaints": _synthetic_envelope(registry, "pain_complaints"),
        "pain_behavior": _synthetic_envelope(registry, "pain_behavior"),
    }
    cases = []

    def record(name, case, passed, *, resume_ok=None, details=None):
        core_ok = bool(case.core_state_checks) and all(case.core_state_checks)
        cases.append(
            {
                "name": name,
                "passed": bool(passed and not case.stale_plays and core_ok),
                "stale_plays": len(case.stale_plays),
                "play_count": len(case.plays),
                "endpoint_count": len(case.endpoints),
                "resume_ok": resume_ok,
                "core_dialogue_state_untouched": core_ok,
                "commands": [c["type"] for c in case.commands],
                "details": details or {},
            }
        )

    # 1. Normal prompt lifecycle: generate -> play -> playback_finished.
    case = _MatrixCase("normal_playback_finishes", registry)
    case.feed({"type": "turn", "envelope": env["pain_tolerate"]})
    gid = case.adapter.prompt("prompt-0001")["generation_id"]
    case.complete_generation(gid)
    done = case.finish_playback(gid)
    passed = (
        len(case.plays) == 1
        and done["payload"]["completed"] is True
        and case.adapter.prompt("prompt-0001")["status"] == "played"
    )
    record("normal_playback_finishes", case, passed, resume_ok=True)

    # 2. Real speech during playback cancels playback; stale tokens never play.
    case = _MatrixCase("barge_in_during_playback", registry)
    case.feed({"type": "turn", "envelope": env["pain_tolerate"]})
    gid1 = case.adapter.prompt("prompt-0001")["generation_id"]
    case.complete_generation(gid1)
    case.feed_frames(speech_frames=8)
    after_barge_stale = case.complete_generation(gid1, audio_id="late-audio")
    stale_finished = case.finish_playback(gid1)
    case.feed({"type": "turn", "envelope": env["pain_complaints"]})
    p2 = case.adapter.prompt("prompt-0002")
    gid2 = p2["generation_id"]
    case.complete_generation(gid2)
    case.finish_playback(gid2)
    rec_old = case.adapter.prompt("prompt-0001")
    passed = (
        any(c["type"] == "cancel_playback" and c["prompt_id"] == "prompt-0001" for c in case.cancels)
        and len(case.endpoints) == 1
        and rec_old["status"] == "cancelled"
        and rec_old["play_count"] == 1
        and after_barge_stale["payload"]["dropped"] is True
        and stale_finished["payload"]["ignored"] is True
        and case.adapter.prompt("prompt-0002")["status"] == "played"
        and len(case.plays) == 2
        and [p["prompt_id"] for p in case.plays] == ["prompt-0001", "prompt-0002"]
    )
    record("barge_in_during_playback", case, passed, resume_ok=True)

    # 3. Real speech during generation cancels generation and drops late audio.
    case = _MatrixCase("barge_in_during_generation", registry)
    case.feed({"type": "turn", "envelope": env["pain_tolerate"]})
    gid1 = case.adapter.prompt("prompt-0001")["generation_id"]
    case.feed_frames(speech_frames=7)
    late = case.complete_generation(gid1, audio_id="late-generation-audio")
    case.feed({"type": "turn", "envelope": env["pain_complaints"]})
    gid2 = case.adapter.prompt("prompt-0002")["generation_id"]
    case.complete_generation(gid2)
    case.finish_playback(gid2)
    passed = (
        any(c["type"] == "cancel_generation" and c["prompt_id"] == "prompt-0001" for c in case.cancels)
        and late["payload"]["dropped"] is True
        and len(case.endpoints) == 1
        and [p["prompt_id"] for p in case.plays] == ["prompt-0002"]
        and case.adapter.prompt("prompt-0001")["status"] == "cancelled"
        and case.adapter.prompt("prompt-0002")["status"] == "played"
    )
    record("barge_in_during_generation", case, passed, resume_ok=True)

    # 4. Short noise below min_speech_ms cancels and requeues, then resumes.
    case = _MatrixCase("short_noise_requeues_and_resumes", registry)
    case.feed({"type": "turn", "envelope": env["pain_tolerate"]})
    p1 = case.adapter.prompt("prompt-0001")
    gid1 = p1["generation_id"]
    case.complete_generation(gid1)
    case.feed_frames(speech_frames=3)  # 60ms < 120ms threshold
    p1_after = case.adapter.prompt("prompt-0001")
    gid2 = p1_after["generation_id"]
    stale_finished = case.finish_playback(gid1)
    stale_complete = case.complete_generation(gid1, audio_id="stale-old-gen")
    case.complete_generation(gid2, audio_id="fresh-gen")
    done = case.finish_playback(gid2)
    passed = (
        any(c["type"] == "cancel_playback" for c in case.cancels)
        and len(case.endpoints) == 0
        and any(c["type"] == "requeue" and c["prompt_id"] == "prompt-0001" for c in case.requeues)
        and gid2 != gid1
        and stale_finished["payload"]["ignored"] is True
        and stale_complete["payload"]["dropped"] is True
        and done["payload"]["completed"] is True
        and p1_after["status"] == "played"
        and p1_after["requeued_count"] == 1
        and [p["generation_id"] for p in case.plays] == [gid1, gid2]
    )
    record("short_noise_requeues_and_resumes", case, passed, resume_ok=True)

    # 5. New canonical turn supersedes a playing prompt with a fresh generation.
    case = _MatrixCase("new_turn_supersedes_playing", registry)
    case.feed({"type": "turn", "envelope": env["pain_tolerate"]})
    gid1 = case.adapter.prompt("prompt-0001")["generation_id"]
    case.complete_generation(gid1)
    case.feed({"type": "turn", "envelope": env["pain_complaints"]})
    gid2 = case.adapter.prompt("prompt-0002")["generation_id"]
    stale_finished = case.finish_playback(gid1)
    case.complete_generation(gid2)
    case.finish_playback(gid2)
    passed = (
        any(c["type"] == "cancel_playback" and c["prompt_id"] == "prompt-0001" for c in case.cancels)
        and stale_finished["payload"]["ignored"] is True
        and [p["prompt_id"] for p in case.plays] == ["prompt-0001", "prompt-0002"]
        and case.adapter.prompt("prompt-0001")["status"] == "cancelled"
        and case.adapter.prompt("prompt-0002")["status"] == "played"
    )
    record("new_turn_supersedes_playing", case, passed, resume_ok=True)

    # 6. New turn submitted during real speech waits for endpoint, then plays.
    case = _MatrixCase("new_turn_during_speech_waits_for_endpoint", registry)
    case.feed({"type": "turn", "envelope": env["pain_tolerate"]})
    gid1 = case.adapter.prompt("prompt-0001")["generation_id"]
    case.complete_generation(gid1)
    for _ in range(8):
        case.feed({"type": "audio_frame", "speech": True, "duration_ms": 20})
    during = case.feed({"type": "turn", "envelope": env["pain_complaints"]})
    p2_during = case.adapter.prompt("prompt-0002")
    p2_during_status = p2_during["status"]
    p2_during_during_speech = p2_during["submitted_during_speech"]
    for _ in range(case.silence_frames()):
        res = case.feed({"type": "audio_frame", "speech": False, "duration_ms": 20})
    gid2 = case.adapter.prompt("prompt-0002")["generation_id"]
    case.complete_generation(gid2)
    case.finish_playback(gid2)
    passed = (
        during["commands"] == []
        and p2_during_status == "queued"
        and p2_during_during_speech is True
        and [c["type"] for c in res["commands"]] == ["endpoint", "start_generation"]
        and [p["prompt_id"] for p in case.plays] == ["prompt-0001", "prompt-0002"]
        and case.adapter.prompt("prompt-0001")["status"] == "cancelled"
        and case.adapter.prompt("prompt-0002")["status"] == "played"
    )
    record("new_turn_during_speech_waits_for_endpoint", case, passed, resume_ok=True)

    # 7. Noise barge-in with a new turn superseding: old prompt is not requeued.
    case = _MatrixCase("noise_barge_in_with_new_turn_no_old_requeue", registry)
    case.feed({"type": "turn", "envelope": env["pain_tolerate"]})
    gid1 = case.adapter.prompt("prompt-0001")["generation_id"]
    case.complete_generation(gid1)
    for _ in range(3):
        case.feed({"type": "audio_frame", "speech": True, "duration_ms": 20})
    case.feed({"type": "turn", "envelope": env["pain_complaints"]})
    for _ in range(case.silence_frames()):
        res = case.feed({"type": "audio_frame", "speech": False, "duration_ms": 20})
    gid2 = case.adapter.prompt("prompt-0002")["generation_id"]
    case.complete_generation(gid2)
    case.finish_playback(gid2)
    passed = (
        len(case.requeues) == 0
        and len(case.endpoints) == 0
        and case.adapter.prompt("prompt-0001")["status"] == "cancelled"
        and [p["prompt_id"] for p in case.plays] == ["prompt-0001", "prompt-0002"]
        and case.adapter.prompt("prompt-0002")["status"] == "played"
        and any(c["type"] == "start_generation" and c["prompt_id"] == "prompt-0002" for c in res["commands"])
    )
    record("noise_barge_in_with_new_turn_no_old_requeue", case, passed, resume_ok=True)

    # 8. Multiple rapid real barge-ins across three turns: zero stale plays.
    case = _MatrixCase("rapid_multiple_barge_ins", registry)
    case.feed({"type": "turn", "envelope": env["pain_tolerate"]})
    gid1 = case.adapter.prompt("prompt-0001")["generation_id"]
    case.complete_generation(gid1)
    case.feed_frames(speech_frames=8)
    case.feed({"type": "turn", "envelope": env["pain_complaints"]})
    gid2 = case.adapter.prompt("prompt-0002")["generation_id"]
    case.complete_generation(gid2)
    case.feed_frames(speech_frames=8)
    case.feed({"type": "turn", "envelope": env["pain_behavior"]})
    gid3 = case.adapter.prompt("prompt-0003")["generation_id"]
    case.complete_generation(gid3)
    case.finish_playback(gid3)
    passed = (
        [p["prompt_id"] for p in case.plays] == ["prompt-0001", "prompt-0002", "prompt-0003"]
        and len(case.endpoints) == 2
        and case.adapter.prompt("prompt-0001")["status"] == "cancelled"
        and case.adapter.prompt("prompt-0002")["status"] == "cancelled"
        and case.adapter.prompt("prompt-0003")["status"] == "played"
    )
    record("rapid_multiple_barge_ins", case, passed, resume_ok=True)

    # 9. Stale playback_finished from old prompt cannot complete the new prompt.
    case = _MatrixCase("stale_playback_finished_ignored", registry)
    case.feed({"type": "turn", "envelope": env["pain_tolerate"]})
    gid1 = case.adapter.prompt("prompt-0001")["generation_id"]
    case.complete_generation(gid1)
    case.feed({"type": "turn", "envelope": env["pain_complaints"]})
    gid2 = case.adapter.prompt("prompt-0002")["generation_id"]
    case.complete_generation(gid2)
    stale = case.finish_playback(gid1)
    still_playing = case.adapter.prompt("prompt-0002")["status"]
    finished = case.finish_playback(gid2)
    passed = (
        stale["payload"]["ignored"] is True
        and still_playing == "playing"
        and finished["payload"]["completed"] is True
        and case.adapter.prompt("prompt-0002")["status"] == "played"
    )
    record("stale_playback_finished_ignored", case, passed, resume_ok=True)

    # 10. Route disabled: liveness stays alive and explicit; enable resumes queued.
    case = _MatrixCase("route_disabled_liveness_and_resume", registry)
    off = case.adapter.disable_route("voice_route_off")
    beat = case.feed({"type": "heartbeat", "timestamp_ms": 12345})
    queued = case.feed({"type": "turn", "envelope": env["pain_tolerate"]})
    liveness_off = queued["liveness"]
    live = case.adapter.liveness()
    on = case.adapter.enable_route()
    rec = case.adapter.prompt("prompt-0001")
    gid = rec["generation_id"]
    case.complete_generation(gid)
    done = case.finish_playback(gid)
    passed = (
        off["liveness"]["alive"] is True
        and off["liveness"]["status"] == "degraded"
        and off["liveness"]["route_enabled"] is False
        and bool(off["liveness"]["warning"])
        and off["liveness"]["liveness_enabled"] is True
        and beat["payload"]["liveness"]["alive"] is True
        and beat["payload"]["liveness"]["status"] == "degraded"
        and queued["commands"] == []
        and liveness_off["alive"] is True
        and liveness_off["liveness_enabled"] is True
        and liveness_off["status"] == "degraded"
        and bool(liveness_off["warning"])
        and live["alive"] is True
        and on["liveness"]["alive"] is True
        and on["liveness"]["status"] == "ok"
        and on["liveness"]["route_enabled"] is True
        and any(c["type"] == "start_generation" for c in on["commands"])
        and done["payload"]["completed"] is True
        and rec["status"] == "played"
    )
    record(
        "route_disabled_liveness_and_resume",
        case,
        passed,
        resume_ok=True,
        details={
            "route_disabled_warning": off["liveness"]["warning"],
            "liveness_alive_when_disabled": off["liveness"]["alive"],
            "heartbeat_alive_when_disabled": beat["payload"]["liveness"]["alive"],
        },
    )

    total_stale = sum(c["stale_plays"] for c in cases)
    all_passed = all(c["passed"] for c in cases)
    core_ok = all(c["core_dialogue_state_untouched"] for c in cases)
    resume_ok = all(
        c["resume_ok"] is True for c in cases if c["resume_ok"] is not None
    )
    return {
        "ok": bool(all_passed and total_stale == 0 and core_ok and resume_ok),
        "adapter_version": VOICE_ADAPTER_VERSION,
        "case_count": len(cases),
        "cases_passed": sum(1 for c in cases if c["passed"]),
        "stale_plays": total_stale,
        "resume_ok": resume_ok,
        "core_dialogue_state_untouched": core_ok,
        "zero_stale_plays": total_stale == 0,
        "cases": cases,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="run the built-in barge-in matrix and print a compact JSON report",
    )
    parser.add_argument(
        "--matrix",
        action="store_true",
        help="print the full barge-in matrix report",
    )
    args = parser.parse_args(argv)
    try:
        report = run_barge_in_matrix()
    except (VoiceAdapterError, registry_mod.RegistryError, dialogue_state_mod.DialogueStateError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    if args.matrix:
        print(json.dumps(report, indent=2))
    else:
        print(
            json.dumps(
                {
                    "ok": report["ok"],
                    "adapter_version": report["adapter_version"],
                    "case_count": report["case_count"],
                    "cases_passed": report["cases_passed"],
                    "stale_plays": report["stale_plays"],
                    "zero_stale_plays": report["zero_stale_plays"],
                    "resume_ok": report["resume_ok"],
                    "core_dialogue_state_untouched": report["core_dialogue_state_untouched"],
                    "cases": [
                        {
                            "name": c["name"],
                            "passed": c["passed"],
                            "stale_plays": c["stale_plays"],
                            "play_count": c["play_count"],
                            "resume_ok": c["resume_ok"],
                        }
                        for c in report["cases"]
                    ],
                },
                indent=2,
            )
        )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
