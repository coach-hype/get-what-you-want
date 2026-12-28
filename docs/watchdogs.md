# Delivery and response watchdogs (COA-1412)

> **What this is:** two timers, in `watchdog.py`, that repeat a question when it does not arrive or gets no answer.
> **Why it exists:** a missed prompt or a long silence used to end the conversation with nothing on either side.
> **Benefits:** silence is followed by a prompt or a clear stop, a restart keeps every timer, and nobody is prompted without end.
> **How to use it:** a voice host drives a `Watchdog` and calls `tick()` every few seconds. A text host runs the `tick` command on a schedule.
> **Next step:** run `bash scripts/check-watchdogs.sh` from the repo root and confirm it exits 0.

## Attribution

This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.

## The two timers

| Timer | Runs when | Default wait | Default retries | After the last retry |
|---|---|---|---|---|
| delivery | There is no proof the turn arrived. | 60 seconds | 3 | Escalate: say the message could not be confirmed. |
| response | The turn arrived and an answer is expected. | 300 seconds | 3 | Pause: say the place is unchanged. |

- A retry repeats the exact question. It never changes the wording, the place, or an answer.
- With voice on and a fallback channel set, a delivery retry tries the fallback first.
- The question comes first. A refusal that no channel can carry stays owed, but it never stops the question being asked.
- A finished phase or day needs no answer, so no timer runs.

## What holds or restarts a timer

| Event | Effect |
|---|---|
| The person is speaking | Nothing is prompted over them. The wait restarts when they finish. |
| Short noise | The response wait keeps running. If the noise cut off a prompt, it plays again and the delivery wait starts over. |
| A refused command | The refusal is answered, even during a pause or escalation, by `present()` at once or by a later `tick`. A pause stays on. |
| The person asks to pause | Both timers stop, audio stops, and a route change starts nothing. |
| The person resumes | The question is asked at once, with fresh limits. |
| A new turn, such as a saved answer | Fresh timers and limits. This also ends a pause. |
| The voice route comes back | Fresh delivery retries. This also ends an escalation. |

Speech with no answer restarts the wait but does not add retries, so background talk cannot make the prompts endless.

## Voice hosts

```python
from watchdog import Watchdog
dog = Watchdog(store, date="2026-12-27", delivery=turn_delivery)
dog.present()             # after every save or --next
dog.handle_event(event)   # every voice event
dog.tick()                # every few seconds
dog.pause(); dog.resume() # when the person asks
```

Carry out `commands` from every result. When a result has a `notice`, speak or show its exact `text`, then call `confirm_notice(notice_id, evidence_id, text_sha256)`. `send` lists refusals no channel has carried yet; speak or show those too. The voice adapter speaks turns only, so it does not speak notices or refusals. With a fallback channel set, the watchdog sends both there itself. An unconfirmed notice comes back after each delivery wait, up to the delivery retry limit. If the fallback channel fails with an error, the watchdog keeps trying the notice, and any refusal owed during a stop, more and more slowly. Tries are at most an hour apart by default, so a long outage still ends with the message. A channel that answers without usable proof uses up a retry. `status` shows it until it is confirmed.

## Text hosts

```bash
python3 watchdog.py --answers-dir DIR --date DATE tick
```

Send each text in `send`, then confirm it with `playback_confirmation.py confirm`. Send a `notice` the same way, then confirm it with `watchdog.py confirm-notice --notice-id ID --message-id ID --text-sha256 SHA`. The other commands are `status`, `pause`, and `resume`. `--delivery-wait`, `--delivery-retries`, `--response-wait`, and `--response-retries` change the limits.

## The operations journal

Timers are rebuilt on every call from `<answers_dir>/.reply-obligations/operations-DATE.jsonl` and the saved confirmations. The journal is append-only and holds ids, event names, and times. It never holds question or answer text. Each action is recorded before it is taken, so a crash still counts it. A line cut off by a crash is dropped. If the journal cannot be used, the watchdog reports the problem and starts no prompt, because it could not count its attempts or see a pause. A prompt already handed to the voice adapter can still play. Moving a damaged journal aside gives fresh limits and ends a pause.

## Known limits

- Nothing in this repository runs `tick` by itself. The host or a schedule must call it.
- A microphone that reports speech forever holds both timers for as long as it does.
- A pause lasts until the person resumes or a new turn is recorded. Any runner command that records a turn, including a scheduled `--nudge` or `--next`, ends it.
