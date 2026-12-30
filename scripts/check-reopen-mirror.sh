#!/usr/bin/env bash
# What this is: the check of reopening and amending an answer.
# Why it exists: a fix must never rewrite history.
# Benefits: your first words are always kept.
# How to use it: run `bash scripts/check-reopen-mirror.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1415 acceptance verification: reopen refusal and success, slot-drop
# amendment guard, mirror effective hash matching effective answer state, and
# end-to-end repair/meta/runner/mirror position integrity. Synthetic only.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/3] Reopen, mirror effective hash, and integration tests (synthetic only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest tests.test_reopen_mirror tests.test_repair_amend tests.test_space_mirror -v

echo "[2/3] CLI scenario: reopen refusal/success, effective mirror hash, position integrity"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-reopen.XXXXXX")"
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
DATE = "1999-01-01"

def run(module, *args, ok=True):
    proc = subprocess.run([sys.executable, str(root / module), *args],
                          env=env, capture_output=True, text=True)
    if (proc.returncode == 0) != ok:
        raise SystemExit(f"FAIL: {module} {args} exit {proc.returncode}: {proc.stderr}")
    return proc

def runner(*args, ok=True):
    return run("flow_runner.py", "--date", DATE, *args, ok=ok)

def ra(*args, ok=True):
    return run("flow/repair_amend.py", "--answers-dir", str(answers),
               "--date", DATE, *args, ok=ok)

def meta(*args, ok=True):
    return run("flow/meta_router.py", "--answers-dir", str(answers),
               "--date", DATE, *args, ok=ok)

def write(name, text):
    p = tmp / name
    p.write_text(text)
    return str(p)

def path():
    return answers / f"answers-{DATE}.md"

def data():
    return path().read_bytes() if path().exists() else b""

def state():
    return json.loads(ra("effective").stdout)

def plan():
    return json.loads(run("flow/space_mirror.py", "--answers-file", str(path())).stdout)

runner("--next")
runner("--log", "pain_tolerate", "--answer-file", write("m01.txt", "synthetic original answer"))
before = data()
# Reopen refusal: no answer for M02 yet, and missing reason; bytes unchanged.
ra("reopen", "--key", "pain_complaints", "--reason", "none", ok=False)
ra("reopen", "--key", "pain_tolerate", "--reason", "", ok=False)
assert data() == before
# Reopen success: question opens again and runner asks exact wording.
opened = json.loads(ra("reopen", "--key", "pain_tolerate",
                       "--reason", "correct answer", "--actor", "user").stdout)
assert opened["question_open"] and opened["next_key"] == "pain_tolerate"
assert data().startswith(before)
nxt = json.loads(runner("--next").stdout)
assert nxt["next_key"] == "pain_tolerate"
# Meta design talk leaves place unchanged and never builds.
pos_open = state()["position"]
design = json.loads(meta("route", "--utterance-file",
                         write("design.txt", "design talk")).stdout)
assert design["flow_paused"] and not design["build_authorized"]
assert state()["position"] == pos_open
meta("route", "--utterance-file", write("resume.txt", "resume"), "--execute")
# Complete a slot question, then a slot-dropping amendment refuses until reopened.
runner("--log", "pain_tolerate", "--answer-file", write("m01b.txt", "synthetic corrected answer"))
for part in ("synthetic complaint one", "synthetic complaint two", "synthetic complaint three"):
    runner("--partial", "pain_complaints", "--slot", "complaints", "--late",
           "--answer-file", write("p.txt", part))
runner("--partial", "pain_complaints", "--slot", "unchanged", "--late",
       "--answer-file", write("u.txt", "synthetic unchanged"))
runner("--log", "pain_complaints", "--late")
before2 = data()
short = write("short.txt", "[complaints]\nsynthetic complaint one\n\n[unchanged]\nsynthetic unchanged")
refused = ra("amend", "--key", "pain_complaints", "--answer-file", short,
             "--said-file", short, "--reason", "shorten", ok=False)
assert "drop required slots below minimum" in refused.stderr
assert data() == before2
ra("reopen", "--key", "pain_complaints", "--reason", "refill complaint", "--actor", "user")
amended = json.loads(ra("amend", "--key", "pain_complaints", "--answer-file", short,
                        "--said-file", short,
                        "--reason", "shorten after reopen", "--actor", "user").stdout)
assert amended["question_open"] and "need 2 more complaints" in amended["slot_progress"]["remaining_text"]
assert data().startswith(before2)
st = state()
assert "pain_complaints" in st["position"]["open_keys"]
assert st["position"]["next_key"] == "pain_complaints"
# Mirror effective hash matches effective answer state after amendment.
pl = plan()
assert pl["effective_answer_state_sha256"] == st["effective_answer_state_sha256"]
assert pl["mirror_effective_hash_matches_state"]
assert not pl["authoritative"] and not pl["advances_flow_position"] and not pl["writes_answers_file"]
item = next(i for i in pl["items"] if i["questionKey"] == "pain_complaints")
eff = next(a for a in st["answers"] if a["key"] == "pain_complaints")
assert item["effective_answer_sha256"] == eff["effective_sha256"]
assert item["answer"] == eff["text"]
# Position integrity across runner, repair, meta, and mirror.
assert state()["position"]["next_key"] == "pain_complaints"
status = json.loads(runner("--status").stdout)
assert status["next"]["next_key"] == "pain_complaints"
assert json.loads(meta("status").stdout)["position"]["next_key"] == "pain_complaints"
print("PASS: reopen refusal/success, mirror effective hash equals effective state, position integrity across surfaces")
PY

echo "[3/3] Registry, full test suite, baseline, and setup mirror checks"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-registry-config.sh"

echo "PASS: COA-1415 reopen and effective mirror acceptance checks"
