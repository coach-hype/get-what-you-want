# Repair, overflow, and amendments (COA-1413)

> **What this is:** append-only repair and overflow records in `repair_amend.py`. A late addition, missing slot, or correction becomes a new record; original answer bytes are never rewritten.
> **Why it exists:** people add a word, correct a name, or keep talking past the question, and editing history or auto-filling a future question breaks verbatim answers and position.
> **Benefits:** original bytes and position survive every repair, one effective answer replays from the original plus amendments, and invalid amendments refuse with one fix without writing.
> **How to use it:** run `flow_runner.py` for normal answers and `--partial`/`--late` for missing parts. Use `repair_amend.py capture` for overflow; a change to a logged answer goes through `repair_amend.py amend` or `repair_amend.py reopen`.
> **One next step:** run `bash scripts/check-repair-amend.sh` from the repo root and confirm it exits 0.

## Attribution

This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.

## What each path does

| Path | What happens | Bytes and position |
|---|---|---|
| Incomplete | `--partial` saves each verbatim fragment under its slot; `--log` refuses until every slot reaches its minimum. | Original fragments stay; the question stays open. |
| Stacked overflow | `capture` holds extra words verbatim in the append-only capture journal under `.reply-obligations/`. `apply-capture --confirm` sends them through the runner only to the current exact question. | Capture writes no answer and moves nothing. An applied capture is a normal runner commit. |
| Late addition | `--late` backfills an earlier skipped/missed question. | Appends a late block; current position does not move. |
| Amendment | `amend` appends one `#### amendment` block naming the target block, its sha256, the field, reason, actor, and time. | Original bytes remain a prefix; amendment blocks never count as commits or change position. |
| Reopen | `reopen` appends one `#### reopen` record so a closed question is open again for another answer. | Original bytes remain a prefix; position stays at the reopened place. |

A change to a logged answer goes through `amend` for an append-only correction targeting the exact block and hash, or through `reopen` when a missing slot or corrected answer needs answering again. Never edit the answers file or existing history.

## Commands

```bash
python3 repair_amend.py --answers-dir DIR --date YYYY-MM-DD effective [--key KEY]
python3 repair_amend.py --answers-dir DIR --date YYYY-MM-DD position
python3 repair_amend.py --answers-dir DIR --date YYYY-MM-DD repair-report
python3 repair_amend.py --answers-dir DIR --date YYYY-MM-DD amend \
  --key KEY --answer-file FILE --reason TEXT --actor NAME [--slot SLOT] \
  [--target-block N] [--target-sha256 SHA]
python3 repair_amend.py --answers-dir DIR --date YYYY-MM-DD reopen \
  --key KEY --reason TEXT --actor NAME
python3 repair_amend.py --answers-dir DIR --date YYYY-MM-DD capture \
  --source-key KEY --answer-file FILE [--target-hint KEY]
python3 repair_amend.py --answers-dir DIR --date YYYY-MM-DD captures
python3 repair_amend.py --answers-dir DIR --date YYYY-MM-DD apply-capture \
  --capture-id ID --key KEY --confirm
```

`effective` replays the latest logged block for each key plus its appended amendments into one effective answer and hash. A whole-answer amendment replaces effective text while keeping `original_sha256` proof. A partial-slot amendment replaces one verbatim fragment in the effective slot list. An amendment on an invalid key, empty text, empty reason, wrong target hash, wrong block, or wrong field refuses with one fix and writes nothing.

## Known limits

- Amendments target the current logged block or partial fragment for that key. History before the amendment is preserved verbatim and never edited.
- Overflow capture applies only to the current exact question and only with explicit `--confirm`; it is never auto-filled.
- A whole-answer amendment cannot silently drop a required slot below minimum; that needs the reopen path in COA-1415.
- Effective-answer mirroring lands with COA-1415; this ticket provides the replay and hash it consumes.
