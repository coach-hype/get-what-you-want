#!/usr/bin/env bash
# What this is: every test and check in this repo, in one command.
# Why it exists: you and GitHub should run the same checks.
# Benefits: parts run side by side, so it takes a minute or two, and a failure names the part.
# How to use it: run `bash scripts/check-all.sh`. It needs the packages in requirements.txt, Node and uv.
#   Add `--tests` for only the unit tests, which need neither Node nor uv. GitHub runs that.
# One next step: fix the first part marked FAIL, then run it again.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
venv="$(cd "$(git rev-parse --git-common-dir)/.." && pwd)/.venv/bin"
[ -x "$venv/python3" ] && PATH="$venv:$PATH"
logs="$(mktemp -d "${TMPDIR:-/tmp}/gwyw-checks.XXXXXX")"
export logs
workers="$(python3 -c 'import os; print(min(6, os.cpu_count() or 2))')"

one() {
  name="$(printf '%s' "$1" | tr -c 'A-Za-z0-9\n' '_')"
  if bash -c "$1" > "$logs/$name.log" 2>&1; then echo "PASS  $1"
  else echo "FAIL  $1"; tail -n 40 "$logs/$name.log"; touch "$logs/failed"; fi
}
export -f one
side_by_side() { tr '\n' '\0' | xargs -0 -n1 -P "$workers" bash -c 'one "$1"' _; }

for file in tests/test_*.py; do
  echo "python3 -m unittest tests.$(basename "$file" .py)"
done | side_by_side

# The tests above have run, so the checks below skip their own copy of them.
export SUITE_DONE=1
[ "${1:-}" = --tests ] || {
  for file in scripts/check-*.sh; do
    [ "$file" = scripts/check-all.sh ] || echo "bash $file"
  done
  echo "bash scripts/pre-commit.sh"
  echo "node scripts/check-private.mjs"
  echo "python3 scripts/check_skill_safety.py"
  echo "python3 scripts/check_skill_evals.py"
  echo "python3 scripts/render_public.py --check"
  echo "python3 scripts/mirror_setup.py --check-only"
} | side_by_side

[ ! -e "$logs/failed" ] || { echo "FAILED. Each part's full output is in $logs" >&2; exit 1; }
rm -rf "$logs"
if [ "${1:-}" = --tests ]; then echo "All unit tests pass. The other checks were not run."; else echo "All checks pass."; fi
