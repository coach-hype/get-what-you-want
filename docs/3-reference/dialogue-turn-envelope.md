# Dialogue state and turn envelope

**What this is:** the shape of the small packet the runner hands to the assistant on each turn.
**Why it exists:** the assistant forgets, so each turn carries the place in the day and the one next action.
**Benefits:** the exact question is always there, and nothing has to be remembered.
**How to use it:** read `turn_envelope.next_action` in any runner output and say only that.
**One next step:** run `python3 flow_runner.py --date DATE --next` in a test folder and look at the packet.

## What this is

`flow/dialogue_state.py` is the machine-readable dialogue state snapshot and turn
envelope composer for the Get What You Want dialogue remediation build. Every
JSON output from `flow_runner.py` (`--next`, `--status`, `--log`, `--partial`,
`--skip`, `--nudge`) keeps all of its existing fields and adds two fields:

- `dialogue_state` — the position derived from the append-only answers file
  and `ssot/registry.json` (never stored separately): date, timezone, registry
  version, completed/total/remaining counts, per-phase progress, completed and
  remaining keys, current question, warnings, and slot progress.
- `turn_envelope` — one outcome wrapper with exactly:
  - `acknowledgement` — `code` and `message` (plus subject details such as
    `question_id`, `question_key`, `slot`, `late`) confirming what happened.
  - `progress` — counts derived from the registry (`completed_questions`,
    `total_questions`, `remaining_questions`, `answered_questions`,
    `skipped_questions`, `percent_complete`, `day_complete`) plus current
    question identifiers and slot progress when relevant.
  - `next_action` — **exactly one** action object: `ask`, `log`,
    `phase_complete`, `complete`, `crisis`, or `paused`.
  - `provenance` — the framework mark from `wording.provenance` in the SSOT
    (`framework`), emitted on every runner envelope. `validate_turn_envelope`
    requires it and refuses any other value with `unknown provenance ...`.
    State written before this field existed is marked on read by
    `flow/reply_obligations.py`; the stored files are not rewritten just to add it.

The envelope also carries the same `dialogue_state` object, so consumers can
read turn data through dialogue state without reparsing answers files. Existing
runner fields (`next_key`, `next_question`, `logged`, `file_sha256`,
`answer_sha256`, `slot_progress`, `next_in_phase`, `warnings`,
etc.) remain present and unchanged during transition. Only `--partial` emits
`next_step`.

## Turn outcomes

| Runner mode | `turn` | `outcome` | `next_action.type` |
|---|---|---|---|
| `--next` | `next` | `question_ready` | `ask` (exact registry question + slot progress) |
| `--next` (day done) | `next` | `day_complete` | `complete` |
| `--next --phase` (phase done, day open) | `next` | `phase_complete` | `phase_complete` |
| `--status` | `status` | `status_reported` | `ask` or `complete` |
| `--log` | `log` | `answer_logged` | `ask` next question or `complete` |
| `--partial` (slots incomplete) | `partial` | `partial_logged` | `ask` remaining slots on the same exact question |
| `--partial` (slots complete) | `partial` | `partial_logged` | `log` the same question (`--log KEY to complete`) |
| `--skip` | `skip` | `question_skipped` | `ask` next question or `complete` |
| `--nudge` first time | `nudge` | `nudge_sent` | `ask` the current exact question |
| `--nudge` repeated | `nudge` | `nudge_already_sent` | `ask` the current exact question |
| `--nudge` day done | `nudge` | `day_complete` | `complete` |
| `--due` with a check-in open | `nudge` | `nudge_sent` or `nudge_already_sent` | `ask` the question for this time of day |
| `--due` at a quiet time | `due` | `nothing_due` | `phase_complete` |
| `--next`, `--nudge` or `--due` while paused | the mode | `paused` | `paused` (no question, no nudge, no reply obligation; `--say` returns `kind: paused`, `say: null` and a `next` resume command) |
| `--log`, `--partial` or `--skip` while paused | the mode | the same honest outcome as unpaused | `paused` (the answer is still saved and the receipt is in `saved`, and no next question follows) |
| any mode after a crisis phrase | the mode | `crisis_help` | `crisis` (the help text is the only thing to say) |

A crisis hold is checked before a pause. `--status` keeps working and shows the
pause in its full output; `--proof` and `--arrived` are unchanged.

Refusals keep their existing single-line `REFUSED: ... Fix: ...` exit-1
format and are not turn envelopes.

## Exact question wording against the registry

The composer never invents or paraphrases wording. It builds question actions
from `ssot/registry.json` and calls `verify_exact_question(key, text, registry)`,
which compares emitted `question` strings byte-for-byte against the canonical
registry wording. A mismatch (or unknown key/id mismatch) raises
`DialogueStateError` fail-closed. `flow/dialogue_state.py --check` prints the
30-question wording-binding report (ids, phases, SHA-256 of each exact
question), and `tests/test_dialogue_turn.py` walks all 30 questions through
runner skip turns and compares every emitted question string with the
registry, plus log, partial, slot-log, nudge, status, phase-complete, and
day-complete outcomes.

## Verification

```bash
python3 flow/dialogue_state.py --check
python3 -m unittest tests.test_dialogue_turn -v
bash scripts/check-dialogue-envelope.sh   # full COA-1408 acceptance checks
```

`scripts/check-dialogue-envelope.sh` verifies exact registry wording bindings,
all turn outcomes carry acknowledgement + progress + one next action, all 30
questions emit exact registry wording, and the existing repository acceptance
checks (including baseline snapshot, worker isolation, and the setup mirror)
still pass. Worker isolation applies: all tests use fresh synthetic temporary
answers directories and never read live answers.
