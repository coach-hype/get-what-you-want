# Meta-talk and control router (COA-1414)

> **What this is:** an allowlisted deterministic router in `meta_router.py` that separates process talk from answers before logging. It recognizes status, repeat, skip, pause/resume, change, why/attribution, help, and design talk.
> **Why it exists:** process questions and design discussion can otherwise be logged as answers, fill a slot, or trigger an unapproved build.
> **Benefits:** meta talk is annotated and retained verbatim in an append-only journal without filling answer slots; routing leaves the current question and its slots unchanged; position stays unchanged unless an explicit control command is executed through the runner; design talk pauses the flow and records that no build is authorized.
> **How to use it:** route each utterance with `meta_router.py route --utterance-file FILE`. If the result intent is `answer`, pass the same verbatim words to `flow_runner.py`.
> **One next step:** run `bash scripts/check-meta-router.sh` from the repo root and confirm it exits 0.

## Attribution

This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.

## Allowlist

- Routing any utterance leaves the current question, its slot progress, and its remaining text unchanged. Metadata and control records are kept outside the answers file.
- `answer`: no meta/control/design pattern matched; route to the runner as a normal verbatim answer candidate.
- `meta`: process questions, explain, attribution, help, skip discussion. Annotated and retained; no answer slot filled.
- `control`: `status`, `repeat`, `skip`, `pause`, `resume`, `change`. Routing alone never moves position. Only `route --execute` for an explicit command calls the runner, and only for the current exact question. `change` never rewrites history; it points to `repair_amend.py amend` or the reopen path.
- `design_talk`: pauses the flow, returns no prompt command and `build_authorized: false`. Resume clears the pause with the place unchanged.
- Pause responses and design-pause responses read `wording.place_unchanged` from the SSOT and say that no answer was logged and the place is unchanged. They never claim an answer was logged or the place was saved.
- Low confidence from an optional classifier, or a label outside the allowlist, returns one clarifying question instead of guessing.

## Commands

```bash
python3 meta_router.py --answers-dir DIR --date YYYY-MM-DD route \
  --utterance-file FILE [--execute] [--key KEY] [--classifier-label answer|meta|control|design_talk --confidence FLOAT]
python3 meta_router.py --answers-dir DIR --date YYYY-MM-DD status
python3 meta_router.py --answers-dir DIR --date YYYY-MM-DD records
```

Meta records live in `<answers_dir>/.reply-obligations/meta-DATE.jsonl` (append-only; verbatim utterance text, intent, position before/after, no answer written). Pause state lives in `router-DATE.json` in the same state directory. Neither is an answer or position authority.

## Known limits

- The router is deterministic and only knows its allowlist; unmatched text is treated as an answer candidate, so the host must pass only final utterances or control text here before logging.
- The host must call `route` before `flow_runner.py` logging; this module does not intercept runner calls by itself.
- Design pause is held in router state for the host to honour; a separate scheduled host must check `status` before prompting.
- `change` does not rewrite an answer; it routes to the append-only amendment path or reopen path.
