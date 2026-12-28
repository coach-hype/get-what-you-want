"""Say "saved" only after you have checked.

What this is: a save that reads the file back before it reports success.
Why it exists: "saved" is a promise, and a program can make it too early.
How to use it: python3 examples/good-habits/receipt_first.py
Next step: use save() in place of your next write_text().
The real one: flow_runner.py, log_answer()
"""
import hashlib
import tempfile
from pathlib import Path


def save(path, words):
    """Write, read back, compare, and only then return a receipt."""
    path.write_text(words, "utf-8")
    found = path.read_text("utf-8")
    if found != words:
        raise OSError(f"{path} does not hold what was written")
    return hashlib.sha256(found.encode()).hexdigest()[:8]


note = Path(tempfile.mkdtemp()) / "note.txt"
print("saved, receipt", save(note, "Call the dentist."))
