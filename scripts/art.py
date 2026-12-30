#!/usr/bin/env python3
"""Draw the front page's buttons, line and memory picture.

What this is: the maker of the small pictures in visual/, except the banner and demo.
Why it exists: the words live in ssot/ and the colors in visual/tokens.css, so a
picture is drawn from them and never typed twice.
Benefits: nothing moves, every word is big enough to read, and a stale one is caught.
How to use it:
  python3 scripts/art.py           # draw them
  python3 scripts/art.py --check   # write nothing; exit 1 if one is stale
Next step: run python3 scripts/render_public.py after the words change.
"""
import argparse
import sys
from html import escape
from pathlib import Path

import hero

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ssot import loader  # noqa: E402

LINE, MEMORY = "visual/voice-line.svg", "visual/memory.svg"


def svg(width, height, label, body, fonts=()):
    """Wrap a drawing. An empty label marks it as decoration for screen readers."""
    faces = "".join(hero.face(name, hero.tokens()[1][name]) for name in fonts)
    role = f'role="img" aria-label="{escape(label)}"' if label else 'aria-hidden="true"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" {role}>\n<style>{faces}</style>\n{body}\n</svg>\n')


def rainbow(colors):
    """Return a left-to-right gradient of the six stripes."""
    stops = "".join(f'<stop offset="{n / (len(hero.PRIDE) - 1):.2f}" stop-color="{colors[name]}"/>'
                    for n, name in enumerate(hero.PRIDE))
    return f'<defs><linearGradient id="pride">{stops}</linearGradient></defs>'


def button(words, colors):
    """Draw one button: strong words, with the rainbow as its edge."""
    width = 72 + 15 * len(words)
    return svg(width, 64, words, rainbow(colors) + (
        f'<rect x="2" y="2" width="{width - 4}" height="60" rx="30" fill="{colors["void"]}" '
        f'stroke="url(#pride)" stroke-width="4"/>'
        f'<text x="{width / 2}" y="40" text-anchor="middle" font-family="Montserrat,sans-serif" '
        f'font-weight="700" font-size="23" fill="{colors["white"]}">{escape(words)}</text>'),
        ["Montserrat"])


def memory(launch, colors):
    """Draw what the AI forgets on the left, and what the program keeps on the right."""
    rows, top = [], 124
    for n, row in enumerate(launch.memory):
        y = top + n * 92
        stripe = colors[hero.PRIDE[n % len(hero.PRIDE)]]
        rows.append(
            f'<rect x="24" y="{y}" width="340" height="76" rx="14" fill="{colors["card"]}" '
            f'stroke="{colors["line-strong"]}" stroke-dasharray="6 6"/>'
            f'<rect x="396" y="{y}" width="380" height="76" rx="14" fill="{colors["raised"]}" '
            f'stroke="{stripe}" stroke-width="3"/>'
            f'<text x="42" y="{y + 45}" class="was">{escape(row.forgets, quote=False)}</text>'
            f'<text x="414" y="{y + 45}" class="now">{escape(row.keeps, quote=False)}</text>')
    lost, kept = (part.strip() for part in launch.memory_line.split(". ", 1))
    body = (f'<rect width="800" height="{top + 92 * len(launch.memory) + 12}" rx="20" fill="{colors["void"]}"/>'
            f'<style>.head{{font:700 27px Montserrat,sans-serif}}'
            f'.was,.now{{font:400 21px "Source Sans 3",sans-serif}}'
            f'.was{{fill:{colors["muted"]}}}.now{{fill:{colors["white"]}}}</style>'
            f'<text x="24" y="82" class="head" fill="{colors["muted"]}">{escape(lost, quote=False)}.</text>'
            f'<text x="396" y="82" class="head" fill="{colors["gold"]}">{escape(kept, quote=False)}</text>'
            + "".join(rows))
    said = launch.memory_line + " " + " ".join(
        f"{row.forgets}: {row.keeps.lower()}." for row in launch.memory)
    return svg(800, top + 92 * len(launch.memory) + 12, said, body, ["Montserrat", "Source Sans 3"])


def pictures():
    """Return every picture this script owns, by path."""
    launch = loader.load_config(ROOT / loader.CONFIG_FILE, ROOT).launch
    colors = hero.tokens()[0]
    line = svg(800, 40, "", f'<rect width="800" height="40" rx="20" fill="{colors["void"]}"/>'
               + hero.wave(colors, left=16, middle=20, gap=18, tall=13))
    found = {LINE: line, MEMORY: memory(launch, colors)}
    found.update({item.file: button(item.words, colors) for item in launch.buttons})
    return found


def main(argv=None) -> int:
    """Write or check the pictures."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args(argv).check
    stale = [name for name, text in pictures().items()
             if not (ROOT / name).exists() or (ROOT / name).read_text("utf-8") != text]
    if check and stale:
        print(f"REFUSED: out of date: {', '.join(stale)}. Why: the words or colors changed. "
              "Fix: python3 scripts/art.py", file=sys.stderr)
        return 1
    if not check:
        for name, text in pictures().items():
            (ROOT / name).write_text(text, "utf-8")
    print("The pictures match their words and colors.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
