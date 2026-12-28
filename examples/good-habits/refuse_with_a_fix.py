"""When you say no, say what to do.

What this is: an error with three parts: what failed, why, and the one fix.
Why it exists: "invalid input" leaves the reader stuck at the worst moment.
How to use it: python3 examples/good-habits/refuse_with_a_fix.py
Next step: rewrite one error message in your project this way.
The real one: flow_runner.py, refuse()
"""


def refusal(what, why, fix):
    return ValueError(f"REFUSED: {what}. Why: {why}. Fix: {fix}.")


def book(day):
    """Book a day off."""
    days = ("sat", "sun")
    if day not in days:
        raise refusal(f"cannot book {day!r}", "days off are on the weekend",
                      f"use one of {', '.join(days)}")
    return f"booked {day}"


print(book("sat"))
try:
    book("someday")
except ValueError as error:
    print(error)
