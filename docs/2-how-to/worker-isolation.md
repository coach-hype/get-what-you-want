# Keep real answers away from test runs

**What this is:** the rule that keeps real answers away from tests, builders and demos.
**Why it exists:** answers are private, and a test run could read or change them by accident.
**Benefits:** you can build and test freely, and no real answer is ever in reach.
**How to use it:** point `GET_WHAT_YOU_WANT_ANSWERS_DIR` at a new empty folder before any run.
**One next step:** run `bash scripts/check-worker-isolation.sh` and see it pass.

## Rule

Every worker run sets `GET_WHAT_YOU_WANT_ANSWERS_DIR` to a fresh synthetic
temporary directory and never reads live answers.

Live answers live in the owner's real answers directory (the runner's default
is `~/workspace/daily-questions`, or whatever `config.json` names). That
directory is private. It is never an input to a worker, a test, a CI job, or a
demo run. A worker that needs to exercise the runner creates a new empty
temporary directory, points `GET_WHAT_YOU_WANT_ANSWERS_DIR` at it, and deletes
it when the run ends.

## Why

The runner derives the day's position from the answers file. If a worker reads
the live directory, it can see private answers, log over real answers, or
report a position that belongs to the owner rather than to the test. Isolation
keeps worker runs deterministic and keeps private answers out of logs, diffs,
receipts, and agent context.

## How

```bash
TMP_ANSWERS="$(mktemp -d)"
GET_WHAT_YOU_WANT_ANSWERS_DIR="$TMP_ANSWERS" \
  python3 flow_runner.py --date "$(TZ=America/New_York date +%F)" --status
rm -rf "$TMP_ANSWERS"
```

- Use a new directory per run. Do not reuse a directory from an earlier run.
- Never unset `GET_WHAT_YOU_WANT_ANSWERS_DIR` in a worker.
- Never point it at the live answers directory or at a copy of live answers.
- If a worker needs fixtures, write synthetic fixture answers into the fresh
  temporary directory only.

## Verification

`scripts/check-worker-isolation.sh` creates a fresh synthetic temporary
answers directory, seeds it with a synthetic sentinel answer, runs
`flow_runner.py --status` against it under an isolated fake `HOME`, and exits
`0` only when the status output proves the synthetic directory was used (the
sentinel question is reported done and the next question advances). Any other
outcome exits non-zero.

Run it from the repository root:

```bash
bash scripts/check-worker-isolation.sh
```
