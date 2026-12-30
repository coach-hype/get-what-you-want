#!/usr/bin/env bash
# What this is: the check for the test lab in test-lab/.
# Why it exists: the lab is Node, so the Python tests do not reach it.
# Benefits: a lab rule that stops working is caught before you trust a result.
# How to use it: run `bash scripts/check-test-lab.sh`. It needs Node 18 or newer. It calls no judge and costs nothing.
# One next step: fix the first failing case it names, then run it again.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../test-lab"
lab=examples/customer-lab
node --test test/customer-lab.test.mjs
node scripts/customer-lab/ledger.mjs check --lab "$lab"
node scripts/customer-lab/panel.mjs --lab "$lab" --test "$lab/tests/demo-notes/hero.json"
