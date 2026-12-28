"""Make it safe to run twice.

What this is: an add that does nothing the second time.
Why it exists: people double-click, and programs retry after a lost connection.
How to use it: python3 examples/good-habits/safe_twice.py
Next step: run your own setup script twice and see what breaks.
The real one: flow/reply_obligations.py
"""
import hashlib

todo = {}


def add(words):
    """The same words always get the same id, so a repeat finds itself."""
    key = hashlib.sha256(words.strip().lower().encode()).hexdigest()[:8]
    if key in todo:
        return "already there"
    todo[key] = words
    return "added"


print(add("Water the plants"))
print(add("Water the plants"))
print(len(todo), "item on the list")
