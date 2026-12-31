#!/usr/bin/env python3
"""Draw the banner at the top of the README, which is also the link preview.

What this is: the maker of visual/hero.svg and visual/hero.png.
Why it exists: the words live in ssot/ and the colors in visual/tokens.css, so
the banner is drawn from them and never typed twice.
Benefits: change a tagline once and the banner follows; a stale one is caught.
How to use it:
  python3 scripts/hero.py           # write the SVG, then the PNG with Chrome
  python3 scripts/hero.py --check   # write nothing; exit 1 if the SVG is stale
Next step: run python3 scripts/render_public.py after the words change.
"""
import argparse
import base64
import math
import re
import shutil
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ssot import loader  # noqa: E402

VISUAL = ROOT / "visual"
SVG, PNG = VISUAL / "hero.svg", VISUAL / "hero.png"
WIDTH, HEIGHT = 1280, 640  # the size GitHub asks for in a social preview
CHROMES = ("google-chrome", "chromium", "chrome",
           "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def tokens():
    """Read the colors and font faces from visual/tokens.css."""
    css = (VISUAL / "tokens.css").read_text("utf-8")
    colors = dict(re.findall(r"--([a-z-]+): (#[0-9A-Fa-f]{6});", css))
    fonts = dict(re.findall(r'font-family: "([^"]+)"; src: url\("([^"]+)"\)', css))
    return colors, fonts


def face(name, file):
    """Return one font as an embedded face, since a README picture can't load files."""
    data = base64.b64encode((VISUAL / file).read_bytes()).decode()
    return (f'@font-face{{font-family:"{name}";'
            f'src:url(data:font/woff2;base64,{data}) format("woff2")}}')


PRIDE = [f"pride-{name}" for name in ("red", "orange", "yellow", "green", "blue", "violet")]
# Every color gets its turn, then gold where it meets the crown.
STRIPES = ([name for name in PRIDE for _ in range(5)]
           + [name for name in ("trans-blue", "trans-pink", "white", "trans-pink", "trans-blue")
              for _ in range(2)] + ["gold"] * 3)


def wave(colors, left=84, middle=506, gap=18, tall=40):
    """Draw a voice: loud and uneven at the left, settled by the time it meets the crown."""
    bars = []
    last = len(STRIPES) - 1
    for step, name in enumerate(STRIPES):
        calm = 1 - step / last
        half = 5 + tall * calm * abs(math.sin(step * 1.9) * math.cos(step * 3 / 5))
        bars.append(f'<rect x="{left + step * gap}" y="{middle - half:.1f}" width="8" '
                    f'height="{2 * half:.1f}" rx="4" fill="{colors[name]}"/>')
    return "".join(bars)


def screen(x, y, width, top, height, colors):
    """Draw a phone with the real page in it, on made-up data."""
    data = base64.b64encode((VISUAL / "screens" / "today.webp").read_bytes()).decode()
    scale = width / 390
    return (f'<rect x="{x - 12}" y="{y - 12}" width="{width + 24}" height="{height + 24}" rx="44" '
            f'fill="{colors["void"]}" stroke="{colors["gold"]}" stroke-width="4"/>'
            f'<clipPath id="glass"><rect x="{x}" y="{y}" width="{width}" height="{height}" rx="32"/></clipPath>'
            f'<image x="{x}" y="{y - top * scale:.1f}" width="{width}" height="{844 * scale:.1f}" '
            f'clip-path="url(#glass)" href="data:image/webp;base64,{data}"/>')


def draw(phone=False):
    """Return the whole banner as SVG text: words on one side, the product on the other."""
    launch = loader.load_config(ROOT / loader.CONFIG_FILE, ROOT).launch
    colors, fonts = tokens()
    name, promise = launch.tagline.split(": ", 1)
    mark = re.search(r"<svg[^>]*>(.*)</svg>", (VISUAL / "mark.svg").read_text("utf-8"), re.S)[1].strip()
    # The quoted title keeps a line to itself, so it never breaks in the middle.
    rows = [line.strip() for line in re.split(r'("[^"]+")', promise) if line.strip()]

    def say(kind, x, y, step, lines):
        return "".join(f'<text x="{x}" y="{y + step * n}" class="{kind}">{escape(line, quote=False)}</text>'
                       for n, line in enumerate(lines))
    if phone:
        width, height, sizes = 780, 1420, (104, 54, 36, 27)
        head = name.rsplit(" ", 2)
        first, second = launch.second_line.split(". ", 1)
        body = (f'<circle cx="390" cy="1060" r="480" fill="url(#glow)"/>'
                f'<g transform="translate(30 30) scale(2)">{mark}</g>'
                + say("name", 46, 248, 104, [head[0], " ".join(head[1:])])
                + say("promise", 48, 436, 64, rows) + say("second", 48, 634, 46, [f"{first}.", second])
                + wave(colors, left=48, middle=744, gap=16) + screen(110, 828, 560, 290, 700, colors)
                )
    else:
        width, height, sizes = WIDTH, HEIGHT, (74, 44, 31, 24)
        body = (f'<circle cx="1050" cy="330" r="420" fill="url(#glow)"/>'
                f'<g transform="translate(62 30) scale(1.5)">{mark}</g>'
                + say("name", 76, 184, 0, [name]) + say("promise", 78, 258, 54, rows)
                + say("second", 78, 424, 0, [launch.second_line]) + wave(colors)
                + say("credit", 78, 596, 0, [launch.tagline_new_year_credit])
                + screen(890, 44, 330, 176, 640, colors))
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(launch.tagline)} {escape(launch.second_line)}">
<style>{face("Montserrat", fonts["Montserrat"])}{face("Source Sans 3", fonts["Source Sans 3"])}
.name{{font-family:Montserrat,sans-serif;font-weight:700;font-size:{sizes[0]}px;fill:{colors["white"]};letter-spacing:-1.5px}}
.promise{{font-family:Montserrat,sans-serif;font-weight:700;font-size:{sizes[1]}px;fill:{colors["gold"]}}}
.second{{font-family:"Source Sans 3",sans-serif;font-weight:400;font-size:{sizes[2]}px;fill:{colors["body"]}}}
.credit{{font-family:"Source Sans 3",sans-serif;font-weight:400;font-size:{sizes[3]}px;fill:{colors["muted"]}}}</style>
<defs><radialGradient id="glow"><stop offset="0" stop-color="{colors["gold"]}" stop-opacity=".30"/><stop offset="1" stop-color="{colors["gold"]}" stop-opacity="0"/></radialGradient></defs>
<rect width="{width}" height="{height}" fill="{colors["void"]}"/>
{body}
</svg>
'''


def photograph(svg, target):
    """Save a drawing as a picture with a browser that is already on this computer."""
    chrome = next((found for found in map(shutil.which, CHROMES) if found), None)
    if chrome is None:
        print("REFUSED: no Chrome was found. Why: the picture is a photo of the drawing. "
              "Fix: install Chrome, then run this again.", file=sys.stderr)
        return 1
    width, height = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg).groups()
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder) / "picture.html"
        page.write_text("<meta charset=utf-8><style>body{margin:0}svg{display:block}</style>" + svg, "utf-8")
        subprocess.run([chrome, "--headless", "--disable-gpu", "--hide-scrollbars",
                        f"--user-data-dir={folder}/profile", "--force-device-scale-factor=1",
                        f"--window-size={width},{height}", f"--screenshot={target}",
                        page.as_uri()], check=True, capture_output=True, timeout=60)
    return 0


def main(argv=None) -> int:
    """Write or check the banner."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args(argv).check:
        if not PNG.exists() or not SVG.exists() or SVG.read_text("utf-8") != draw():
            print("REFUSED: the banner is stale. Why: its words or colors changed. "
                  "Fix: python3 scripts/hero.py", file=sys.stderr)
            return 1
        print("The banner matches its words and colors.")
        return 0
    SVG.write_text(draw(), "utf-8")
    return photograph(SVG.read_text("utf-8"), PNG)


if __name__ == "__main__":
    sys.exit(main())
