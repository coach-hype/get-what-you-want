#!/usr/bin/env python3
"""What this is: one self-contained copy of the space page, on test data, to open on a phone.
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
    """The space page with everything it loads placed inside it, on test data."""
    visual, source = ROOT / "visual", ROOT / "space" / "page"
    page = (source / "index.html").read_text(encoding="utf-8")
    tokens = re.sub(r'url\("(fonts/[^"]+)"\)', lambda m: f'url("{uri(visual / m[1])}")',
                    (visual / "tokens.css").read_text(encoding="utf-8"))
    css = tokens + (source / "theme.css").read_text(encoding="utf-8")
    script = (source / "app.js").read_text(encoding="utf-8")
    names = sorted(set(re.findall(r'"(L\d\d-s\d\d)"', script)))
    files = {f"art/{n}.webp": uri(visual / "art" / f"{n}.webp") for n in names}
    files["mark.svg"] = uri(visual / "mark.svg")
    sample = json.loads((source / "sample.json").read_text(encoding="utf-8"))
    inside = f"window.GWYW_FILES = {json.dumps(files)};\nwindow.GWYW_PREVIEW = {json.dumps(sample)};".replace("</", "<\\/")
    for pattern, text in [(r"<!-- styles:.*?<!-- /styles -->", f"<style>\n{css}</style>"),
                          (r'<script src="app\.js"></script>', f"<script>{inside}</script>\n<script>\n{script}</script>")]:
        page, found = re.subn(pattern, lambda m: text, page, flags=re.S)
        if found != 1:
            raise SystemExit("space/page/index.html no longer looks the way this script expects.")
    return page


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    Path(sys.argv[1]).write_text(build(), encoding="utf-8")
    print(sys.argv[1])
