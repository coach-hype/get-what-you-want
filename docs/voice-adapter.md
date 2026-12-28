# Voice endpointing and barge-in handling (COA-1410)

> **What this is:** the deterministic voice adapter in `voice_adapter.py` that speaks validated turn envelopes, computes each turn's silence wait from the SSOT, and handles barge-in, cancel, requeue, and liveness.
> **Why it exists:** a fixed pause cuts people off while they think, and stale playback or generation callbacks can start audio over the person or after a newer turn.
> **Benefits:** the wait fits the kind of turn, a shorter host wait is refused, stale audio never plays, and liveness stays explicit when the route is disabled.
> **How to use it:** create `VoiceAdapter()`, submit validated envelopes with `handle_event`, and read its commands; run `python3 voice_adapter.py --check` to verify the matrix.
> **One next step:** open `voice_adapter.py` at `endpoint_threshold_ms` to see the rule, or run `python3 -m unittest tests.test_open_question_hold -v`.

## Attribution

This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.

## What this is

`voice_adapter.py` is a deterministic, voice I/O adapter state
machine for the Get What You Want dialogue remediation build. It consumes the
canonical `turn_envelope` emitted by `flow_runner.py` / `dialogue_state.py`
and owns four voice concerns:

- **Endpointing** — accumulates speech and silence frames; an utterance
  endpoint is emitted only after at least `min_speech_ms` of speech followed by
  at least the turn's adaptive `endpoint_silence_ms` of silence. The wait comes
  from `endpointing` in the SSOT, and a host may only lengthen it.
- **Playback-finished handling** — a prompt reaches `played` only when a
  `playback_finished` event carries the exact `generation_id` of the currently
  playing generation. Stale or wrong-prompt completions are ignored.
- **Cancel and requeue** — speech onset immediately cancels playing audio and
  in-flight generation with a new epoch. A sub-threshold noise burst
  (`speech_ms < min_speech_ms`) is a false barge-in: the interrupted prompt is
  requeued with a fresh `generation_id` and resumes cleanly. Real speech leaves
  the interrupted prompt cancelled and only a newly submitted canonical turn
  may start after the endpoint. A newer turn supersedes older work (cancel the
  old token, requeue the newest prompt only). Explicit `cancel` events support
  `requeue: true|false`.
- **Barge-in generation handling** — every generation gets a unique
  `generation_id` and epoch. `generation_complete` for a cancelled, superseded,
  or wrong-epoch generation is dropped with no `play` command. A prompt that
  was cancelled by real speech can never be played again without a new turn.

## Adaptive wait from the SSOT

The turn-end silence wait is not fixed. It is read from `endpointing` in the
SSOT (`ssot/config.example.json`). For each turn the adapter starts at
`base_ms`: a `reflection` turn multiplies by `reflection_multiplier`, an
`assent` turn multiplies by `assent_multiplier`, capacity `LIGHT` or `MINIMUM`
multiplies by `low_capacity_multiplier`, and dysfluency adds
`dysfluency_extension_ms`. Capacity `REST` returns `max_ms`. The result is
rounded and clamped between `min_ms` and `max_ms`.

When a turn event carries no `turn_type`, the adapter selects one from
`turn_type_by_phase` for the registry phase that holds `next_action.key`, and an
action with no question uses `check_in`. The chosen `turn_type` and
`endpoint_silence_ms` appear in the prompt record and the returned payload.

A host may pass `endpoint_silence_ms` to lengthen the wait. A value shorter than
the check-in threshold is refused with `VoiceAdapterError` saying a shorter wait
would cut the person off.

## Core dialogue state is read-only

The adapter never mutates or persists core dialogue state. On `turn` events it
validates the envelope with `dialogue_state.validate_turn_envelope`, deep-copies
it, and records only a SHA-256 of the envelope and its `dialogue_state`. It
never edits `turn_envelope`, `dialogue_state`, or answers files, and it does
not write any files.

Prompt text preserves exact wording: `ask`/`log` actions speak the exact
registry `question` string unchanged; close actions speak the envelope
`next_action.message`. Question hashes match
`dialogue_state.question_sha256(registry, key)`.

The prompt record and the `start_generation` and `play` commands carry two
separate fields from the SSOT: `provenance` (the envelope's mark, read from
`wording.provenance`) and `spoken_lead_in` (read from
`wording.spoken_lead_in` when `next_action.type` is `ask` or `log`, else
`null`). A host speaks the lead-in and then the exact `text`. The lead-in is
never joined to `text`, and `text` and `text_sha256` stay byte-exact to the
envelope prompt.

## Echo check

Text hosts call `check_spoken_echo(envelope, spoken_text)` and speak only the
returned `text`. A mismatch comes back repaired to the envelope's exact text
with `repaired: true` and a `mismatch` record; drifted text is never returned.

## Events and commands

`adapter.handle_event(event)` returns
`{"ok", "event_index", "event_type", "commands", "payload", "liveness", "state"}`.

Input events:

| Event | Fields | Effect |
|---|---|---|
| `turn` | `envelope` (validated turn envelope), optional `spoken_text`, `turn_type`, `capacity_mode`, `dysfluency` | Supersedes older active work; sets this turn's adaptive silence wait; starts generation when route enabled and user not speaking, otherwise queues until endpoint. |
| `generation_complete` | `generation_id`, optional `audio_id`, `prompt_id`, `spoken_text` | Plays only the current active generation; stale tokens are dropped. |
| `playback_finished` | `generation_id`, optional `prompt_id` | Marks the current playing prompt played; stale tokens are ignored. |
| `audio_frame` | `speech` (bool), `duration_ms` | Endpointing frame; speech onset triggers barge-in, silence threshold triggers endpoint or noise requeue. |
| `speech_start` / `speech_stop` | optional `duration_ms` / `silence_ms` | Convenience aliases for one speech or silence frame (defaults `min_speech_ms` / `endpoint_silence_ms`). |
| `cancel` | `reason`, optional `requeue` | Cancels current playback/generation; optionally requeues with a fresh generation token. |
| `set_route` | `enabled`, optional `reason` | Enables/disables the voice route; route disable never disables liveness. |
| `heartbeat` | optional `timestamp_ms` | Updates liveness heartbeat even when the route is disabled. |

Output commands:

| Command | Meaning |
|---|---|
| `start_generation` | Generate audio for `prompt_id` / `generation_id` / `epoch` with exact `text`; carries `provenance`, `spoken_lead_in`, `repaired`, and `mismatch`. |
| `play` | Play the exact `generation_id` audio; carries `provenance`, `spoken_lead_in`, `text`, `text_sha256`, `repaired`, and `mismatch`. |
| `cancel_playback` | Stop the named `prompt_id` / `generation_id` playback. |
| `cancel_generation` | Drop the named in-flight generation so its late result cannot play. |
| `requeue` | Requeue the named prompt with a fresh generation token. |
| `endpoint` | Real user utterance endpoint (`utterance_id`, `speech_ms`, `endpoint_silence_ms`, `cancelled_prompt_id`). |
| `route_disabled` / `route_enabled` | Explicit route transition notice with liveness state. |

Prompt lifecycle: `queued` -> `generating` -> `playing` -> `played`, or
`cancelled` (with `cancelled_reason` such as `barge_in`, `superseded`,
`route_disabled`, or a caller-supplied cancel reason). A re-queued prompt goes
back to `queued` -> `generating` with a new generation id.

## Liveness when the route is disabled

Disabling the adapter route (constructor `route_enabled=False` or
`set_route(enabled=False)`) stops and blocks prompt playback, cancels any
playing/generating prompt, and emits a `route_disabled` command. It never
silently disables liveness:

- `liveness()["alive"]` stays `true`;
- `liveness()["liveness_enabled"]` stays `true`;
- `liveness()["status"]` becomes `"degraded"` (otherwise `"ok"`);
- `liveness()["route_state"]` is `"disabled"`;
- `liveness()["route_disabled_reason"]` and `liveness()["warning"]` are
  non-empty, naming the reason and that liveness remains active;
- `heartbeat` events continue to update and return the live report.

A turn submitted while the route is disabled stays queued without any
`start_generation`/`play` command; `set_route(enabled=True)` clears the warning
and starts the queued canonical prompt.

## Stale-play definition and matrix

A **stale play** is a `play` command for a prompt that was cancelled by real
user speech, or whose `generation_id`/`epoch` is not the prompt's current
active generation, or a prompt played again after a real speech endpoint
without a new canonical turn. `voice_adapter.py --check` runs ten synthetic
cases and reports `stale_plays` and per-case `resume_ok`:

1. `normal_playback_finishes`
2. `barge_in_during_playback`
3. `barge_in_during_generation`
4. `short_noise_requeues_and_resumes`
5. `new_turn_supersedes_playing`
6. `new_turn_during_speech_waits_for_endpoint`
7. `noise_barge_in_with_new_turn_no_old_requeue`
8. `rapid_multiple_barge_ins`
9. `stale_playback_finished_ignored`
10. `route_disabled_liveness_and_resume`

Every case also verifies the submitted core dialogue state is byte-identical
after all events.

## Verification

```bash
python3 voice_adapter.py --check
python3 voice_adapter.py --matrix
python3 -m unittest tests.test_voice_adapter -v
bash scripts/check-voice-adapter.sh   # full COA-1410 acceptance checks
```

Worker isolation applies: tests use fresh synthetic temporary answers
directories under a fake HOME and never read live answers.
