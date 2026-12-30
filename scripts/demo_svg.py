#!/usr/bin/env python3
"""Draw the README demo as a chat picture, from the demo's real output.

What this is: builds visual/demo.svg from examples/demo.py and visual/tokens.css.
Why it exists: the demo is the proof on the page, and a chat picture reads at a glance.
Benefits: the picture cannot drift from the demo, because one command makes both.
How to use it: python3 scripts/demo_svg.py, then python3 scripts/demo_svg.py --check.
One next step: commit visual/demo.svg with any change to the demo or tokens.
"""
import argparse
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import hero

ROOT = Path(__file__).resolve().parent.parent
TOKENS = Path("visual") / "tokens.css"
OUTPUT = Path("visual") / "demo.svg"
TOKEN = re.compile(r"--([a-z0-9-]+)\s*:\s*([^;]+);")
SPEAKER = re.compile(r"^(?P<who>[^|]*?)\s*\|\s?(?P<text>.*)$")
DIVIDER = re.compile(r"^\s*--\s*(?P<text>.+?)\s*--\s*$")

WIDTH = 380
PAD = 14
BUBBLES = {"GeeViz", "You"}


def read_tokens(root):
    """Return the CSS values in visual/tokens.css by name."""
    text = (root / TOKENS).read_text("utf-8")
    return {name: value.strip() for name, value in TOKEN.findall(text)}


def demo_output(root):
    """Run the real demo and return what it printed."""
    done = subprocess.run([sys.executable, str(root / "examples" / "demo.py")],
                          cwd=root, capture_output=True, text=True, check=True)
    return done.stdout


def parse_demo(text):
    """Turn each printed speaker and text line into one chat entry."""
    entries = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        divider = DIVIDER.match(raw)
        if divider:
            entries.append({"kind": "divider", "text": divider["text"]})
            continue
        match = SPEAKER.match(raw)
        if not match:
            entries.append({"kind": "note", "who": "", "text": raw.strip()})
            continue
        who, body = match["who"].strip(), match["text"]
        if not who and entries and entries[-1]["kind"] in ("bubble", "note"):
            entries[-1]["text"] += " " + body
            continue
        kind = "bubble" if who in BUBBLES else "note"
        entries.append({"kind": kind, "who": who, "text": body})
    return entries


def escape(text):
    """Keep text safe inside SVG and its attributes."""
    return (text.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def family(value):
    """Quote a token font stack for use inside an SVG attribute."""
    return value.replace('"', "'").strip()


def wrap(text, width):
    """Wrap text into lines that fit one chat shape."""
    return textwrap.wrap(text, width=width, break_long_words=True,
                         break_on_hyphens=False) or [""]


def render_svg(entries, tokens):
    """Return the whole standalone SVG for the parsed demo."""
    need = ("void", "navy", "card", "raised", "line", "line-strong", "gold",
            "gold-hi", "white", "body", "muted", "display", "text", "label")
    missing = [name for name in need if name not in tokens]
    if missing:
        raise SystemExit(f"REFUSED: visual/tokens.css is missing {', '.join(missing)}. "
                         "Why: the picture takes its colours and fonts from there. "
                         "Fix: restore the token in visual/tokens.css.")
    color = {name: tokens[name] for name in need[:11]}
    display = family(tokens["display"])
    text_font = family(tokens["text"])
    label_font = family(tokens["label"])
    words_font = tokens["text"].split('"')[1]
    parts = []
    y = 18

    for entry in entries:
        who, words = entry.get("who", ""), entry["text"]
        title = f"{who}: {words}" if who else words
        if entry["kind"] == "bubble":
            lines = wrap(words, 32)
            widest = max(len(line) for line in lines)
            box_w = min(WIDTH - 2 * PAD, max(124, int(widest * 7.6 + 26)))
            box_x = PAD if who == "GeeViz" else WIDTH - PAD - box_w
            label_y = y + 20
            body_y = label_y + 21
            box_h = (body_y - y) + (len(lines) - 1) * 19 + 9
            if who == "You":
                fill, stroke = color["gold"], color["gold-hi"]
                label_fill, body_fill = color["void"], color["void"]
            else:
                fill, stroke = color["raised"], color["line-strong"]
                label_fill, body_fill = color["gold"], color["white"]
            spans = "".join(
                f'<tspan x="{box_x + 12}" y="{body_y + i * 19}">{escape(line)}</tspan>'
                for i, line in enumerate(lines))
            parts.append(
                f'<g><title>{escape(title)}</title>'
                f'<rect x="{box_x}" y="{y}" width="{box_w}" height="{box_h}" '
                f'rx="14" fill="{fill}" stroke="{stroke}"/>'
                f'<text x="{box_x + 12}" y="{label_y}" font-family="{display}" '
                f'font-size="10.5" font-weight="700" letter-spacing=".04em" '
                f'fill="{label_fill}">{escape(who)}</text>'
                f'<text font-family="{text_font}" font-size="15" '
                f'fill="{body_fill}">{spans}</text></g>')
            y += box_h + 12
        elif entry["kind"] == "note":
            lines = wrap(words, 48)
            box_x = PAD
            box_w = WIDTH - 2 * PAD
            label_y = y + 18
            body_y = label_y + 17
            box_h = (body_y - y) + (len(lines) - 1) * 17 + 8
            is_list = who == "your list"
            fill = color["raised"] if is_list else color["card"]
            stroke = color["line-strong"] if is_list else color["line"]
            label_fill = color["gold"] if is_list else color["muted"]
            body_fill = color["body"] if is_list else color["muted"]
            spans = "".join(
                f'<tspan x="{box_x + 11}" y="{body_y + i * 17}">{escape(line)}</tspan>'
                for i, line in enumerate(lines))
            parts.append(
                f'<g><title>{escape(title)}</title>'
                f'<rect x="{box_x}" y="{y}" width="{box_w}" height="{box_h}" '
                f'rx="10" fill="{fill}" stroke="{stroke}"/>'
                f'<text x="{box_x + 11}" y="{label_y}" font-family="{label_font}" '
                f'font-size="10" letter-spacing=".04em" '
                f'fill="{label_fill}">{escape(who)}</text>'
                f'<text font-family="{text_font}" font-size="13" '
                f'fill="{body_fill}">{spans}</text></g>')
            y += box_h + 12
        else:
            lines = wrap(words, 56)
            widest = max(len(line) for line in lines)
            pill_w = min(WIDTH - 2 * PAD, int(widest * 5.9 + 24))
            pill_x = (WIDTH - pill_w) / 2
            pill_h = 14 + len(lines) * 15 + 6
            first_y = y + 21
            mid = y + pill_h / 2
            spans = "".join(
                f'<tspan x="{WIDTH / 2}" y="{first_y + i * 15}">{escape(line)}</tspan>'
                for i, line in enumerate(lines))
            parts.append(
                f'<g><title>{escape(words)}</title>'
                f'<line x1="{PAD}" y1="{mid}" x2="{pill_x:.1f}" y2="{mid}" '
                f'stroke="{color["line-strong"]}"/>'
                f'<line x1="{pill_x + pill_w:.1f}" y1="{mid}" x2="{WIDTH - PAD}" '
                f'y2="{mid}" stroke="{color["line-strong"]}"/>'
                f'<rect x="{pill_x:.1f}" y="{y}" width="{pill_w}" height="{pill_h}" '
                f'rx="15" fill="{color["card"]}" stroke="{color["line-strong"]}"/>'
                f'<text text-anchor="middle" font-family="{text_font}" '
                f'font-size="11" fill="{color["muted"]}">{spans}</text></g>')
            y += pill_h + 14

    height = max(60, y)
    background = (f'<rect x="0" y="0" width="{WIDTH}" height="{height}" rx="18" '
                  f'fill="{color["navy"]}" stroke="{color["line"]}"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
        f'width="{WIDTH}" height="{height}" role="img" '
        f'aria-label="Get What You Want demo chat">\n'
        f'  <title>Get What You Want demo chat</title>\n'
        f'  <style>{hero.face(words_font, hero.tokens()[1][words_font])}</style>\n'
        f'  {background}\n  ' + "\n  ".join(parts) + "\n</svg>\n")


def main(argv=None):
    """Write visual/demo.svg, or check that it matches the demo."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        svg = render_svg(parse_demo(demo_output(root)), read_tokens(root))
    except subprocess.CalledProcessError as exc:
        print(f"REFUSED: examples/demo.py failed: {exc.stderr.strip()}", file=sys.stderr)
        return 1
    target = root / OUTPUT
    if args.check:
        if not target.exists() or target.read_text("utf-8") != svg:
            print(f"REFUSED: {OUTPUT} is stale. Why: the picture is made from "
                  "examples/demo.py and visual/tokens.css. "
                  "Fix: run python3 scripts/demo_svg.py and commit the picture.",
                  file=sys.stderr)
            return 1
        print(f"{OUTPUT} matches the real demo")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(svg, "utf-8")
    print(f"wrote {OUTPUT} ({len(svg.encode('utf-8'))} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
