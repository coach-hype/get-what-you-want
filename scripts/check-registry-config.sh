#!/usr/bin/env bash
# What this is: the check of question counts, the schedule and old answer files.
# Why it exists: values belong in ssot/, never in code.
# Benefits: a typed-in time zone or a lost question fails at once.
# How to use it: run `bash scripts/check-registry-config.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1406 acceptance verification: registry counts derive and match approved
# totals, schedule lives in config not question content, old answer files parse
# unchanged, and core code has no hardcoded Eastern Time assumption.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/5] Canonical registry counts + config validation"
python3 "$ROOT/flow/registry.py"

echo "[2/5] Registry/config and dual-read unit tests (synthetic only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest discover -s "$ROOT/tests" -v

echo "[3/5] Legacy baseline snapshot + worker isolation"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-baseline.sh"

echo "[4/5] No hardcoded Eastern Time assumption in core code"
python3 - "$ROOT" <<'PY'
import re, sys
from pathlib import Path

root = Path(sys.argv[1])
files = [root / "flow_runner.py", root / "flow/registry.py", root / "flow/dialogue_state.py", root / "flow/reply_obligations.py", root / "flow/voice_adapter.py", root / "flow/playback_confirmation.py", root / "flow/watchdog.py", root / "flow/repair_amend.py", root / "flow/meta_router.py", root / "baseline" / "measure.py"]
files += sorted((root / "scripts").glob("*.py"))
patterns = [
    re.compile(r"America/New_York"),
    re.compile(r"ZoneInfo\(\s*[\"']"),
    re.compile(r"\bET\b"),
]
offenders = []
for path in files:
    text = path.read_text(encoding="utf-8")
    for pattern in patterns:
        if pattern.search(text):
            offenders.append(f"{path.relative_to(root)} matches {pattern.pattern}")
if offenders:
    for item in offenders:
        print(f"FAIL: {item}", file=sys.stderr)
    sys.exit(1)
print(f"PASS: {len(files)} core code files contain no hardcoded Eastern Time assumption")
PY

echo "[5/5] setup.html mirror byte-exact check"
TMP_MIRROR="$(mktemp "${TMPDIR:-/tmp}/gwyw-mirror-check.XXXXXX")"
trap 'rm -f "$TMP_MIRROR"' EXIT
python3 "$ROOT/scripts/mirror_setup.py" --check-only > "$TMP_MIRROR"
python3 - "$TMP_MIRROR" <<'PY'
import json, sys
from pathlib import Path
d = json.loads(Path(sys.argv[1]).read_text())
if not d.get("ok"):
    raise SystemExit("FAIL: setup mirror check did not report ok:true")
print("PASS: setup.html mirror reports ok:true with",
      len(d["verification"].get("extracted", [])), "embedded SSOT files")
PY

echo "PASS: COA-1406 registry and configuration acceptance checks"
