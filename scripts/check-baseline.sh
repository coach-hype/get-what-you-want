#!/usr/bin/env bash
# COA-1405 acceptance verification: baseline turn/dead-air metrics reproduce
# from synthetic fixtures, no live answer file is read, and worker isolation
# still passes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "[1/3] Baseline unit tests (synthetic fixtures only)"
python3 -m unittest discover -s "$ROOT/tests" -v

echo "[2/3] Baseline snapshot reproduction"
python3 "$ROOT/baseline/measure.py" \
  --fixtures "$ROOT/baseline/fixtures" \
  --check "$ROOT/baseline/expected/baseline-metrics.json"

echo "[3/3] Worker isolation check"
bash "$ROOT/scripts/check-worker-isolation.sh"

echo "PASS: COA-1405 baseline acceptance checks"
