"""Keep each value in one place.

What this is: one settings file and the one function that reads it.
Why it exists: a value typed in two places will one day disagree with itself.
How to use it: python3 examples/good-habits/one_home.py
Next step: change "tea" below, run it again, and watch both lines change.
The real one: ssot/loader.py
"""
import json
import tempfile
from pathlib import Path

HOME = Path(tempfile.mkdtemp()) / "settings.json"
HOME.write_text(json.dumps({"drink": "tea", "cups": 2}))


def setting(name):
    """The only door. Every other function asks here."""
    return json.loads(HOME.read_text())[name]


def menu():
    return f"Today we serve {setting('drink')}."


def order():
    return f"{setting('cups')} cups of {setting('drink')}, please."


print(menu())
print(order())
