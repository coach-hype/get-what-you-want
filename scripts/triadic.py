#!/usr/bin/env python3
"""Check a project's docs and write their index.

What this is: the one script behind triADiC Governance (see docs/TRIADIC.md).
Why it exists: a rule that relies on memory gets broken.
Benefits: no dependencies, and every problem names its file and its fix.
How to use it: `python3 scripts/triadic.py [project]`; `--check` writes nothing.
One next step: run `python3 scripts/triadic.py`.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FOLDERS = {
    "arc42": "1. Agreed: what we chose, and why",
    "1-tutorials": "2. Docs: learn",
    "2-how-to": "2. Docs: do",
    "3-reference": "2. Docs: look up",
    "4-explanation": "2. Docs: understand",
    "c4": "3. Charts: see it drawn",
}
TOP = {("README.md",), ("TRIADIC.md",), ("triadic.svg",)}
MARK = "<!-- written by triadic.py: do not edit -->"


def leads(docs):
    """Return the words that open each page.

    This project keeps them in ssot/. A project without one uses the lines
    that open its own docs/TRIADIC.md.
    """
    try:
        from ssot import loader
    except ImportError:
        opening = (docs / "TRIADIC.md").read_text("utf-8").split("\n## ")[0]
        return re.findall(r"^\*\*(.+?):\*\*", opening, re.M)
    return loader.load_config(ROOT / loader.CONFIG_FILE, ROOT).docs.amnesiac_headings


def problems(docs):
    """Return one line for each file that breaks the rule."""
    found, wanted = [], leads(docs)
    for path in sorted(docs.rglob("*")):
        parts = path.relative_to(docs).parts
        if (parts[0] in FOLDERS or parts in TOP or path.is_dir()
                or any(part.startswith(".") for part in parts)):
            continue
        found.append(f"{path}: not in a triADiC folder. Fix: ask the three questions.")
    for page in sorted(docs.rglob("*.md")):
        if page.name == "README.md" and page.parent == docs:
            continue
        text = page.read_text("utf-8")
        missing = [lead for lead in wanted if f"**{lead}:**" not in text]
        if missing:
            found.append(f"{page}: missing {', '.join(missing)}. Fix: add those lines.")
    return found


def index(docs):
    """Return the text of the index page, built from folders and headings."""
    answers = ("the list of every page here.",
               "so nobody has to remember where a page is.",
               "it is built from the files, so it cannot go stale.",
               "find your question, then open the page.",
               "open the first page under \"learn\".")
    out = [MARK, "# Documentation", "",
           *(f"**{lead}:** {answer}" for lead, answer in zip(leads(docs), answers)), "",
           "[![triADiC: Agreed, Docs, Charts](triadic.svg)](TRIADIC.md)", "",
           "Each page has one right folder. [triADiC Governance](TRIADIC.md) says which."]
    for folder, label in FOLDERS.items():
        pages = sorted((docs / folder).rglob("*.md"),
                       key=lambda page: (len(page.parts), page))
        if pages:
            out += ["", f"## {label}", ""]
        for page in pages:
            lines = page.read_text("utf-8").splitlines()
            title = next((line[2:] for line in lines if line.startswith("# ")), page.stem)
            out.append(f"- [{title}]({page.relative_to(docs).as_posix()})")
    return "\n".join(out) + "\n"


def main(argv):
    """Check, then write the index unless --check was given."""
    check = "--check" in argv
    rest = [a for a in argv if a != "--check"]
    docs = Path(rest[0] if rest else ".") / "docs"
    if not docs.is_dir():
        print(f"{docs}: no such folder. Fix: run this from your project.")
        return 1
    found = problems(docs)
    target, text = docs / "README.md", index(docs)
    old = target.read_text("utf-8") if target.exists() else None
    if old is not None and not old.startswith(MARK):
        found.append(f"{target}: written by hand, so it was left alone. Fix: move it.")
    elif check and old != text:
        found.append(f"{target}: out of date. Fix: run python3 scripts/triadic.py")
    elif not check:
        target.write_text(text, "utf-8")
    for line in found:
        print(line)
    print("all good" if not found else f"{len(found)} to fix")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
