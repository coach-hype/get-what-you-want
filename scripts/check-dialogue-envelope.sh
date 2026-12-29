#!/usr/bin/env bash
# What this is: the check of the turn data the runner hands the host.
# Why it exists: the host must get exact question wording in a readable shape.
# Benefits: a wording change is caught before anyone hears it.
# How to use it: run `bash scripts/check-dialogue-envelope.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1408 acceptance verification: turn envelope and composer emit
# machine-readable turn data through dialogue state while existing outputs
# remain valid, and exact question wording matches ssot/registry.json.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/4] Dialogue state / turn composer registry wording bindings"
TMP_BINDINGS="$(mktemp "${TMPDIR:-/tmp}/gwyw-dialogue-bindings.XXXXXX")"
trap 'rm -f "$TMP_BINDINGS"' EXIT
python3 "$ROOT/flow/dialogue_state.py" --check > "$TMP_BINDINGS"
python3 - "$TMP_BINDINGS" <<'PY'
import json, sys
from pathlib import Path
d = json.loads(Path(sys.argv[1]).read_text())
if not d.get("ok") or not d.get("exact_registry_match"):
    raise SystemExit("FAIL: dialogue composer wording bindings are not exact against ssot/registry.json")
if d.get("question_count") != 30 or len(d.get("bindings", {})) != 30:
    raise SystemExit("FAIL: expected 30 exact question wording bindings")
print("PASS: 30 question wording bindings match ssot/registry.json exactly")
PY

echo "[2/4] Turn envelope and composer acceptance tests (synthetic only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest tests.test_dialogue_turn -v

echo "[3/4] Every outcome carries acknowledgement, progress, one next action"
TMP_ISO="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-dialogue-check.XXXXXX")"
trap 'rm -rf "$TMP_ISO" "$TMP_BINDINGS"' EXIT
python3 - "$ROOT" "$TMP_ISO" <<'PY'
import json, os, subprocess, sys, tempfile
from pathlib import Path

root = Path(sys.argv[1])
work = Path(sys.argv[2])
answers = work / "answers"
answers.mkdir()
sys.path[:0] = [str(root), str(root / "flow")]
from ssot import loader
config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE, root)))
config["timezone"] = "Europe/London"
config["timezone_label"] = "GMT"
config["paths"]["answers_dir"] = str(answers)
config_path = work / loader.LOCAL_CONFIG_NAME
config_path.write_text(json.dumps(config), encoding="utf-8")
env = dict(os.environ)
env["HOME"] = str(work / "fake-home")
env["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(answers)
env["GET_WHAT_YOU_WANT_CONFIG"] = str(config_path)

def run(*args):
    proc = subprocess.run(
        [sys.executable, str(root / "flow_runner.py"), *args],
        env=env, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise SystemExit(f"FAIL: runner refused {args}: {proc.stderr}")
    return json.loads(proc.stdout)

def check(payload, expected_turn):
    envelope = payload.get("turn_envelope")
    if not isinstance(envelope, dict):
        raise SystemExit("FAIL: missing turn_envelope")
    if envelope.get("turn") != expected_turn:
        raise SystemExit(f"FAIL: expected turn {expected_turn}, got {envelope.get('turn')}")
    ack = envelope.get("acknowledgement")
    if not isinstance(ack, dict) or not ack.get("code") or not ack.get("message"):
        raise SystemExit(f"FAIL: {expected_turn} outcome missing acknowledgement")
    progress = envelope.get("progress")
    if not isinstance(progress, dict):
        raise SystemExit(f"FAIL: {expected_turn} outcome missing progress")
    if (
        progress.get("completed_questions", 0)
        + progress.get("remaining_questions", 0)
        != progress.get("total_questions")
    ):
        raise SystemExit(f"FAIL: {expected_turn} progress counts do not add up")
    action = envelope.get("next_action")
    if not isinstance(action, dict) or not action.get("type"):
        raise SystemExit(f"FAIL: {expected_turn} outcome missing single next_action")
    if envelope.get("dialogue_state") != payload.get("dialogue_state"):
        raise SystemExit(f"FAIL: {expected_turn} envelope/state mismatch")
    return envelope

answer_file = work / "answer.txt"
answer_file.write_text("synthetic envelope check answer", encoding="utf-8")
check(run("--date", "2026-12-27", "--next"), "next")
check(run("--date", "2026-12-27", "--status"), "status")
check(run("--date", "2026-12-27", "--log", "pain_tolerate",
          "--actual-at", "07:40", "--answer-file", str(answer_file)), "log")
fragment = work / "fragment.txt"
fragment.write_text("synthetic envelope check fragment", encoding="utf-8")
partial = run("--date", "2026-12-27", "--partial", "pain_complaints",
              "--slot", "complaints", "--actual-at", "08:00",
              "--answer-file", str(fragment))
envp = check(partial, "partial")
if envp["next_action"]["type"] != "ask":
    raise SystemExit("FAIL: incomplete partial should ask remaining slots")
check(run("--date", "2026-12-27", "--skip", "pain_complaints"), "skip")
check(run("--date", "2026-12-27", "--nudge"), "nudge")
check(run("--date", "2026-12-27", "--nudge"), "nudge")
print("PASS: next/status/log/partial/skip/nudge outcomes carry ack, progress, one next_action")
PY

echo "[4/4] Existing repository acceptance checks"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-registry-config.sh"

echo "PASS: COA-1408 dialogue turn envelope and composer acceptance checks"
