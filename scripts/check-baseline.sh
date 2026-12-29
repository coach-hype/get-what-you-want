#!/usr/bin/env bash
# What this is: the check that the baseline turn and dead-air numbers reproduce.
# Why it exists: a speed claim needs a number anyone can get again.
# Benefits: synthetic data only; your own answers are never read.
# How to use it: run `bash scripts/check-baseline.sh` from the repository root.
# One next step: run it after you change what it covers.
#
# COA-1405 acceptance verification: baseline turn/dead-air metrics reproduce
# from synthetic fixtures, no live answer file is read, and worker isolation
# still passes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/3] Baseline unit tests (synthetic fixtures only)"
[ -n "${SUITE_DONE:-}" ] || python3 -m unittest discover -s "$ROOT/tests" -v

echo "[2/3] Baseline snapshot reproduction"
python3 "$ROOT/baseline/measure.py" \
  --fixtures "$ROOT/baseline/fixtures" \
  --check "$ROOT/baseline/expected/baseline-metrics.json"

echo "[3/3] Worker isolation check"
[ -n "${SUITE_DONE:-}" ] || bash "$ROOT/scripts/check-worker-isolation.sh"

echo "PASS: COA-1405 baseline acceptance checks"
