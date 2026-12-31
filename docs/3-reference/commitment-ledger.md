# Commitment ledger

**What this is:** one ledger for every commitment from a check-in, held in your local store beside your answers files.

**Why it exists:** a commitment said in a check-in is lost unless something files it, gives it one lane, and closes it only with proof.

**Benefits:**

- Every item is filed once with provenance to its check-in date, question, block hash, and slot.
- Every item sits in one lane: `do-now`, `calendar`, `decide`, or `park`.
- Outside actions wait behind an approval flag, and an item closes only with a receipt.
- A stalled item is flagged once and listed without any extra notice or message.

**How to use it:**

```bash
python3 flow/commitment_ledger.py extract --date DATE --key KEY
python3 flow/commitment_ledger.py propose --date DATE --key KEY --text TEXT
python3 flow/commitment_ledger.py candidates --date DATE
python3 flow/commitment_ledger.py assent --candidate-id ID --decision yes
python3 flow/commitment_ledger.py bind --item-id ID --lane do-now
python3 flow/commitment_ledger.py bind --item-id ID --lane park --park-reason "not now"
python3 flow/commitment_ledger.py bind --item-id ID --lane calendar --due-at 2026-12-31
python3 flow/commitment_ledger.py bind --item-id ID --lane do-now --outside
python3 flow/commitment_ledger.py approve --item-id ID --confirmed yes
python3 flow/commitment_ledger.py close --item-id ID --receipt-file receipt.json
python3 flow/commitment_ledger.py stalled
python3 flow/commitment_ledger.py list
```

Every command prints JSON with `ok`, `command`, its data, and `next_step`. Put `--answers-dir DIR` before the command to point at another answers folder.

The runner calls `extract` after every accepted `--log`, so a logged answer files its own commitments. `extract`, `propose`, `candidates`, and `assent` help with proposed commitments: only a `yes` files an item; a `no` or an unanswered candidate files nothing.

Lane names, action marker text, structured fields, the assent prompt, `commitment_stall_days`, `vague_markers`, `outward_action_words`, and `dedupe_threshold` live under `commitments` in the SSOT config. A new item goes to the `decide` lane when a vague marker matches, otherwise to do-now; an outward action word sets approval to `waiting`. Open and stalled items are compared with `rapidfuzz` `token_set_ratio`, and a reworded repeat at or above `dedupe_threshold` merges into the existing item. `calendar` only marks an item as a stopgap; no live calendar or Decide call is made. An item bound with `--outside` moves to `waiting` and opens with `approve --confirmed yes`.

An item closes only with a receipt file holding one of two JSON objects:

- `{"confirmed": true, "message_id": "ID", "text_sha256": "64 hex characters"}`
- `{"source": "owner", "confirmed_by": "NAME", "confirmed_at": "ISO-8601 with offset", "item_id": "THIS ITEM ID"}`

`stalled` checks every item that is not `closed`: when its due date is before now or it has not moved for the configured stall days, it records `state` `stalled` and `stalled_at` once, then prints every stalled item longest without movement first. Run `list` or `bind --lane` to act on one; it writes no notice, outbox entry, or message.

**One next step:** run `python3 flow/commitment_ledger.py list`.

## Attribution

<!-- fill Adapted from Dan Koe, "{{launch.article_title}}" ([letter]({{launch.letter_url}}), [X]({{launch.x_post_url}})), via Ariana Pineda's [Instagram breakdown]({{launch.breakdown_url}}). Wording is an adaptation, not verbatim. -->
Adapted from Dan Koe, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda's [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). Wording is an adaptation, not verbatim.
<!-- /fill -->
