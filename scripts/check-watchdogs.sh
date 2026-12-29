#!/usr/bin/env bash
# What this is: the check that silence gets a re-prompt or a clear stop.
# Why it exists: a dead session must never look like a live one.
# Benefits: timers write no answers.
# How to use it: run `bash scripts/check-watchdogs.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1412 acceptance verification: silence is followed by a re-prompt or a
# clear stop, and watchdogs write no answer state. Synthetic answers only.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/3] Silent, speaking, paused, and unavailable-channel tests (synthetic only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest tests.test_watchdog -v

echo "[2/3] Command line: every watchdog action leaves the answers file and position alone"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-watchdog.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/home" "$TMP/answers"
export HOME="$TMP/home" GET_WHAT_YOU_WANT_ANSWERS_DIR="$TMP/answers"
unset GET_WHAT_YOU_WANT_OBLIGATIONS_DIR
DATE="1999-01-01"
RUN=(python3 "$ROOT/flow_runner.py" --date "$DATE")
DOG=(python3 "$ROOT/flow/watchdog.py" --answers-dir "$TMP/answers" --date "$DATE" --delivery-wait 0.001 --delivery-retries 1)
printf 'synthetic answer\n' > "$TMP/answer.txt"
"${RUN[@]}" --log pain_tolerate --answer-file "$TMP/answer.txt" > /dev/null
position() { "${RUN[@]}" --status | python3 -c 'import json,sys; print(json.load(sys.stdin)["next"]["next_key"])'; }
sum() { python3 -c 'import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$TMP/answers/answers-$DATE.md"; }
BEFORE="$(position) $(sum)"
SEEN=""
for command in tick tick pause tick resume; do
  SEEN="$SEEN$("${DOG[@]}" "$command" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"])') "
done
[ "$SEEN" = "redelivered escalated paused paused resumed " ] || { echo "FAIL: unexpected watchdog sequence: $SEEN" >&2; exit 1; }
[ "$BEFORE" = "$(position) $(sum)" ] || { echo "FAIL: a watchdog changed the answers file or position" >&2; exit 1; }
echo "PASS: $SEEN- answers file and position unchanged"

echo "[3/3] Registry, full test suite, baseline, and setup mirror checks"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-registry-config.sh"

echo "PASS: COA-1412 delivery and response watchdog acceptance checks"
