"""The central SSOT spine. Read values through ssot/loader.py; see ssot/README.md.

What this is: the central SSOT spine of values and their schema.
Why it exists: each value has to live in exactly one place.
Benefits: change a value once and everything follows.
How to use it: read values through ssot/loader.py only.
One next step: read ssot/README.md.
"""
import re
from pathlib import Path

LOWEST_PYTHON = (3, 11)  # RapidFuzz, pinned in requirements.txt, needs it


def pinned_packages(root=Path(__file__).resolve().parent.parent):
    """Return (name, version) for every package in requirements.txt, the one list."""
    listed = Path(root) / "requirements.txt"
    text = listed.read_text(encoding="utf-8") if listed.exists() else ""
    return re.findall(r"^([\w-]+)==(\S+)", text, re.M)
