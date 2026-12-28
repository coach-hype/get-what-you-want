"""Fix a record by adding to it.

What this is: a diary where a correction is a new line and the old line stays.
Why it exists: when you overwrite, you lose what was said and when it changed.
How to use it: python3 examples/good-habits/add_never_erase.py
Next step: list one file in your project that gets overwritten today.
The real one: flow/repair_amend.py
"""
diary = []


def say(key, words):
    """Add a line. Nothing here ever edits or removes one."""
    diary.append((key, words))


def now(key):
    """The newest line for a key wins."""
    return [words for k, words in diary if k == key][-1]


say("goal", "Run a marathon")
say("goal", "Walk every morning")

print("now: ", now("goal"))
print("kept:", diary)
