#!/usr/bin/env python3
"""Crisis check: the one place that decides help comes before the next question.

What this is: the check every typed or spoken answer passes through, and the
hold that keeps the next question back after a match.
Why it exists: the help text used to appear only when an assistant remembered
to ask for it. Code does not forget.
Benefits: the same help on every route, the person's words still saved, and no
question, nudge or to-do on top of a hard moment.
How to use:
  import crisis
  if crisis.has_phrase(text): crisis.hold(answers_dir, date)
  action = crisis.action()      # the only thing to say
The hold ends when the person says resume, or the next day.
From a shell, when the person used words the phrase list does not know:
  python3 flow/crisis.py hold
It holds today's questions and prints the one thing to say.
Phrases, help text and contacts live in ssot/config.example.json.
Next step: run python3 -m unittest tests.test_crisis
"""
import argparse
import json
import os
import sys
import uuid
from datetime import timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import clock  # noqa: E402
import reply_obligations as ro  # noqa: E402
from ssot import loader  # noqa: E402

CURLY_QUOTES = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
})
REASON = "crisis"
OUTCOME = "crisis_help"


def plain(text):
    """Casefolded text with straight quotes and one space between words."""
    return " ".join(text.translate(CURLY_QUOTES).casefold().split())


def has_phrase(text):
    """True when any crisis phrase appears in the text, ignoring quotes and case."""
    if not text:
        return False
    words = plain(text)
    return any(plain(phrase) in words
               for phrase in loader.load_config().playbook.crisis_phrases)


def help_text():
    return loader.load_config().playbook.crisis_protocol


def action():
    """The one next action while help comes first."""
    return {"type": "crisis", "message": help_text()}


def _path(answers_dir, date):
    # The router's own pause file, so "resume" ends this hold too.
    return ro.ObligationStore(answers_dir).state_dir / f"router-{date}.json"


def held(answers_dir, date):
    """True while this day's questions wait after a crisis match."""
    try:
        state = json.loads(_path(answers_dir, date).read_text("utf-8"))
    except (OSError, ValueError):
        return False
    return bool(state.get("paused")) and state.get("pause_reason") == REASON


def _write(answers_dir, date, paused):
    path = _path(answers_dir, date)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp")
    now = clock.now(timezone.utc).replace(microsecond=0).isoformat()
    tmp.write_text(json.dumps({"paused": paused, "updated_at": now,
                               "pause_reason": REASON if paused else None}) + "\n", "utf-8")
    os.replace(tmp, path)


def hold(answers_dir, date):
    """Hold this day's questions. A disk problem never blocks the help text."""
    try:
        _write(answers_dir, date, True)
    except OSError as exc:
        print(f"WARNING: the hold was not saved ({exc}). Say the help text and "
              "ask nothing. Fix: make the answers folder writable.", file=sys.stderr)


def release(answers_dir, date):
    """End a crisis hold, and only a crisis hold."""
    if held(answers_dir, date):
        _write(answers_dir, date, False)


def main(argv=None):
    """Hold the day's questions and print the help text, whatever words were used."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("hold",))
    parser.add_argument("--answers-dir", help="answers directory holding state")
    parser.add_argument("--date", help="YYYY-MM-DD; today when left out")
    args = parser.parse_args(argv)
    date = args.date or clock.now(ZoneInfo(loader.load_config().timezone)).date().isoformat()
    hold(ro.resolve_answers_dir(args.answers_dir), date)
    print(json.dumps({"kind": REASON, "say": help_text(), "next_action": action()}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
