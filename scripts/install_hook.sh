#!/usr/bin/env bash
# What this is: turns on the quick checks for every commit in this copy of the project.
# Why it exists: git does not carry hooks along when you clone, so each copy turns them on once.
# Benefits: one command. The checks stay in scripts/pre-commit.sh, so they update with the project.
# How to use it: run `bash scripts/install_hook.sh`. Running it twice does no harm.
# One next step: commit something. The checks run first.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
hook="$(git rev-parse --git-common-dir)/hooks/pre-commit"
wanted='#!/usr/bin/env bash
# Written by scripts/install_hook.sh. The checks live in scripts/pre-commit.sh.
cd "$(git rev-parse --show-toplevel)"
[ -f scripts/pre-commit.sh ] || exit 0
exec bash scripts/pre-commit.sh'
if [ -f "$hook" ] && [ "$(cat "$hook")" = "$wanted" ]; then
  echo "Already on: $hook"
else
  if [ -f "$hook" ]; then
    mv "$hook" "$hook.before-$(date +%Y%m%d%H%M%S)"
    echo "Kept your old hook next to the new one."
  fi
  mkdir -p "$(dirname "$hook")"
  printf '%s\n' "$wanted" > "$hook"
  chmod +x "$hook"
  echo "On: $hook"
fi
used="$(git rev-parse --git-path hooks)"
if [ ! "$used" -ef "$(dirname "$hook")" ]; then
  echo "Note: this computer sends git hooks to $used. The checks run only if the pre-commit there calls the project's own hook."
fi
