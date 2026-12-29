#!/usr/bin/env bash
# What this is: the check that the optional web page uses the same keys as the registry.
# Why it exists: the mirror must never drift from the source or move your place.
# Benefits: a renamed question is caught right away.
# How to use it: run `bash scripts/check-space-mirror.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1407 acceptance verification: key drift between the canonical registry
# and the Space mirror contract is zero, the mirror uses the effective answer
# hash, and mirroring never advances flow position.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/3] Space mirror contract key drift check"
TMP_CONTRACT="$(mktemp "${TMPDIR:-/tmp}/gwyw-space-contract.XXXXXX")"
trap 'rm -f "$TMP_CONTRACT"' EXIT
python3 "$ROOT/flow/space_mirror.py" --check > "$TMP_CONTRACT"
python3 - "$TMP_CONTRACT" <<'PY'
import json, sys
from pathlib import Path
d = json.loads(Path(sys.argv[1]).read_text())
if not d.get("ok") or d.get("key_drift") != 0:
    raise SystemExit(f"FAIL: key drift between registry and mirror contract is not zero: {d.get('drift')}")
if d.get("authoritative") or not d.get("may_lag") or d.get("advances_flow_position"):
    raise SystemExit("FAIL: mirror contract must be non-authoritative, lagging, and never advance flow position")
print("PASS: key drift = 0 between registry",
      f"({d['registry_questions']} keys) and Space mirror contract",
      f"({d['space_fields']} fields; chat-only={len(d['chat_only_keys'])};",
      f"space-only={d['space_only_keys']})")
PY

echo "[2/3] Space mirror acceptance tests (synthetic only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest tests.test_space_mirror -v

echo "[3/3] Existing repository acceptance checks"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-registry-config.sh"

echo "PASS: COA-1407 Space mirror contract acceptance checks"
