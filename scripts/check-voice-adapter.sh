#!/usr/bin/env bash
# What this is: the check of waiting, interrupting and playback for voice.
# Why it exists: an old prompt must never play over you.
# Benefits: voice bugs show up without a microphone.
# How to use it: run `bash scripts/check-voice-adapter.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1410 acceptance verification: voice endpointing, playback-finished
# handling, cancel/requeue behavior, barge-in generation handling, and
# explicit liveness keep zero stale plays and leave core dialogue state
# untouched.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/4] Voice adapter barge-in matrix (zero stale plays + resume)"
TMP_MATRIX="$(mktemp "${TMPDIR:-/tmp}/gwyw-voice-matrix.XXXXXX")"
trap 'rm -f "$TMP_MATRIX"' EXIT
python3 "$ROOT/flow/voice_adapter.py" --check > "$TMP_MATRIX"
python3 - "$TMP_MATRIX" <<'PY'
import json, sys
from pathlib import Path
d = json.loads(Path(sys.argv[1]).read_text())
if not d.get("ok"):
    raise SystemExit(f"FAIL: voice adapter matrix did not pass: {d}")
if d.get("stale_plays") != 0 or not d.get("zero_stale_plays"):
    raise SystemExit(f"FAIL: stale plays observed: {d.get('stale_plays')}")
if not d.get("resume_ok"):
    raise SystemExit("FAIL: cancel/requeue resume behavior failed")
if not d.get("core_dialogue_state_untouched"):
    raise SystemExit("FAIL: voice adapter mutated core dialogue state")
if d.get("cases_passed") != d.get("case_count"):
    raise SystemExit("FAIL: not every barge-in matrix case passed")
print(
    f"PASS: {d['cases_passed']}/{d['case_count']} matrix cases passed, "
    f"stale_plays={d['stale_plays']}, resume_ok=true, "
    f"core_dialogue_state_untouched=true"
)
PY

echo "[2/4] Voice adapter acceptance tests (synthetic only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest tests.test_voice_adapter -v

echo "[3/4] Route-disabled liveness is explicit and never silently off"
python3 - "$ROOT" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
sys.path[:0] = [str(root), str(root / "flow")]
import registry as registry_mod
import voice_adapter as va
registry = registry_mod.load_registry(root)
adapter = va.VoiceAdapter(
    registry=registry,
    route_enabled=False,
    route_disabled_reason="acceptance_route_disabled",
)
live = adapter.liveness()
if not live["alive"] or not live["liveness_enabled"]:
    raise SystemExit(f"FAIL: route disable silently disabled liveness: {live}")
if live["status"] != "degraded" or live["route_enabled"]:
    raise SystemExit(f"FAIL: route disable not reported explicitly: {live}")
if "acceptance_route_disabled" not in (live.get("warning") or ""):
    raise SystemExit(f"FAIL: route disable warning missing reason: {live}")
beat = adapter.handle_event({"type": "heartbeat", "timestamp_ms": 42})
if not beat["payload"]["liveness"]["alive"]:
    raise SystemExit("FAIL: heartbeat liveness died with route disabled")
print("PASS: route disabled -> alive=true, liveness_enabled=true, status=degraded, warning explicit")
PY

echo "[4/4] Existing repository acceptance checks"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-registry-config.sh"

echo "PASS: COA-1410 voice endpointing and barge-in acceptance checks"
