#!/usr/bin/env bash
# What this is: the check that every accepted input gets exactly one reply.
# Why it exists: a crash must not eat the reply you are owed.
# Benefits: no lost turns and no double turns.
# How to use it: run `bash scripts/check-reply-obligations.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1409 acceptance verification: durable reply obligations, outbox,
# reconciler, delivery gate, and fallback delivery recover every owed turn
# exactly once in effect without rolling back answers.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/3] Reply obligation acceptance tests (synthetic only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest tests.test_reply_obligations -v

echo "[2/3] Kill-after-commit recovery and duplicate-hook CLI check"
TMP_ISO="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-obligations-check.XXXXXX")"
trap 'rm -rf "$TMP_ISO"' EXIT
python3 - "$ROOT" "$TMP_ISO" <<'PY'
import hashlib, json, os, subprocess, sys
from pathlib import Path

root = Path(sys.argv[1])
work = Path(sys.argv[2])
answers = work / "answers"
answers.mkdir()
sys.path[:0] = [str(root), str(root / "flow")]
from ssot import loader
config = json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE, root))
config["timezone"] = "Europe/London"
config["timezone_label"] = "GMT"
config["paths"]["answers_dir"] = str(answers)
config_path = work / loader.LOCAL_CONFIG_NAME
config_path.write_text(json.dumps(config), encoding="utf-8")
env = dict(os.environ)
env["HOME"] = str(work / "fake-home")
env["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(answers)
env["GET_WHAT_YOU_WANT_CONFIG"] = str(config_path)
env.pop("GET_WHAT_YOU_WANT_OBLIGATIONS_DIR", None)

# Synthetic commit already in the answers file with no state: models a
# process killed immediately after the answers-file commit.
answers_file = answers / "answers-2026-12-27.md"
answers_file.write_text(
    "# Answers 2026-12-27\n"
    "### M01 pain_tolerate — scheduled first thing GMT, actual "
    "2026-12-27T07:40:00+00:00 Europe/London\n"
    "synthetic crash recovery answer\n",
    encoding="utf-8",
)
before = answers_file.read_bytes()
before_hash = hashlib.sha256(before).hexdigest()

def run(*args):
    proc = subprocess.run(
        [sys.executable, str(root / "flow/reply_obligations.py"), *args],
        env=env, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise SystemExit(f"FAIL: flow/reply_obligations.py {args} refused: {proc.stderr}")
    return json.loads(proc.stdout)

report = run("reconcile")
if not report["ok"] or report["receipts_recovered"] != 1:
    raise SystemExit(f"FAIL: recovery did not rebuild one commit receipt: {report}")
if report["delivered"] != 1 or report["effects_total"] != 1:
    raise SystemExit(f"FAIL: owed turn was not delivered exactly once: {report}")
if not report["answers_unchanged"]:
    raise SystemExit("FAIL: reconciliation reported changed answer bytes")
if answers_file.read_bytes() != before or hashlib.sha256(answers_file.read_bytes()).hexdigest() != before_hash:
    raise SystemExit("FAIL: answer rollback occurred during obligation recovery")

snapshot = run("outbox")
if len(snapshot["obligations"]) != 1 or len(snapshot["outbox"]) != 1 or len(snapshot["effects"]) != 1:
    raise SystemExit(f"FAIL: unexpected obligation/outbox/effect counts: {snapshot}")
obligation = snapshot["obligations"][0]
envelope = obligation["reply"]["turn_envelope"]
if obligation["reply_kind"] != "confirmation" or envelope["outcome"] != "answer_logged":
    raise SystemExit("FAIL: recovered reply is not the owed confirmation")
if envelope["next_action"]["type"] != "ask" or envelope["next_action"]["key"] != "pain_complaints":
    raise SystemExit("FAIL: recovered reply did not name the next exact question")

first = run("hook")
second = run("hook")
if first["effects_total"] != 1 or second["effects_total"] != 1:
    raise SystemExit("FAIL: duplicate hook created a second delivery effect")
if answers_file.read_bytes() != before:
    raise SystemExit("FAIL: hook delivery modified the answers file")
print("PASS: kill-after-commit and duplicate hooks recover the owed turn exactly once")
print("PASS: no answer rollback during obligation recovery (sha256 unchanged)")
PY

echo "[3/3] Existing repository acceptance checks"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-registry-config.sh"

echo "PASS: COA-1409 reply obligations and reconciliation acceptance checks"
