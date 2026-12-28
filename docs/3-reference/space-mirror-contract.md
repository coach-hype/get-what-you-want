# Space mirror contract (COA-1407)

**What this is:** the agreement between the question list and the optional Space page.
**Why it exists:** the Space shows a copy, and a copy can fall behind or use old names.
**Benefits:** a check finds any difference, and the page can never move your place in the day.
**How to use it:** run the check after any change to the questions or the Space source.
**One next step:** run `python3 flow/space_mirror.py --check` and see zero drift.

## What this is

`flow/space_mirror.py` is the machine-checked contract between `ssot/registry.json`
(the canonical question registry) and the optional Get What You Want Space
mirror (`space-src/data.ts`, `space-src/analysis.ts`, `docs/3-reference/data-contract.md`).

The contract is derived from the registry, never hardcoded:

- `canonical_keys` — all 30 keys read from `ssot/registry.json` in canonical order.
- `space_keys` — the 27 Space page fields: the registry's morning (13),
  daytime (6), and evening (7) keys, plus the one documented Space-only field
  `eve_constraints`.
- `chat_only_keys` — the 4 night-before keys (`nb_fixed`,
  `nb_nonnegotiables`, `nb_blocks`, `nb_rest_first`); chat-only, no Space field.
- `legacy_aliases` — the 17 pre-canonical keys from docs/3-reference/data-contract.md §4,
  read-only. Aliases normalize reads for display and mirroring; they are never
  canonical keys and never rewrite stored answers. A stored canonical row wins
  over a legacy alias row for the same day/question.

The registry-to-Space reconciliation is therefore explicit: 27 = 30 − 4 + 1.

## Mirror rules

- **Never authoritative.** The answers file written by `flow_runner.py`,
  confirmed by its hash receipt, remains the sole source of truth. The Space
  mirror is optional, may lag, and failed saves are recorded as lagging
  instead of blocking logging.
- **Effective answer hash.** Every mirror plan item and receipt entry carries
  `effective_answer_sha256` (also `answer_sha256`) computed exactly like the
  runner receipt: `sha256(answer.strip().encode("utf-8"))` over the final
  effective answer text (including the verbatim slot assembly for multi-part
  questions). The `saveAnswer` payload itself carries only `{entryDate,
  section, questionKey, answer}` per docs/3-reference/data-contract.md §2. Partial fragments,
  skips, and nudges are not mirrored answers.
- **Never advances flow position.** `flow/space_mirror.py` only reads an answers
  file. It never writes or appends to it, never invokes `flow_runner.py`, and
  never changes `--status` or `--next`. Only `saveAnswer` payloads for keys
  that exist on the Space page are produced; chat-only keys are skipped.
- **Read-only legacy aliases.** Legacy keys in an answers file normalize to
  the canonical Space field only in the generated payload; the source file and
  stored answer text are untouched.

## Verification

```bash
python3 flow/space_mirror.py --check        # prints key_drift 0 and contract flags
bash scripts/check-space-mirror.sh     # full COA-1407 acceptance checks
```

`python3 flow/space_mirror.py --answers-file PATH` prints a read-only mirror plan
(payloads with effective answer hashes) without writing anything.
`tests/test_space_mirror.py` proves drift zero, registry-driven derivation,
read-only aliases, effective-hash agreement with flow_runner receipts, and that
mirroring (including a failed Space save) leaves the answers file, `--status`,
and `--next` byte-identical.
