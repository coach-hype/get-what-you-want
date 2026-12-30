#!/usr/bin/env python3
"""Pause reader: the one place that says an ordinary pause holds the questions.

What this is: reads the router's router-DATE.json file for a user pause or a
design pause on that date.
Why it exists: a pause used to be saved while the runner still asked the next
question. Code now holds the question.
Benefits: one state file, a missing or damaged file reads as not paused, and a
crisis hold stays separate in flow/crisis.py.
How to use:
  import pause
  if pause.held(answers_dir, date): ...
  action = pause.action()
Next step: run python3 -m unittest tests.test_meta_router.
Portable: Python 3 stdlib only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import reply_obligations as ro  # noqa: E402
from ssot import loader  # noqa: E402

OUTCOME = "paused"
REASON_USER = "user_pause"
REASON_DESIGN = "design_talk"
REASONS = (REASON_USER, REASON_DESIGN)


def _state(answers_dir, date):
    # The router's own pause file, shared with flow/crisis.py.
    path = ro.ObligationStore(answers_dir).state_dir / f"router-{date}.json"
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def held(answers_dir, date):
    """True while an ordinary pause or design pause holds this day's questions."""
    state = _state(answers_dir, date)
    return (bool(state)
            and bool(state.get("paused"))
            and state.get("pause_reason") in REASONS)


def reason(answers_dir, date):
    """The pause reason on this date, or None when no such pause is on."""
    state = _state(answers_dir, date)
    if not state or not state.get("paused"):
        return None
    value = state.get("pause_reason")
    return value if value in REASONS else None


def message():
    """The neutral line for a pause, from the SSOT."""
    return loader.load_config().wording.paused_hold


def action():
    """The one next action while an ordinary pause holds the questions."""
    return {"type": OUTCOME, "message": message()}
