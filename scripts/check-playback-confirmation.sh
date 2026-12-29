#!/usr/bin/env bash
# What this is: the check that a question counts only when it reached you.
# Why it exists: a question nobody heard was never asked.
# Benefits: a cancelled turn comes back the same.
# How to use it: run `bash scripts/check-playback-confirmation.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1411 acceptance verification: a turn is satisfied only with proof of
# receipt, and resuming after a cancel brings back the same owed turn.
# Synthetic answers only.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/3] Playback confirmation, fallback, and resume tests (synthetic only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest tests.test_playback_confirmation -v

echo "[2/3] Command line: owed, refused without proof, then satisfied"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-playback.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/home" "$TMP/answers"
export HOME="$TMP/home" GET_WHAT_YOU_WANT_ANSWERS_DIR="$TMP/answers"
unset GET_WHAT_YOU_WANT_OBLIGATIONS_DIR
DATE="1999-01-01"
PC=(python3 "$ROOT/flow/playback_confirmation.py" --answers-dir "$TMP/answers" --date "$DATE")
python3 "$ROOT/flow_runner.py" --date "$DATE" --next > /dev/null
read -r OID SHA < <("${PC[@]}" owed | python3 -c '
import json, sys
d = json.load(sys.stdin)
assert d["satisfied"] is False, d
print(d["owed"][0]["obligation_id"], d["owed"][0]["text_sha256"])')
if "${PC[@]}" confirm --obligation-id "$OID" --channel text --text-sha256 "$SHA" 2> /dev/null; then
  echo "FAIL: a send with no message id was accepted as proof" >&2
  exit 1
fi
"${PC[@]}" owed | python3 -c 'import json,sys; assert json.load(sys.stdin)["satisfied"] is False'
"${PC[@]}" confirm --obligation-id "$OID" --channel text --message-id m1 --text-sha256 "$SHA" > /dev/null
"${PC[@]}" owed | python3 -c 'import json,sys; assert json.load(sys.stdin)["satisfied"] is True'
echo "PASS: unproven send stayed owed; proven send satisfied the turn"

echo "[3/3] Registry, full test suite, baseline, and setup mirror checks"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-registry-config.sh"

echo "PASS: COA-1411 playback confirmation and channel fallback acceptance checks"
