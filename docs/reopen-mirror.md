# Reopen path and effective-answer mirror (COA-1415)

> **What this is:** the reopen path plus effective-answer mirror integration across `repair_amend.py`, `flow_runner.py`, `meta_router.py`, and `space_mirror.py`. A reopen is an append-only record that puts a closed question back in open position; the mirror replays original answers plus amendments into one effective answer and hash.
> **Why it exists:** a correction that would drop a required slot below minimum must not silently close a multi-part answer early, and the Space mirror must show the effective answer rather than stale original words.
> **Benefits:** reopen refusal and success are deterministic, position integrity holds across runner/meta/repair/mirror surfaces, and the mirror effective hash always matches the effective answer state while the mirror stays non-authoritative.
> **How to use it:** run `repair_amend.py reopen --key KEY --reason TEXT --actor NAME` before an amendment that drops required slots. Run `space_mirror.py --answers-file PATH` to inspect effective mirror payloads and hashes.
> **Next step:** run `bash scripts/check-reopen-mirror.sh` from the repo root and confirm it exits 0.

## Attribution

This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.

## Reopen rules

- Reopen requires an existing logged or skipped record for a canonical key, a non-empty reason, and an actor. Unknown keys, absent answers, duplicate reopens, and missing reasons refuse with one fix and write nothing.
- A reopen appends `#### reopen <id> <key> — <json meta>` to the answers file. Original bytes remain a prefix. The latest reopen after the latest log/skip makes the question open again; `flow_runner.py --next` asks its exact registry wording, and `repair_amend.py effective` reports it in `position.open_keys`.
- Re-logging the reopened question appends a new verbatim block; the new block becomes the effective answer and the earlier record stays intact. An amendment that targeted a superseded earlier block stays in history but no longer changes the newer effective answer.
- A whole-answer amendment on a multi-part question that drops any slot below its minimum refuses unless the question is already reopened. After reopen it is accepted, remains open, and reports the exact missing part (`slot_progress.remaining_text`).

## Mirror effective hash

- `space_mirror.build_mirror_plan` replays each logged answer through `repair_amend` effective replay, so `answer`, `effective_answer_sha256`, `answer_sha256`, `original_answer_sha256`, and `amendment_ids` describe the effective answer, not stale original words.
- `effective_answer_state_sha256` in the plan and mirror receipt equals `repair_amend.py effective` `effective_answer_state_sha256` for the same date/answers file.
- `mirror_effective_hash_matches_state` is true only when every mirrored item hash matches the effective answer state. Planning and mirroring remain read-only: `authoritative: false`, `advances_flow_position: false`, `writes_answers_file: false`.

## Known limits

- Reopen opens a question at its ordered place; the host must ask it again and refill missing parts verbatim.
- A reopened multi-part question reports remaining parts from the effective answer text's `[slot]` sections; answers logged as free text without slot sections report all slots missing.
- Alias/legacy rows keep read-only normalization; new writes and amendments use canonical keys only.
- The mirror may still lag; a mismatch or failure never changes local position or blocks logging.
