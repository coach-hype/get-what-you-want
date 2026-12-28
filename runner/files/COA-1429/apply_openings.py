"""One-time step for COA-1429: give older docs the five opening lines.

Usage: python3 runner/files/COA-1429/apply_openings.py
Reads openings.json beside this file. Running it twice changes nothing.
Next step: python3 -m unittest tests.test_docs_amnesiac -v
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = re.compile(r"^(?:> )?\*\*(What this is|Why it exists|Benefits|How to use it|"
                 r"Next step|One next step):\*\*")
FIRST_LINES = 30


def main():
    """Rewrite each listed doc's opening."""
    data = json.loads((HERE / "openings.json").read_text("utf-8"))
    for name, texts in data["docs"].items():
        path = ROOT / name
        lines = path.read_text("utf-8").split("\n")
        title = next(n for n, line in enumerate(lines) if line.startswith("# "))
        end = title + FIRST_LINES
        rest = [line for line in lines[title + 1:end] if not OLD.match(line)]
        while rest and not rest[0].strip():
            rest.pop(0)
        opening = [f"**{lead}:** {text}" for lead, text in zip(data["leads"], texts)]
        path.write_text("\n".join([*lines[:title + 1], "", *opening, "", *rest,
                                   *lines[end:]]), "utf-8")
        print(f"opened: {name}")


if __name__ == "__main__":
    main()
