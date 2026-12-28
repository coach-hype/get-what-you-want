#!/usr/bin/env bash
# What this is: the quick checks a commit must pass.
# Why it exists: a rule nobody runs gets broken, and a misplaced page is cheapest to fix before it lands.
# Benefits: it takes a few seconds, and a refusal names the file and the fix.
# How to use it: git runs it once you run `bash scripts/install_hook.sh`. Run it by hand any time.
# One next step: do what the Fix: line says, then commit again.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
venv="$(cd "$(git rev-parse --git-common-dir)/.." && pwd)/.venv/bin"
[ -x "$venv/python3" ] && PATH="$venv:$PATH"
failed=0
# triADiC: every page in its folder, and the list of pages up to date.
python3 scripts/triadic.py . --check || failed=1
python3 scripts/check_triadic_copy.py || failed=1
# Spoken words: builder notes stay out, and no line is typed into code.
python3 scripts/check_spoken_copy.py || failed=1
# Amnesiac: every doc and code file opens with its answers. Then: each value has one home.
python3 -m unittest -q tests.test_docs_amnesiac tests.test_ssot_spine tests.test_spoken_copy || failed=1
[ "$failed" = 0 ] || { echo "COMMIT REFUSED. Fix: do what the lines above say, then commit again." >&2; exit 1; }
