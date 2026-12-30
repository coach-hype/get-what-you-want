"""One clock: the only place the program asks what time it is.

What this is: `now(tz)`, used by every file in flow/ and by flow_runner.py.
Why it exists: a dozen files each read the computer's clock, so no test could
play tomorrow, or a missed week, without waiting for it.
Benefits: one setting moves the whole program to any moment.
How to use:
  import clock
  clock.now(tz)
Set GET_WHAT_YOU_WANT_NOW to a time with its offset, such as
2027-01-02T08:00:00-05:00, in tests only. Leave it unset for real check-ins.
Next step: run python3 -m unittest tests.test_clock
"""
import os
import sys
from datetime import datetime

NOW_ENV = "GET_WHAT_YOU_WANT_NOW"


def now(tz):
    """Return the time in tz: the real one, or the one a test set."""
    text = os.environ.get(NOW_ENV)
    if not text:
        return datetime.now(tz)
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        moment = None
    if moment is None or moment.tzinfo is None:
        sys.exit(f"REFUSED: {NOW_ENV} is not a time with an offset: {text!r}. "
                 "Why: a wrong time would file answers under the wrong day. "
                 f"Fix: unset {NOW_ENV}, or write it like 2027-01-02T08:00:00-05:00.")
    return moment.astimezone(tz)
