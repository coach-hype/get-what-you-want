# Playback confirmation and channel fallback (COA-1411)

> **What this is:** the rule, and the code in `playback_confirmation.py`, that a reply counts as satisfied only when there is proof the person received it.
> **Why it exists:** a prompt can be cut off, a speaker can be dead, and a text can fail to send. Without proof, those look finished and the person is left in silence after a save.
> **Benefits:** an interrupted turn is never lost, a restart brings back the same turn, and a satisfied turn is not repeated.
> **How to use it:** record turns with `flow_runner.py`, then drive them with `TurnDelivery` (voice) or the `owed` and `confirm` commands (text).
> **Next step:** run `bash scripts/check-playback-confirmation.sh` from the repo root and confirm it exits 0.

## Attribution

This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.

## Delivered is not satisfied

`reply_obligations.py` marks a reply `delivered` when it reaches the durable outbox. That is a handoff. This module adds the separate state that matters to the person:

| State | Meaning |
|---|---|
| owed | The current reply for the date, with no proof of receipt yet. |
| satisfied | Proof of receipt is recorded in `confirmations.json`. It never goes back to owed. |
| replaced | A newer turn exists. It carries the current position, so the older turn is no longer owed. It is not marked satisfied. |

- A refusal never replaces an owed question. Both stay owed and the refusal goes first. A later turn answers the refusal.
- A saved answer whose reply was not recorded, or only partly recorded, such as after a crash, is recovered before anything is reported. It is owed, never satisfied.
- A voice prompt that is held, queued, or waiting to replay is cancelled once its turn is satisfied or replaced.

## What counts as proof

| Channel | Proof |
|---|---|
| voice | `playback_finished` for the exact `generation_id` that is playing, matching the exact text. |
| fallback | A receipt with `confirmed: true`, a non-empty `message_id`, and the `text_sha256` of the exact text sent. |

These leave the turn owed: outbox delivery, generation, playback start, a cancel, an interruption, a voice failure, a send that raises, and a send with a missing or wrong receipt.

## Voice hosts

```python
from playback_confirmation import TurnDelivery
delivery = TurnDelivery(store, date="2026-12-27", fallback=send_text)
result = delivery.present()          # carry out result["commands"]
result = delivery.handle_event(event)  # pass every voice event here
result = delivery.resume()           # after an interruption with no new turn
```

- Every result lists `ok`, `problem`, `commands`, `confirmed`, `fallback`, `owed_obligation_ids`, and `satisfied`.
- If the saved state cannot be read or written, `ok` is false, `problem` says why with one fix, and nothing is reported as satisfied. Voice commands still come back, so speech can always stop the audio.
- Two extra events are accepted: `generation_failed` and `playback_failed`, each with a `generation_id` and optional `reason`. They cancel that audio and try the fallback.
- Turning the voice route off tries the fallback at once. Turning it back on brings back a turn that is still owed.
- Real speech does not replay the question by itself, because the speech may be the answer. Call `resume()` when no new turn came.
- Each `TurnDelivery` adds its own generation id prefix, even to an adapter you pass in, so a late callback from an earlier process cannot confirm a new prompt.

## Text hosts

```bash
python3 playback_confirmation.py --answers-dir DIR --date DATE owed
python3 playback_confirmation.py --answers-dir DIR --date DATE confirm \
  --obligation-id ID --channel text --message-id ID --text-sha256 SHA
```

`owed` prints the exact text to send. `confirm` refuses other text, a missing message id, and the voice channel.

## Known limits

- A receipt proves the channel accepted the message or the audio finished. It cannot prove the person was listening.
- The voice adapter speaks turn envelopes only. A refusal goes to the fallback channel. With no fallback the refusal stays owed.
- With the voice route off and no working fallback, `present()` says `waiting_for_channel` and the turn stays owed.
- A fallback that sends but returns no receipt may be sent again. Channels should drop repeats using `idempotency_key`.
- Turns saved by an older version within the same second can come back in the wrong order once. The next accepted command corrects it.
- Nothing here runs on a timer. Repeated attempts and silence handling belong to COA-1412.
