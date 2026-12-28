#!/usr/bin/env bash
# What this is: the check that a test worker reads only its own temporary answers.
# Why it exists: a test must never read a real person's words.
# Benefits: safe to run on a machine that holds live data.
# How to use it: run `bash scripts/check-worker-isolation.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# Verify worker isolation: the flow runner must read a fresh synthetic
# temporary answers directory via GET_WHAT_YOU_WANT_ANSWERS_DIR and never
# read live answers.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNNER="$ROOT/flow_runner.py"
DATE="1999-01-01"

TMP_ANSWERS="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-worker-answers.XXXXXX")"
TMP_HOME="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-worker-home.XXXXXX")"
OUT="$(mktemp "${TMPDIR:-/tmp}/gwyw-worker-status.XXXXXX")"
trap 'rm -rf "$TMP_ANSWERS" "$TMP_HOME" "$OUT"' EXIT

# Synthetic sentinel answer: if the runner reads this directory, M01 is done
# and the next question is M02. Live answers are never referenced.
cat > "$TMP_ANSWERS/answers-$DATE.md" <<'EOF'
# Answers 1999-01-01

### M01 pain_tolerate — scheduled first thing, actual 08:00 ET
synthetic isolation sentinel, not a real answer
EOF

if ! HOME="$TMP_HOME" GET_WHAT_YOU_WANT_ANSWERS_DIR="$TMP_ANSWERS" \
  python3 "$RUNNER" --date "$DATE" --status > "$OUT"; then
  echo "FAIL: flow_runner.py --status exited non-zero against the synthetic answers dir" >&2
  exit 1
fi

if python3 - "$OUT" "$TMP_ANSWERS" "$TMP_HOME" <<'PY'
import json, sys
from pathlib import Path

out_path, synthetic_dir, fake_home = sys.argv[1:4]
data = json.loads(Path(out_path).read_text())

errors = []
done_morning = data["phases"][0]["done"]
if "pain_tolerate" not in done_morning:
    errors.append("synthetic sentinel answer was not read (M01 not done)")
next_q = data.get("next") or {}
if next_q.get("next_id") != "M02" or next_q.get("next_key") != "pain_complaints":
    errors.append(f"expected next M02 pain_complaints, got {next_q.get('next_id')} {next_q.get('next_key')}")
if data.get("date") != "1999-01-01":
    errors.append(f"unexpected date {data.get('date')!r}")
if list(Path(fake_home).rglob("answers-*.md")):
    errors.append("runner wrote into the fake HOME default directory")
if not (Path(synthetic_dir) / "answers-1999-01-01.md").exists():
    errors.append("synthetic answers file missing")

if errors:
    for e in errors:
        print(f"FAIL: {e}", file=sys.stderr)
    sys.exit(1)
PY
then
  echo "PASS: worker isolation verified — synthetic answers dir used: $TMP_ANSWERS"
  echo "      status read sentinel M01 pain_tolerate as done; next is M02 pain_complaints"
  exit 0
else
  echo "FAIL: status output did not prove the synthetic answers dir was used" >&2
  exit 1
fi
