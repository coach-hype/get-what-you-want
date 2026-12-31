# Space data contract

**What this is:** the list of tables, actions and keys that the companion Space uses.
**Why it exists:** the Space and the runner have to agree on names, or answers land in the wrong place.
**Benefits:** you can build or check a Space without seeing the first one.
**How to use it:** look up a table or key here before you change the Space or its mirror.
**One next step:** run `python3 flow/space_mirror.py --check` and see zero drift.

Extracted 2026-12-24 (ET) from the live Space source at
`~/workspace/ts-spaces/fix-your-life-in-1-day/` (live version marker: `v20`).
No Space edits were made. Source files read: `server/src/schema.ts`,
`server/src/actions.ts`, `client/src/api.ts`, `client/src/data.ts`,
`client/src/analysis.ts`, `client/src/App.tsx`, `drizzle/0002_answers_table.sql`,
`drizzle/0003_remap_legacy_answer_keys.sql`.

<!-- fill Attribution (keep everywhere): adapted from **Dan Koe**, "{{launch.article_title}}" (letter: {{launch.letter_url}} ; X: {{launch.x_post_url}}), via **Ariana Pineda's** Instagram breakdown ({{launch.breakdown_url}}). Question wording is an adaptation, not Dan Koe verbatim. -->
Attribution (keep everywhere): adapted from **Dan Koe**, "How to fix your entire life in 1 day" (letter: https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1 ; X: https://x.com/thedankoe/status/2010751592346030461), via **Ariana Pineda's** Instagram breakdown (https://www.instagram.com/share/BAgcXOvWs7). Question wording is an adaptation, not Dan Koe verbatim.
<!-- /fill -->

## 1. Storage model

One table, `answers`, and nothing else. All analysis (word cloud, themes, charts)
is computed deterministically in the client from these rows; the server stores
answers only. One row per answered question per day; re-answering the same
question on the same date updates the row in place.

### `answers` table (Drizzle schema, `server/src/schema.ts`)

| Column | Type | Notes |
|---|---|---|
| `id` | integer PK, autoincrement | Row identity; preserved across in-place updates. |
| `entry_date` | text, not null | User-local calendar date, `YYYY-MM-DD`, chosen in the UI. |
| `section` | text enum `morning \| daytime \| evening`, not null | Must match the question key's phase (enforced in `saveAnswer`). |
| `question_key` | text, not null | One of the 27 canonical keys below (enforced in `saveAnswer`). |
| `answer` | text, not null | The answer text, trimmed on save; max 4000 chars (request validation). |
| `updated_at` | integer `timestamp_ms`, not null, default `new Date()` | Set on insert and on every in-place update. Serialized to ISO string in responses. |

Unique index: `answers_date_question_unique` on `(entry_date, question_key)` —
this is the upsert conflict target. There is no user/owner column (single-user
Space), no soft-delete column, and no separate metadata table.

Migrations: `0001_initial.sql` created scaffold `entries`/`entry_details` tables;
`0002_answers_table.sql` dropped them and created `answers` + the unique index;
`0003_remap_legacy_answer_keys.sql` remapped legacy question keys to canonical
ones (only where no canonical row already existed for that date) and repaired
`section` values to match each key's phase.

## 2. Actions (server contract, `server/src/actions.ts`)

Typed RPC via `@hatch/space-sdk`: client `api = createActionClient<typeof Actions>()`
(`client/src/api.ts`) POSTs `{action, args}` to `./actions`. Types flow from the
server file; no codegen. Action names are camelCase: `listAnswers`, `saveAnswer`,
`deleteDay` (there are no `listanswers`/`saveanswer`/`deleteday` spellings).

### `listAnswers`

- Request: `{ limit?: number }` — integer, positive, max 10000, default 5000.
  The app calls `api.listAnswers({ limit: 5000 })` once and derives everything
  client-side.
- Response: `{ answers: AnswerRow[] }` where
  `AnswerRow = { id: number, entryDate: string, section: "morning"|"daytime"|"evening", questionKey: string, answer: string, updatedAt: string /* ISO */ }`.
- Ordering: `entryDate` ascending, then `id` ascending (oldest first).
- No date/key filtering server-side; filtering is client-side.

### `saveAnswer`

- Request: `{ entryDate: string /* YYYY-MM-DD */, section: "morning"|"daytime"|"evening", questionKey: CanonicalKey, answer: string /* max 4000 */ }`.
- Response: `{ ok: true, cleared: boolean }`.
- Validation, fail-loud by design:
  - `entryDate` must match `/^\d{4}-\d{2}-\d{2}$/`.
  - `questionKey` must be one of the 27 canonical keys (zod enum built from
    `QUESTION_SECTIONS`). Invented keys are rejected so answers never save
    invisibly (the 2026-12-18 failure: legacy keys saved fine but never
    displayed or counted).
  - `section` must equal the key's canonical phase, else the action throws an
    error naming the correct section.
- Semantics: `answer` is trimmed. Empty-after-trim **deletes** the row for
  `(entryDate, questionKey)` and returns `{ ok: true, cleared: true }`.
  Non-empty upserts on the `(entry_date, question_key)` unique index
  (`onConflictDoUpdate`: sets `answer`, `section`, `updatedAt = now`) and
  returns `{ ok: true, cleared: false }`. The row `id` survives updates.
- Side effect: `ctx.invalidateQueries()` after either branch.
- Client behavior (`AnswerField` in `App.tsx`): draft state per field, commits
  on blur or via an explicit "Save answer" button when dirty; on success the
  `["answers"]` query is invalidated; on error the text stays in the box with a
  retry message. Field DOM id: `q-{date}-{questionKey}`.

### `deleteDay`

- Request: `{ entryDate: string /* YYYY-MM-DD */ }`.
- Response: `{ ok: true }`.
- Semantics: deletes every row for that date; `ctx.invalidateQueries()`.
  Used by the History section in Patterns behind a confirm step. No undo.

## 3. Canonical keys (27) and the 27-vs-30 reconciliation

The Space form holds **27 questions**: morning 13 + daytime 6 + evening 8.
The full chat flow is **30**: morning 13 + daytime 6 + night-before 4 + evening 7.
Reconciliation (stated on the Today surface): the 4 night-before questions live
in chat / the answers file, not this form; the Space keeps **one extra evening
question**, `eve_constraints`, that the chat evening seven does not include.
27 = 30 − 4 (night-before, chat-only) + 1 (`eve_constraints`, Space-only).

### Morning — psychological excavation (13, section `morning`)

| # | Key | Group | Tone |
|---|---|---|---|
| 1 | `pain_tolerate` | The pain | pain |
| 2 | `pain_complaints` | The pain | pain |
| 3 | `pain_behavior` | The pain | pain |
| 4 | `pain_truth` | The pain | pain |
| 5 | `anti_5y` | The anti-vision | pain |
| 6 | `anti_10y` | The anti-vision | pain |
| 7 | `anti_end` | The anti-vision | pain |
| 8 | `anti_person` | The anti-vision | pain |
| 9 | `anti_identity` | The anti-vision | pain |
| 10 | `anti_embarrassing` | The anti-vision | pain |
| 11 | `anti_protecting` | The anti-vision | pain |
| 12 | `vision_tuesday` | The vision | vision |
| 13 | `vision_week` | The vision | vision |

### Daytime — interrupt autopilot (6, section `daytime`, tone `daytime`)

| Time | Key |
|---|---|
| 11:00 a.m. | `day_1100` |
| 1:30 p.m. | `day_1330` |
| 3:15 p.m. | `day_1515` |
| 5:00 p.m. | `day_1700` |
| 7:30 p.m. | `day_1930` |
| 9:00 p.m. | `day_2100` |

### Evening — synthesize (8, section `evening`)

| Key | Group | Tone |
|---|---|---|
| `eve_stuck` | Synthesize | evening |
| `eve_enemy` | Synthesize | evening |
| `eve_anti_sentence` | Synthesize | pain |
| `eve_vision_sentence` | Synthesize | vision |
| `eve_lens_year` | The lenses | evening |
| `eve_lens_month` | The lenses | evening |
| `eve_lens_daily` | The lenses | vision |
| `eve_constraints` | The lenses | evening |

`eve_constraints` prompt: "Constraints: what are you not willing to sacrifice to
achieve the vision?" It is a first-class canonical key: accepted by `saveAnswer`,
counted in the 27, and included in the `lenses` word-cloud category
(`eve_lens_year`, `eve_lens_month`, `eve_lens_daily`, `eve_constraints`).

Exact prompt/hint/rows for every key live in `QUESTIONS` in `client/src/data.ts`
(copied into this extract as `data.ts`). The key→section map must stay in sync
between `QUESTION_SECTIONS` (`server/src/actions.ts`) and `QUESTIONS`/`QuestionKey`
(`client/src/data.ts`); both files say so in comments.

## 4. Legacy keys (read-side safety net)

`analysis.ts` `LEGACY_KEY_ALIASES` + `normalizeAnswers()` remap pre-canonical keys
for display/counting (stored text never altered; if a day holds both a legacy and
a canonical row for the same question, the canonical row wins on screen, both stay
stored). Aliases: `q1_dissatisfaction→pain_tolerate`, `q2_complaints→pain_complaints`,
`complaints→pain_complaints`, `q3_behavior_conclusion→pain_behavior`,
`q4_truth→pain_truth`, `who_living→anti_person`, `identity_give_up→anti_identity`,
`embarrassing_reason→anti_embarrassing`, `self_protection→anti_protecting`,
`vision_believe→vision_week`, `avoiding_1100→day_1100`, `filmed→day_1330`,
`toward_1515→day_1515`, `pretending_1700→day_1700`, `pretending→day_1700`,
`identity_protection→day_1930`, `alive_dead→day_2100`. Migration `0003` already
remapped stored rows the same way; the alias map is belt-and-suspenders.
`normalizeAnswers` also forces `section` from the canonical key and sorts by
`(entryDate, id)`. The app runs every `listAnswers` result through it.

## 5. Client-side derived data (no extra storage)

Everything below is computed from `listAnswers` rows in `client/src/analysis.ts`
(copied verbatim into this extract) — see SPACE-SPEC-draft.md §Patterns for
definitions. Nothing derived is persisted; there is no cache table, no settings
row, and UI state (tab, date, open phase, cloud category, color mode, echo
toggle, selected word) is in-memory React state only.

## 6. Data preservation note

Parent-supplied state at extract time: 110 answers, latest row ID 118 — preserve.
This extract did **not** verify that count against the database: the Space's own
`AGENTS.md` forbids running sqlite/scripts against `app.db`, and no artifact
data-read tool was available to this subagent (only `artifact.restore` was
loaded). Treat 110 / ID 118 as parent-provided, unverified here. Any rebuild or
migration must preserve existing rows and IDs; the upsert-in-place semantics
above are what keep IDs stable.

## 7. Space mirror contract (COA-1407)

`flow/space_mirror.py` derives the Space mirror contract from `ssot/registry.json` and
checks key drift against `space-src/data.ts` and `space-src/analysis.ts`.
Canonical keys are read from the registry (30); the Space page uses 27 fields
(26 shared registry page keys + Space-only `eve_constraints`), the 4
night-before keys are chat-only, and the legacy aliases in §4 remain read-only.
The mirror is optional, may lag, is never authoritative, never advances flow
position, and hashes every payload with the effective answer hash
`sha256(answer.strip().encode("utf-8"))` (the runner receipt's
`answer_sha256`). Verify with `python3 flow/space_mirror.py --check` and
`bash scripts/check-space-mirror.sh`; details in `docs/3-reference/space-mirror-contract.md`.

## 8. Dialogue state and turn envelope (COA-1408)

`flow/dialogue_state.py` derives a read-only `dialogue_state` from `ssot/registry.json`
and the append-only answers-file position, then composes a `turn_envelope` for
every runner JSON outcome. Each envelope carries an `acknowledgement`, a
`progress` block (`completed_questions`, `total_questions`,
`remaining_questions`, `answered_questions`, `skipped_questions`,
`day_complete`), and exactly one `next_action` (`ask`, `log`,
`phase_complete`, or `complete`). Existing `flow_runner.py` output fields
remain unchanged alongside `dialogue_state` and `turn_envelope`. Every emitted
question string is compared byte-for-byte against `ssot/registry.json` and fails
closed on drift. Verify with `python3 flow/dialogue_state.py --check` and
`bash scripts/check-dialogue-envelope.sh`; details in
`docs/3-reference/dialogue-turn-envelope.md`.

## 9. Durable reply obligations and reconciliation (COA-1409)

`flow/reply_obligations.py` records every accepted runner input/commit and refusal
as a durable receipt, obligation, and outbox entry under the answers
directory's `.reply-obligations/` state directory. Every accepted reply is
validated by the delivery gate to end in exactly one of `prompt`,
`confirmation`, `refusal` (with exactly one `Fix:`), or `explicit_close`, and
delivery creates one atomic effect keyed by the deterministic obligation id.
Commit receipt ids derive from the answers-file block (`commit:<date>:<block
index>:<block sha256>`), so the reconciler can rebuild missing obligations
from receipts or from answers-file commit blocks after a kill-after-commit.
Reconciliation never writes answers files, verifies their SHA-256 hashes
before and after, and duplicate or concurrent hooks suppress further delivery
effects. A failing primary sink falls back to a durable fallback copy. Verify
with `python3 -m unittest tests.test_reply_obligations -v` and
`bash scripts/check-reply-obligations.sh`; details in
`docs/3-reference/reply-obligations.md`.

## 10. Voice endpointing and barge-in adapter (COA-1410)

`flow/voice_adapter.py` is a deterministic voice I/O state machine for canonical
`turn_envelope` prompts. It performs endpointing (`min_speech_ms` speech then
the voice app's own `speech_stop` end-of-turn event; silence frames never end a
turn), cancels playback and in-flight generation on
speech onset via unique `generation_id` tokens and epochs, requeues the
interrupted prompt with a fresh token only for sub-threshold noise, ignores
stale `playback_finished`/`generation_complete` tokens, and reports explicit
liveness when the adapter route is disabled (`alive: true`,
`liveness_enabled: true`, `status: degraded`, named warning, working
heartbeat). The adapter treats `turn_envelope`, `dialogue_state`, and answers
files as read-only and never writes files; the barge-in matrix reports zero
stale plays and correct resume behavior. Verify with
`python3 flow/voice_adapter.py --check`, `python3 -m unittest
tests.test_voice_adapter -v`, and `bash scripts/check-voice-adapter.sh`;
details in `docs/3-reference/voice-adapter.md`.

## 11. Playback confirmation and channel fallback (COA-1411)

`flow/playback_confirmation.py` separates handed off (`delivered` in the outbox)
from received (satisfied). `confirmations.json` in the obligation state
directory maps each `obligation_id` to its delivery `attempts` and one
`confirmation` (`channel`, `evidence_id`, `text_sha256`, `confirmed_at`), or
`null` while owed. Voice proof is `playback_finished` for the generation that
is playing. Fallback proof is a receipt with a message id for the exact text.
Receipts and obligations gain `sequence`, and all but refusals gain `position`
(block index of the last answers-file commit read before the reply was built).
Owed turns are ordered from the obligation, so losing `receipts.json` cannot
hide one. At one position a commit comes before later input, so a commit
recovered late never outranks the current question. Older records without these
fields fall back to their recorded time, which is exact to one second. A commit
with no receipt, or a receipt with no obligation, is reconciled before owed
turns are reported. Answers files are only read.
Verify with
`bash scripts/check-playback-confirmation.sh`; details in
`docs/3-reference/playback-confirmation.md`.

## 12. Watchdogs and the operations journal (COA-1412)

`operations-DATE.jsonl` in the obligation state directory is an append-only
journal, one JSON object per line: `event`, `at` (UTC epoch seconds), `root`
(the turn being watched), and ids such as `subject` or `notice_id`. It never
holds question or answer text. Events are `presented`, `progress`,
`redelivery`, `redelivery_failed`, `reprompt`, `user_spoke`, `channel_available`,
`timer_restarted`, `paused_by_user`, `paused_no_response`, `escalated`,
`resumed`, `notice_sent`, `notice_failed`, and `notice_confirmed`. Timers and attempt counts are
rebuilt from it and from saved confirmations on every call. A re-prompt after
silence is a new obligation with mode `watchdog` and receipt id
`watchdog:<root>:<number>`, holding the same envelope and position as the turn
it repeats. Watchdogs write no answers file. Verify with
`bash scripts/check-watchdogs.sh`; details in `docs/3-reference/watchdogs.md`.

## 13. Repair, overflow, and amendments (COA-1413)

`flow/repair_amend.py` keeps original answer bytes append-only. Amendments are
`#### amendment <id> <key> — <json meta>` blocks appended to the same answers
file; their metadata names `target_block`, `target_sha256`, `field` (`whole`
or `slot:NAME`), `reason`, `actor`, and `at`. They are excluded from commit
blocks, obligations, and position. Effective answer replay applies them in
file order to the latest logged block or partial fragment for that key and
reports both `original_sha256` and `effective_sha256`. Overflow text is held
verbatim in append-only `captures-DATE.jsonl` under `.reply-obligations/` and
never fills a question until `apply-capture --confirm` runs the runner for the
exact current question. Verify with `bash scripts/check-repair-amend.sh`;
details in `docs/3-reference/repair-amend.md`.

## 14. Meta/control router and design pause (COA-1414)

`flow/meta_router.py` classifies each utterance through the allowlist `answer`,
`meta`, `control`, `design_talk` before any logging. Non-answer turns are
appended to `<answers_dir>/.reply-obligations/meta-DATE.jsonl` with verbatim
utterance text, intent, matched pattern, position before/after, and
`answer_written: false` and `fills_answer_slot: false`; they never write the
answers file or fill a slot. Control routing leaves position unchanged.
`pause` and `resume` always update `router-DATE.json` pause state, with or
without `--execute`, and report `executed: true`; every other control still
needs `--execute`. A crisis hold keeps its reason when a pause is asked, and
only resume ends it. Design talk sets `paused: true` with reason `design_talk`
and `build_authorized: false` and fires no prompt command; resume clears it
without moving position. While `user_pause` or `design_talk` is set for that
date, `flow_runner.py --next`, `--due` and `--nudge` ask nothing, write no
nudge and record no reply obligation; with `--say` they emit `kind: paused`,
`say: null` and a `next` resume command. An answer sent during a pause is still
saved with its receipt and outcome, but its `next_action.type` is `paused` and
no next question follows. `flow/pause.py` reads the same router file as
`flow/crisis.py`; a missing or damaged file reads as not paused. Low-confidence
or non-allowlisted classifier labels return one clarifying question. Verify
with `bash scripts/check-meta-router.sh`; details in `docs/3-reference/meta-control.md`.

## 15. Reopen path and effective-answer mirror (COA-1415)

`flow/repair_amend.py reopen` appends `#### reopen <id> <key> — <json meta>` with
target block/sha256, reason, actor, and time. A reopen after the latest log or
skip puts that question in `position.open_keys` and makes it the next exact
question; `flow_runner.py --next` and `--status` ignore a reopened closing
block until a newer log/skip block is appended. Reopen never rewrites bytes.
A whole-answer amendment that would drop a required slot below its minimum
refuses unless the question is open; after reopen it stays open and reports
the missing slot text. `flow/space_mirror.py` builds payloads from the effective
answer replay: each item carries `effective_answer_sha256`,
`original_answer_sha256`, and `amendment_ids`, and the plan/receipt
`effective_answer_state_sha256` matches `flow/repair_amend.py effective`. The mirror
stays non-authoritative, read-only, and never advances position. Verify with
`bash scripts/check-reopen-mirror.sh`; details in `docs/3-reference/reopen-mirror.md`.

## 16. Cold-boot conformance and final metrics (COA-1416)

`scripts/cold_boot_conformance.py --bundle-only` runs from an empty temporary
bundle copy and temporary answers/config only: attribution up front, 30 exact
questions/27 slots, verbatim answers, partial/early-refusal, swallowed-prompt
recovery, meta and design pause, amendment with mirror effective hash, exact
wording on every emitted question through completion, Space key drift 0, and
byte-exact setup regeneration. `scripts/final_metrics.py` runs a deterministic
synthetic full day against temporary data and derives
`docs/3-reference/final-metrics-report.json` from receipts/outbox/effects counts and hashes
only: dead air 0, SLA misses 0, task success 1.0, recovery 1.0, position
violations 0. No live answer path is used. Verify with
`bash scripts/check-cold-boot.sh`; details in `docs/3-reference/cold-boot-and-metrics.md`.
