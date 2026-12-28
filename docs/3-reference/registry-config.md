# Canonical registry and configuration (COA-1406)

**What this is:** a map of which value lives in which file.
**Why it exists:** each question and each setting has one home, so copies cannot disagree.
**Benefits:** you know where to change something, and the whole system follows.
**How to use it:** find your value in the lists below, then edit only that file.
**One next step:** run `python3 flow/registry.py` and read the counts it prints.

## What moved

- **Question registry:** `ssot/registry.json` is the canonical question content:
  phases, ids, keys, exact wording, slots, order, attribution, and
  `approved_totals`. It contains no schedule content (`scheduled` keys were
  removed from every phase and question). `questions.json` is a compatibility
  symlink to `ssot/registry.json` so older readers keep working against one source.
- **Configuration:** `ssot/config.example.json` (and local, gitignored
  `config.json`, or `GET_WHAT_YOU_WANT_CONFIG`) owns `timezone`,
  `timezone_label`, `schedule` times, paths, person, and Space slug.
  `flow_runner.py`, `flow/registry.py`, `baseline/measure.py`, and the scripts read
  it; the runner no longer hardcodes a timezone, scheduled times, or answer
  directory default.
- **Loader:** `flow/registry.py` fails closed on a missing/invalid registry, config,
  schedule, or timezone; derives question/phase/slot counts from `ssot/registry.json`
  (`python3 flow/registry.py` prints them and verifies approved totals); and builds
  schedule labels from config instead of question content.

## Counts derived from the registry

`python3 flow/registry.py` derives and checks:

- 30 questions: morning 13, daytime 6, night-before 4, evening 7
- 12 slot-bearing questions, 27 slot definitions (min total 32, max total 35)

No count is hardcoded in the runner; tests mutate a copy of the registry to
prove derivation.

## Timezone and timestamp handling (dual-read)

New answer headers write a timezone-aware ISO-8601 timestamp with offset plus
the configured IANA timezone, e.g.:

```text
### M01 pain_tolerate — scheduled first thing GMT, actual 2026-12-26T07:40:00+00:00 Europe/London
#### partial M02 pain_complaints slot=complaints — actual 2026-12-26T08:05:00+00:00 Europe/London
#### nudge pain_truth — 2026-12-26T08:20:00+00:00 Europe/London
```

`--actual-at` accepts `HH:MM` (local configured timezone on `--date`) or an
ISO-8601 timestamp; it defaults to now in the configured timezone.
`--actual-et HH:MM` remains a compatibility alias. Receipts include
`actual_at` (ISO), `actual_et` (HH:MM compatibility field), and `timezone`.

Legacy answer files using `HH:MM ET` headers (or any legacy fixed-zone token)
parse unchanged in both `flow_runner.py` and `baseline/measure.py`. The
committed synthetic baseline fixtures and snapshot reproduce byte-identically.
`baseline/measure.py` uses a frozen `baseline/schedule-baseline.json` for
historical fixture labels, so runtime config changes cannot alter baseline
metrics.

## Verification command

```bash
bash scripts/check-registry-config.sh
```

It checks derived counts against approved totals, runs the registry/config and
dual-read unit tests, runs the legacy baseline snapshot + worker isolation,
scans core Python code for hardcoded Eastern Time assumptions, and verifies the
setup.html mirror is byte-exact.
