#!/usr/bin/env bash
# What this is: the check that talk about the process never moves your place.
# Why it exists: a side remark must not be saved as an answer.
# Benefits: you can pause or wander and lose nothing.
# How to use it: run `bash scripts/check-meta-router.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1414 acceptance verification: position stays unchanged across status,
# skip intent, pause, change, and design-talk routing; meta talk is annotated
# and retained without filling answer slots; design talk pauses and never
# builds. Synthetic answers only.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/3] Meta/control router tests (synthetic only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest tests.test_meta_router -v

echo "[2/3] CLI scenario: position unchanged and meta retained without slots"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-meta.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/home" "$TMP/answers"
export HOME="$TMP/home" GET_WHAT_YOU_WANT_ANSWERS_DIR="$TMP/answers"
unset GET_WHAT_YOU_WANT_OBLIGATIONS_DIR
python3 - "$ROOT" "$TMP" <<'PY'
import json, os, subprocess, sys
from pathlib import Path

root, tmp = Path(sys.argv[1]), Path(sys.argv[2])
answers = tmp / "answers"
env = dict(os.environ)
DATE = "1999-01-01"

def run(module, *args, ok=True):
    proc = subprocess.run([sys.executable, str(root / module), *args],
                          env=env, capture_output=True, text=True)
    if (proc.returncode == 0) != ok:
        raise SystemExit(f"FAIL: {module} {args} exit {proc.returncode}: {proc.stderr}")
    return proc

def runner(*args, ok=True):
    return run("flow_runner.py", "--date", DATE, *args, ok=ok)

def meta(*args, ok=True):
    return run("flow/meta_router.py", "--answers-dir", str(answers),
               "--date", DATE, *args, ok=ok)

def write(name, text):
    p = tmp / name
    p.write_text(text)
    return str(p)

def data():
    p = answers / f"answers-{DATE}.md"
    return p.read_bytes() if p.exists() else b""

def pos():
    return json.loads(run("flow/repair_amend.py", "--answers-dir", str(answers),
                          "--date", DATE, "position").stdout)["position"]

runner("--next")
runner("--log", "pain_tolerate", "--answer-file", write("m01.txt", "synthetic answer one"))
runner("--partial", "pain_complaints", "--slot", "complaints",
        "--answer-file", write("frag.txt", "synthetic complaint one"))
before, start = data(), pos()
assert start["next_key"] == "pain_complaints"
for i, phrase in enumerate((
    "what's left?",
    "skip",
    "pause",
    "change that",
    "design talk",
    "what does this question mean?",
)):
    result = json.loads(meta("route", "--utterance-file", write(f"u{i}.txt", phrase)).stdout)
    assert result["position_unchanged"], (phrase, result)
    assert not result["answer_written"], phrase
    assert not result["fills_answer_slot"], phrase
    assert not result["build_authorized"], phrase
    assert pos() == start, phrase
    assert data() == before, phrase
records = json.loads(meta("records").stdout)
assert len(records["records"]) >= 6
assert any(r["utterance"] == "what does this question mean?" for r in records["records"])
design = [r for r in records["records"] if r["intent"] == "design_talk"][-1]
assert design["design_talk"] and design["flow_paused"] and not design["builds_authorized"]
# Answer text routes as an answer candidate and is not retained as meta.
answer = json.loads(meta("route", "--utterance-file",
                         write("ans.txt", "I feel stuck today")).stdout)
assert answer["intent"] == "answer" and not answer["annotated"]
assert pos() == start and data() == before
# Resume clears design pause; explicit skip execution calls the runner only when commanded.
resumed = json.loads(meta("route", "--utterance-file", write("resume.txt", "resume"),
                          "--execute").stdout)
assert not resumed["flow_paused"] and resumed["position_unchanged"]
skipped = json.loads(meta("route", "--utterance-file", write("skip.txt", "skip pain_complaints"),
                          "--execute").stdout)
assert skipped["executed"] and pos()["next_key"] == "pain_behavior"
print("PASS: position unchanged across status/skip/pause/change/design; meta retained without filling slots")
PY

echo "[3/3] Registry, full test suite, baseline, and setup mirror checks"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-registry-config.sh"

echo "PASS: COA-1414 meta and control router acceptance checks"
