#!/usr/bin/env bash
# What this is: a scan of all the Python for likely mistakes, with ruff.
# Why it exists: an unused name or a hidden typo is easier for a tool to spot than for a person.
# Benefits: it takes a second, and the version is fixed so everyone sees the same result.
# How to use it: run `bash scripts/check-lint.sh` from anywhere. It needs uv.
# One next step: fix the line it names, then run it again.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
uvx --from "$(grep '^ruff==' requirements-dev.txt)" ruff check --no-cache .
