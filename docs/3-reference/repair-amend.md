# Repair, overflow, and amendments

**What this is:** how to add to an answer or fix it without erasing the first words.
**Why it exists:** people add a thought late or fix a name, and history has to stay true.
**Benefits:** the first words are kept, and one current answer comes out.
**How to use it:** use `--partial` or `--late` for missing parts, and `flow/repair_amend.py amend` for changes.
**One next step:** run `bash scripts/check-repair-amend.sh` and see it pass.

## Attribution

<!-- fill {{part:credit-inspired}} -->
This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.
<!-- /fill -->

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
python3 flow/repair_amend.py --answers-dir DIR --date YYYY-MM-DD effective [--key KEY]
python3 flow/repair_amend.py --answers-dir DIR --date YYYY-MM-DD position
python3 flow/repair_amend.py --answers-dir DIR --date YYYY-MM-DD repair-report
python3 flow/repair_amend.py --answers-dir DIR --date YYYY-MM-DD amend \
  --key KEY --answer-file FILE --said-file FILE --reason TEXT --actor NAME \
  [--slot SLOT] [--target-block N] [--target-sha256 SHA] [--append]
python3 flow/repair_amend.py --answers-dir DIR --date YYYY-MM-DD reopen \
  --key KEY --reason TEXT --actor NAME
python3 flow/repair_amend.py --answers-dir DIR --date YYYY-MM-DD capture \
  --source-key KEY --answer-file FILE [--target-hint KEY]
python3 flow/repair_amend.py --answers-dir DIR --date YYYY-MM-DD captures
python3 flow/repair_amend.py --answers-dir DIR --date YYYY-MM-DD apply-capture \
  --capture-id ID --key KEY --confirm
```

`effective` replays the latest logged block for each key plus its appended amendments into one effective answer and hash. A whole-answer amendment replaces effective text while keeping `original_sha256` proof; `--append` adds the amendment words after the existing text instead of replacing it. A partial-slot amendment replaces one verbatim fragment in the effective slot list. `--said-file` holds the person's whole message, exactly as they said it. The new answer words must appear in that message and must not stop mid-sentence. The words saved are the exact bytes of `--answer-file`, and the said message is not stored. An amendment on an invalid key, empty text, empty reason, wrong target hash, wrong block, wrong field, words the person did not say, words cut short, or a missing said file refuses with one fix and writes nothing.

## Known limits

- Amendments target the current logged block or partial fragment for that key. History before the amendment is preserved verbatim and never edited.
- Overflow capture applies only to the current exact question and only with explicit `--confirm`; it is never auto-filled.
- A whole-answer amendment cannot silently drop a required slot below minimum; that needs the reopen path in COA-1415.
- Effective-answer mirroring lands with COA-1415; this ticket provides the replay and hash it consumes.
