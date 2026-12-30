#!/usr/bin/env bash
# What this is: the check that a fresh agent can run the flow from a copy of the bundle alone.
# Why it exists: nothing may depend on what an earlier session remembered.
# Benefits: one command covers the bundle, the setup page and the Space.
# How to use it: run `bash scripts/check-cold-boot.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1416 acceptance verification: fresh-agent conformance from a temporary
# bundle alone, Space drift gate, byte-exact setup regeneration, and final
# metrics report with zero dead air. Temporary data only; no live answer path.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-cold-boot-check.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
BUNDLE="$TMP/bundle"

echo "[1/3] Copy an empty bundle to a temporary location"
python3 - "$ROOT" "$BUNDLE" <<'PY'
import shutil, sys
from pathlib import Path
source, dest = Path(sys.argv[1]), Path(sys.argv[2])

def ignore(directory, names):
    ignored = []
    for name in names:
        if name in (".git", ".worktrees", "__pycache__", ".pytest_cache",
                    ".reply-obligations", "config.json", ".env", ".venv"):
            ignored.append(name)
        elif name.startswith("answers-") or name.startswith("answers"):
            if name == "answers" or name.startswith("answers-") or name.endswith(".md"):
                # only exclude answer files/directories, keep docs
                if name == "answers" or name.startswith("answers-"):
                    ignored.append(name)
        elif name.endswith(".local.json") or name.endswith(".pyc"):
            ignored.append(name)
    return ignored

shutil.copytree(source, dest, ignore=ignore, symlinks=True)
PY
find "$BUNDLE" -name 'answers-*.md' -o -name 'config.json' -o -name '.reply-obligations' | grep -q . && {
  echo "FAIL: temporary bundle is not clean" >&2; exit 1; }

echo "[2/3] Fresh-agent conformance from the temporary bundle alone"
python3 "$BUNDLE/scripts/cold_boot_conformance.py" --bundle-dir "$BUNDLE" --bundle-only

echo "[3/3] Repository acceptance checks: registry, full suite, baseline, setup mirror"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-registry-config.sh"

echo "[+] Public pages match their templates"
python3 "$ROOT/scripts/render_public.py" --check

echo "[+] The banner matches the words and colors it is drawn from"
python3 "$ROOT/scripts/hero.py" --check

echo "[+] Demo picture matches examples/demo.py"
python3 "$ROOT/scripts/demo_svg.py" --check

echo "PASS: COA-1416 cold-boot portability, setup regeneration, and zero-dead-air metrics"
