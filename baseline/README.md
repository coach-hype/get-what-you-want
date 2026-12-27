# Dialogue baseline (COA-1405)

> **What this is:** the reproducible "before" measurement for the Get What You Want dialogue remediation lane — synthetic fixtures, event fields, and turn/dead-air metrics for the current flow before any dialogue behavior changes.
> **Why it exists:** remediation needs a fixed, measurable starting point, and the baseline must be reproducible without ever touching live answers.
> **Benefits:** deterministic turn and dead-air metrics from synthetic fixtures only; one command verifies unit tests, snapshot reproducibility, and worker isolation; the committed snapshot is the canonical reference for later comparison.
> **How to use it:** run `bash scripts/check-baseline.sh` from the repo root for the full acceptance check, or reproduce metrics directly with `python3 baseline/measure.py --fixtures baseline/fixtures --check baseline/expected/baseline-metrics.json`.
> **Next step:** run `bash scripts/check-baseline.sh` from the repo root and confirm it exits 0.

## Attribution — inspired by Dan Koe, via Ariana Pineda

Adapted from **Dan Koe**, "How to fix your entire life in 1 day" — [letter version](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1) and [X version](https://x.com/thedankoe/status/2010751592346030461) — via **Ariana Pineda's** Instagram breakdown, [Watch the breakdown](https://www.instagram.com/share/BAgcXOvWs7).

This directory defines the baseline event fields, synthetic fixtures, and
turn/dead-air metrics for the current flow (answers-file format and
`questions.json` schedule) before any dialogue behavior changes.

All fixtures are synthetic. `baseline/measure.py` reads only `registry.json`,
the frozen `schedule-baseline.json` snapshot, and the fixture paths given on the
command line. It never reads live config, so personal timezone or check-in-time
changes cannot alter committed historical metrics. It
never reads the live answers directory, never consults
`GET_WHAT_YOU_WANT_ANSWERS_DIR`, and never imports `flow_runner.py`.

## Files

- `measure.py` — deterministic extractor and metric calculator (Python 3
  stdlib only).
- `schedule-baseline.json` — frozen historical schedule labels for fixtures;
  baseline results do not change when personal runtime config changes.
- `fixtures/synthetic-day-a.md` — synthetic day with slot partials, a nudged
  skipped-then-late-backfilled morning question, late timed answers, one
  unanswered timed question, night-before, and evening.
- `fixtures/synthetic-day-b.md` — synthetic clean on-time day.
- `expected/baseline-metrics.json` — committed canonical snapshot produced from
  the two synthetic fixtures.

## Event fields

Events are extracted in file order from synthetic answers-file fixtures
(`#### partial`, `#### nudge`, and `###` answer/skip headers).

| Field | Meaning |
|---|---|
| `fixture` | Fixture basename the event came from (never an absolute path). |
| `event_index` | 1-based order of the event within that fixture. |
| `date` | `YYYY-MM-DD` from the fixture's `# Answers` header. |
| `phase` | Canonical phase id from `questions.json` (`morning_excavation`, `daytime`, `night_before`, `evening_synthesis`). |
| `question_id` | Canonical question id (`M01`, `D1100`, `NB1`, `EVE1`, ...). |
| `question_key` | Canonical question key (`pain_tolerate`, `day_1100`, ...). |
| `event_type` | `partial`, `log`, `skip`, or `nudge`. |
| `slot` | Slot name for `partial`; `null` otherwise. |
| `scheduled` | Historical schedule label derived from registry + frozen `schedule-baseline.json` (question or phase schedule). |
| `scheduled_et` | First `HH:MM` clock in `scheduled`; `null` for clockless labels such as `first thing ET`. |
| `actual_et` | Event clock `HH:MM` from a legacy fixed-zone header or new ISO-8601 + IANA zone timestamp; `null` for `skip`. |
| `late` | `true` when the header carries the `(late)` marker. |
| `skipped` | `true` for a `skip` event, otherwise `false`. |

## Metric definitions (v1.0.0)

A "turn event" is one extracted event. `answer_events` counts `partial` + `log`
events; `turns_by_question[key].answer_turns` uses the same definition.
A question is **completed** when it has a `log` event; **skipped-only** when it
has a `skip` event and no `log`. Ratios are rounded to four decimals; a ratio
with a zero denominator is `null`.

### Turn metrics (`turns`)

- `total_events`, `partial_events`, `log_events`, `skip_events`,
  `nudge_events`, `answer_events`: event counts.
- `touched_questions`: unique `question_key` values with any event.
- `completed_questions`, `skipped_only_questions`: counts with their sorted
  key lists (`completed_question_keys`, `skipped_only_question_keys`).
- `answer_turns_on_completed_questions`: sum of `answer_turns` over completed
  questions.
- `answer_turns_mean_per_completed_question` = that sum / completed questions.
- `answer_turns_max_per_completed_question` = max per-question `answer_turns`
  over completed questions (`null` when none).
- `events_on_completed_questions`: sum of all events (partials, log, skips,
  nudges) for completed questions.
- `events_mean_per_completed_question` = that sum / completed questions.
- `events_max_per_completed_question` = max per-question `total` over
  completed questions (`null` when none).
- `turns_by_question`: per-question counts (`partial`, `log`, `skip`, `nudge`,
  `total`, `answer_turns`).

### Dead-air metrics (`dead_air`)

A timed question is one whose `scheduled_et` is not `null` (daytime, night-before,
and evening clock anchors; clockless morning questions are excluded). Only
timed questions touched by at least one event are measured in a fixture.

- `timed_questions_touched`: count of touched timed questions.
- `timed_questions_answered`: touched timed questions with a `log`.
- `timed_questions_unanswered`: touched timed questions without a `log`
  (skipped or partial-only), with sorted `unanswered_timed_question_keys`.
- Dead-air delay for an answered timed question =
  `max(0, actual_et - scheduled_et)` in minutes; early/on-time answers are `0`.
- `late_timed_answers`: answered timed questions with delay > 0, with sorted
  `late_timed_question_keys`; `on_time_timed_answers`: delay == 0.
- `dead_air_minutes_total`: sum of delays over answered timed questions.
- `dead_air_minutes_mean` = total / `timed_questions_answered`.
- `dead_air_minutes_max`: max delay (`null` when none answered).
- `dead_air_minutes_by_question`: sorted map of all touched timed questions to
  integer delay or `null` when unanswered.
- Nudge dead-air: for each question with both a `nudge` and a `log`,
  `max(0, log actual_et - nudge actual_et)` in minutes (first nudge is used;
  the current flow dedupes to one nudge per question).
  - `nudge_to_log_minutes_total`, `nudge_to_log_minutes_mean`,
    `nudge_to_log_minutes_max`, `nudge_to_log_minutes_by_question`.

### Aggregate

`aggregate` sums event counts, touched/completed/skipped-only counts, timed
counts, totals and nudge counts across fixtures. Means are ratio of summed
numerator to summed denominator (completed questions for turn means, answered
timed questions for dead-air mean, nudge/log pairs for nudge mean); maxima are
the max of fixture maxima. `fixture_count` is the number of fixtures measured.

## Commands

Generate the snapshot (write only when definitions intentionally change):

```bash
python3 baseline/measure.py --fixtures baseline/fixtures \
  --output baseline/expected/baseline-metrics.json
```

Verify reproducibility against the committed snapshot:

```bash
python3 baseline/measure.py --fixtures baseline/fixtures \
  --check baseline/expected/baseline-metrics.json
```

Run the acceptance checks (unit tests, snapshot check, worker isolation):

```bash
bash scripts/check-baseline.sh
```

## Baseline snapshot summary

Committed aggregate over the two synthetic fixtures:

- Turns: 31 total events (8 partial, 20 log, 2 skip, 1 nudge); 20 completed
  questions, 1 skipped-only; 1.4 mean answer turns and 5 max answer turns per
  completed question.
- Dead air: 15 timed questions touched, 14 answered, 1 unanswered; 98 total
  dead-air minutes (7.0 mean, 35 max); 5 late and 9 on-time timed answers;
  80 nudge-to-log minutes on 1 nudged question.
