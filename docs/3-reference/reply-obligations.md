# Durable reply obligations and reconciliation (COA-1409)

**What this is:** how the system keeps track of each reply it still owes you.
**Why it exists:** a crash or a dropped message used to leave a person waiting in silence.
**Benefits:** each thing you say ends in a reply, and nothing is sent twice.
**How to use it:** the runner records replies by itself. Use `flow/reply_obligations.py reconcile` after a crash.
**One next step:** run `bash scripts/check-reply-obligations.sh` and see it pass.

## What this is

`flow/reply_obligations.py` makes the reply owed for every accepted Get What You
Want input or commit durable, idempotent, and recoverable. Every accepted turn
ends in exactly one of four closed reply endings:

| Reply kind | Meaning |
|---|---|
| `prompt` | An exact registry question or slot ask/log instruction (`question_ready`, `nudge_sent`, status when a question still needs an answer). |
| `confirmation` | Acknowledgement of a commit or repeated nudge/status (`answer_logged`, `partial_logged`, `question_skipped`, `nudge_already_sent`). |
| `refusal` | A refusal naming the problem, why, and exactly one concrete `Fix:` clause. |
| `explicit_close` | Day complete or phase complete (`next_action.type` is `complete` or `phase_complete`). |

`flow_runner.py` records every accepted mode (`--next`, `--status`, `--log`,
`--partial`, `--skip`, `--nudge`) and every refusal through this module. The
runner's existing JSON fields and `dialogue_state` / `turn_envelope` fields
remain unchanged and deterministic; obligation ids for input-only turns are
inspectable with `flow/reply_obligations.py outbox` instead of being added to the
runner payload.

## Durable state

State lives beside the answers directory in `<answers_dir>/.reply-obligations`
(override with `GET_WHAT_YOU_WANT_OBLIGATIONS_DIR`). The answers file remains
the sole source of truth and is never rewritten by reconciliation or delivery.

| File | Purpose |
|---|---|
| `receipts.json` | Accepted turn/commit/refusal receipts keyed by deterministic `receipt_id`. |
| `obligations.json` | Durable obligations keyed by `obligation_id` (`obl_` + SHA-256 of the receipt id), holding the validated reply. |
| `outbox.json` | Delivery outbox entries with `idempotency_key`, status, attempts, channel, and delivery time. |
| `effects/<obligation_id>.json` | The exactly-once delivery effect, created atomically with `os.link` only after the delivery gate validates the reply. |
| `fallback/<obligation_id>.json` | Fallback reply copy written when a configured primary sink raises; delivery still lands exactly once. |

All state mutations are serialized under an exclusive `flock` and written with
atomic replace. Raw answer/fragment text is never stored in receipts; commit
receipts hold only kind, key, slot, late flag, block index, and block SHA-256.

## Commit identity and recovery

Each answers-file commit block (log, partial, skip, nudge) has a deterministic
receipt identity:

```text
commit:<date>:<block_index>:<sha256(canonical block bytes)>
```

Canonicalizing trailing newlines keeps an earlier block's identity stable when
later blocks are appended. Live runner commits use this identity; the
reconciler scans `answers-*.md` files and finds any commit block that lacks a
receipt (the kill-after-commit case). It rebuilds the owed reply by replaying
the answers-file prefix up to that block through the registry and
`dialogue_state.compose_turn_envelope`, so later commits cannot change an
earlier owed turn and no answer is rolled back. The reconciler also verifies
answer-file SHA-256 hashes before and after every run and fails closed if they
differ.

Obligations rebuild safely from receipts in every partial-loss case:

- obligations/outbox lost, receipts and effects present: records rebuild as
  delivered with no second effect;
- entire state lost: receipts recover from answers-file commit blocks and each
  owed turn is delivered once;
- effect exists but outbox still pending: delivery marks delivered without
  creating a second effect.

## Delivery gate, fallback, and duplicate hooks

The delivery gate (`validate_reply`) accepts only the four closed reply kinds.
Prompts, confirmations, and explicit closes must carry a validated turn
envelope whose classification matches `reply_kind`; refusals must carry
`code`, `message`, `why`, non-empty `fix`, and exactly one `Fix:` clause. An
invalid obligation raises `ObligationError` and stays pending with no effect.

Delivery checks for an existing effect first (duplicate hook -> suppressed,
effect unchanged). Otherwise it validates the reply, optionally calls a
primary sink, writes a fallback copy if that sink raises, and creates the
effect atomically. A kill after the effect but before state updates is
recovered as already effective on the next pass. Duplicate hooks and
concurrent reconcilers share the same serialized effect path, so the owed
turn is delivered exactly once in effect.

## Commands

```bash
python3 flow/reply_obligations.py --answers-dir DIR reconcile   # rebuild + fallback deliver, print report
python3 flow/reply_obligations.py --answers-dir DIR hook        # idempotent commit/duplicate hook entry point
python3 flow/reply_obligations.py --answers-dir DIR deliver     # deliver pending outbox entries only
python3 flow/reply_obligations.py --answers-dir DIR outbox      # inspect obligations, outbox, effects
```

`--answers-dir` defaults to `GET_WHAT_YOU_WANT_ANSWERS_DIR`, then configured
`paths.answers_dir`. `--date YYYY-MM-DD` optionally scopes reconcile.

## Verification

```bash
python3 -m unittest tests.test_reply_obligations -v
bash scripts/check-reply-obligations.sh   # full COA-1409 acceptance checks
```

The acceptance tests cover kill-after-commit recovery for log/partial/skip/
nudge, duplicate and concurrent hooks, receipt-only and answers-only rebuilds,
unchanged answer bytes and status position during recovery, refusal with one
fix, delivery-gate rejections, primary-sink success, and fallback delivery.
Worker isolation applies: all tests use fresh synthetic temporary answers
directories and never read live answers.
