#!/usr/bin/env python3
"""What this is: one self-contained copy of the Today page, to open on a phone.
Why it exists: a phone cannot read the repo, so the styles, fonts and pictures go inside the file.
How to use it: python3 scripts/build_preview.py OUT.html
Next step: run it, then open the file in a browser.
"""
from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TYPES = {".webp": "image/webp", ".woff2": "font/woff2", ".svg": "image/svg+xml"}


def uri(path: Path) -> str:
    """A file as a data: address."""
    return f"data:{TYPES[path.suffix]};base64,{base64.b64encode(path.read_bytes()).decode()}"


def build() -> str:
    """The page with everything it loads placed inside it."""
    visual = ROOT / "visual"
    page = (ROOT / "hosts" / "claude" / "page" / "today.html").read_text(encoding="utf-8")
    css = re.sub(r'url\("(fonts/[^"]+)"\)', lambda m: f'url("{uri(visual / m[1])}")',
                 (visual / "tokens.css").read_text(encoding="utf-8"))
    page, found = re.subn(r"<!-- Published page.*?visual/tokens\.css\">", lambda m: f"<style>\n{css}</style>",
                          page, flags=re.S)
    if found != 1:
        raise SystemExit("today.html no longer links tokens.css the way this script expects.")
    names = sorted(set(re.findall(r'"(L\d\d-s\d\d)"', page)))
    files = {f"art/{n}.webp": uri(visual / "art" / f"{n}.webp") for n in names}
    files["mark.svg"] = uri(visual / "mark.svg")
    return page.replace("<script>\n(function", f"<script>window.GWYW_FILES = {json.dumps(files)};</script>\n<script>\n(function", 1)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    Path(sys.argv[1]).write_text(build(), encoding="utf-8")
    print(sys.argv[1])
