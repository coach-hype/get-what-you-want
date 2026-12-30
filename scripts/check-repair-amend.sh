#!/usr/bin/env bash
# What this is: the check of late, stacked and partial answers.
# Why it exists: repairs must keep the original bytes.
# Benefits: you can answer late without losing your place.
# How to use it: run `bash scripts/check-repair-amend.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1413 acceptance verification: incomplete, stacked, late, and amendment
# scenarios preserve original bytes and position; history is never rewritten
# by a repair. Synthetic answers only.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/3] Repair, overflow, and amendment tests (synthetic only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest tests.test_repair_amend -v

echo "[2/3] CLI scenario: original bytes and position survive every path"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-repair.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/home" "$TMP/answers"
export HOME="$TMP/home" GET_WHAT_YOU_WANT_ANSWERS_DIR="$TMP/answers"
unset GET_WHAT_YOU_WANT_OBLIGATIONS_DIR
python3 - "$ROOT" "$TMP" <<'PY'
import hashlib, json, os, subprocess, sys
from pathlib import Path

root, tmp = Path(sys.argv[1]), Path(sys.argv[2])
answers = tmp / "answers"
env = dict(os.environ)

def run(module, *args, ok=True):
    proc = subprocess.run(
        [sys.executable, str(root / module), *args],
        env=env, capture_output=True, text=True,
    )
    if (proc.returncode == 0) != ok:
        raise SystemExit(f"FAIL: {module} {args} exit {proc.returncode}: {proc.stderr}")
    return proc

def runner(date, *args, ok=True):
    return run("flow_runner.py", "--date", date, *args, ok=ok)

def repair(date, *args, ok=True):
    return run("flow/repair_amend.py", "--answers-dir", str(answers),
               "--date", date, *args, ok=ok)

def path(date):
    return answers / f"answers-{date}.md"

def data(date):
    p = path(date)
    return p.read_bytes() if p.exists() else b""

def pos(date):
    return json.loads(repair(date, "position").stdout)["position"]

def write(name, text):
    p = tmp / name
    p.write_text(text)
    return str(p)

D = "1999-01-01"
# Incomplete: partial stays open, early log refuses with bytes and place unchanged.
runner(D, "--next")
runner(D, "--partial", "pain_tolerate", "--slot", "x", ok=False)  # refusal, no write
answer = write("m01.txt", "synthetic answer one")
runner(D, "--log", "pain_tolerate", "--answer-file", answer)
frag = write("frag.txt", "synthetic complaint one")
runner(D, "--partial", "pain_complaints", "--slot", "complaints",
        "--answer-file", frag)
before, place = data(D), pos(D)
runner(D, "--log", "pain_complaints", ok=False)
assert data(D) == before and pos(D) == place
assert pos(D)["next_key"] == "pain_complaints"
report = json.loads(repair(D, "repair-report", ok=False).stdout)
assert any(i["kind"] == "incomplete_slot" for i in report["issues"])

# Fill the rest verbatim and log; original bytes stay a prefix.
for slot, text in (("complaints", "synthetic complaint two"),
                   ("complaints", "synthetic complaint three"),
                   ("unchanged", "synthetic unchanged")):
    runner(D, "--partial", "pain_complaints", "--slot", slot,
            "--answer-file", write("f-" + slot + ".txt", text))
mid = data(D)
runner(D, "--log", "pain_complaints")
assert data(D).startswith(mid)
assert pos(D)["next_key"] == "pain_behavior"

# Late: skip and backfill an earlier question without moving current place.
runner(D, "--skip", "pain_behavior")
runner(D, "--next")
late_before, late_place = data(D), pos(D)
for slot, text in (("behavior_conclusion", "synthetic late one"),
                   ("behavior_conclusion", "synthetic late two"),
                   ("behavior_conclusion", "synthetic late three")):
    runner(D, "--partial", "pain_behavior", "--slot", slot, "--late",
            "--answer-file", write("late-" + slot + ".txt", text))
runner(D, "--log", "pain_behavior", "--late")
assert data(D).startswith(late_before)
assert pos(D) == late_place

# Stacked overflow: raw capture never writes answers or advances; applies only
# to the current question with explicit confirmation.
D2 = "1999-01-02"
extra = write("overflow.txt", "synthetic overflow candidate")
cap = json.loads(repair(D2, "capture", "--source-key", "pain_tolerate",
                        "--target-hint", "pain_tolerate",
                        "--answer-file", extra).stdout)
assert not path(D2).exists() and pos(D2)["next_key"] == "pain_tolerate"
repair(D2, "apply-capture", "--capture-id", cap["captured"],
       "--key", "pain_tolerate", ok=False)
assert not path(D2).exists()
repair(D2, "apply-capture", "--capture-id", cap["captured"],
       "--key", "pain_tolerate", "--confirm")
assert pos(D2)["next_key"] == "pain_complaints"
assert b"synthetic overflow candidate" in data(D2)

# Amendment: append-only, original bytes stay intact, place unchanged.
before, place = data(D), pos(D)
replacement = write("amend.txt", "synthetic amended answer one")
out = json.loads(repair(D, "amend", "--key", "pain_tolerate",
                        "--answer-file", replacement, "--said-file", replacement,
                        "--reason", "correct a word", "--actor", "user").stdout)
assert out["original_bytes_preserved"] and out["position_unchanged"]
assert data(D).startswith(before) and b"synthetic amended answer one" in data(D)
assert pos(D) == place
# Invalid amendment refuses with no byte change.
good = write("good.txt", "synthetic replacement")
repair(D, "amend", "--key", "not_a_key", "--answer-file", good,
       "--said-file", good, "--reason", "invalid", ok=False)
assert data(D).startswith(before)
effective = json.loads(repair(D, "effective", "--key", "pain_tolerate").stdout)
assert effective["answer"]["text"] == "synthetic amended answer one"
print("PASS: incomplete, stacked, late, and amendment paths preserved original bytes and position")
PY

echo "[3/3] Registry, full test suite, baseline, and setup mirror checks"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-registry-config.sh"

echo "PASS: COA-1413 repair, overflow, and amendment acceptance checks"
