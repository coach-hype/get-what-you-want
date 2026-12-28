"""Work out where you are from the record, not from memory.

What this is: a to-do list that finds its own place each time it starts.
Why it exists: chats end, laptops close, and both people and AI models forget.
How to use it: python3 examples/good-habits/ask_the_file.py
Next step: find a "current step" variable of yours and derive it instead.
The real one: flow_runner.py --next
"""
import tempfile
from pathlib import Path

STEPS = ["wake up", "drink water", "open the curtains"]
DONE = Path(tempfile.mkdtemp()) / "done.txt"
DONE.touch()


def next_step():
    """Read what is done. The first step that is not there is next."""
    done = DONE.read_text().splitlines()
    return next((step for step in STEPS if step not in done), None)


def finish(step):
    with DONE.open("a") as file:
        file.write(step + "\n")


print("next:", next_step())
finish("wake up")
print("next:", next_step())  # no variable was passed along; the file knew
