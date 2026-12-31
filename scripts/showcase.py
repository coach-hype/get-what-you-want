#!/usr/bin/env python3
"""Draw the front page's big pictures, each in a wide and a phone size.

What this is: the maker of visual/show/: the tour, the plain facts, the day,
the characters, the year and the safety scan.
Why it exists: the words live in ssot/, the questions in the registry and the
colors in visual/tokens.css, so a picture is drawn from them and never typed twice.
Benefits: a phone gets a picture made for a phone, and a stale one is caught.
How to use it:
  python3 scripts/showcase.py             # draw every picture with Chrome
  python3 scripts/showcase.py --check     # draw nothing; exit 1 if one is stale
  python3 scripts/showcase.py --svg DIR   # save the drawings, to photograph another way
Next step: run python3 scripts/render_public.py after the words change.
"""
import argparse
import base64
import hashlib
import json
import sys
from html import escape
from pathlib import Path

import hero

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ssot import loader  # noqa: E402

FOLDER = ROOT / "visual" / "show"
STAMPS = FOLDER / "stamps.json"
SCAN = ROOT / "visual" / "scan.json"
WIDE, PHONE = 1280, 780
THIN, FAT = set("iljtfr.,':;!|()[] "), set("mwMW@")
CROWN = "M4 26 L4 9 L12 16 L20 5 L28 16 L36 9 L36 26 Z"


def words(text):
    """Make text safe inside a drawing."""
    return escape(str(text), quote=False)


def width_of(text, size, bold=False):
    """Guess how wide a line is, a little on the wide side."""
    ems = sum(.27 if c in THIN else .82 if c in FAT else .61 if c.isupper() else .51 for c in text)
    return ems * size * (1.24 if bold else 1)


def wrap(text, size, room, bold=False):
    """Break text into lines that fit the room."""
    lines, line = [], ""
    for word in str(text).split():
        longer = f"{line} {word}".strip()
        if line and width_of(longer, size, bold) > room:
            lines.append(line)
            line = word
        else:
            line = longer
    return [*lines, line]


class Sheet:
    """One drawing. Each piece of text says where it stopped, so nothing overlaps."""

    def __init__(self, width):
        self.width, self.parts, self.clips = width, [], 0
        self.color = hero.tokens()[0]

    def box(self, x, y, w, h, fill="card", line="line-strong", round_=18, stroke=1.5):
        edge = f' stroke="{self.color[line]}" stroke-width="{stroke}"' if line else ""
        self.parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
                          f'rx="{round_}" fill="{self.color[fill]}"{edge}/>')

    def text(self, x, y, text, size, fill="body", room=None, bold=False, middle=False,
             lead=1.26, mono=False, strong=False):
        """Write text from the top edge y, and return the y just below it."""
        family = "Montserrat" if bold else "JetBrains Mono" if mono else "Source Sans 3"
        weight = 700 if bold else 500 if mono else 600 if strong else 400
        rows = wrap(text, size, room, bold) if room else [str(text)]
        for n, row in enumerate(rows):
            self.parts.append(
                f'<text x="{x:.1f}" y="{y + size * .86 + n * size * lead:.1f}" font-family="{family}" '
                f'font-weight="{weight}" font-size="{size}" fill="{self.color[fill]}"'
                f'{" text-anchor=\"middle\"" if middle else ""}>{words(row)}</text>')
        return y + len(rows) * size * lead

    def photo(self, file, x, y, w, h, round_=14, top=None, natural=None):
        """Place a picture, cropped to fill. `top` and `natural` show one part of a screen."""
        self.clips += 1
        kind = "svg+xml" if file.endswith(".svg") else file.rsplit(".", 1)[-1]
        data = base64.b64encode((ROOT / file).read_bytes()).decode()
        inner = f'x="{x}" y="{y}" width="{w}" height="{h}" preserveAspectRatio="xMidYMid slice"'
        if natural:
            scale = w / natural[0]
            inner = f'x="{x}" y="{y - (top or 0) * scale:.1f}" width="{w}" height="{natural[1] * scale:.1f}"'
        self.parts.append(
            f'<clipPath id="c{self.clips}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{round_}"/></clipPath>'
            f'<image {inner} clip-path="url(#c{self.clips})" href="data:image/{kind};base64,{data}"/>')

    def crown(self, x, y, w, fill="gold"):
        self.parts.append(f'<path transform="translate({x:.1f} {y:.1f}) scale({w / 40:.3f})" '
                          f'd="{CROWN}" fill="{self.color[fill]}"/>')

    def raw(self, svg):
        self.parts.append(svg)

    def finish(self, height, label):
        """Return the drawing with its fonts inside it."""
        _, fonts = hero.tokens()
        faces = "".join(hero.face(name, fonts[name]) for name in fonts)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {height:.0f}" '
                f'width="{self.width}" height="{height:.0f}" role="img" aria-label="{escape(label)}">\n'
                f'<style>{faces}</style>\n<rect width="{self.width}" height="{height:.0f}" rx="24" '
                f'fill="{self.color["void"]}"/>\n' + "\n".join(self.parts) + "\n</svg>\n")


# Each screen's own size, and where to start when only a part of it is shown.
SCREENS = {"today": ((390, 844), 0, 306),
           "demo": ((380, 628), 0, 8),
           "list": ((390, 1000), 180, 516)}


def handset(sheet, file, x, y, w, h, start):
    """Draw one phone with a real screen in it."""
    natural = SCREENS[Path(file).stem][0]
    sheet.box(x - 10, y - 10, w + 20, h + 20, "void", "gold", 34, 3)
    sheet.box(x, y, w, h, "navy" if file.endswith(".svg") else "void", None, 26)
    sheet.photo(file, x, y, w, h, 26, start, natural)


def tour(launch, phone):
    """Three real screens: it asks, you talk, you get a list."""
    sheet = Sheet(PHONE if phone else WIDE)
    y = 44
    for n, shot in enumerate(launch.tour):
        if phone:
            sheet.text(56, y, str(n + 1), 44, "gold", bold=True)
            end = sheet.text(112, y, shot.when, 44, "gold", 600, bold=True)
            end = sheet.text(112, end + 4, shot.said, 32, "white", 600)
            handset(sheet, shot.file, 110, end + 30, 560, 520, SCREENS[Path(shot.file).stem][2])
            y = end + 30 + 520 + 62
        else:
            x = 56 + n * 408
            end = sheet.text(x, 44, f"{n + 1}. {shot.when}", 34, "gold", 352, bold=True)
            sheet.text(x, end + 4, shot.said, 25, "white", 352)
            handset(sheet, shot.file, x + 6, 190, 340, 660, SCREENS[Path(shot.file).stem][1])
    return sheet.finish(y - 10 if phone else 900, "Three real screens with made-up answers")


def trust(launch, phone):
    """The plain facts a careful person checks first."""
    sheet = Sheet(PHONE if phone else WIDE)
    y = 28
    for n, tile in enumerate(launch.trust_tiles):
        x, w = (28, PHONE - 56) if phone else (28 + n * 412, 400)
        size = (50, 32, 30) if phone else (42, 25, 22)
        h = 236 if phone else 196
        sheet.box(x, y, w, h, "raised", hero.PRIDE[(1, 3, 4)[n % 3]], 18, 3)
        end = sheet.text(x + 26, y + 22, tile.big, size[0], "white", bold=True)
        end = sheet.text(x + 26, end + 2, tile.small, size[1], "gold", strong=True)
        sheet.text(x + 26, end + 4, tile.detail, size[2], "body", w - 48)
        y += h + 20 if phone else 0
    return sheet.finish(y + 8 if phone else 252, "Score, license and privacy")


def day(launch, phone):
    """The day, one picture for each part."""
    sheet = Sheet(PHONE if phone else WIDE)
    y = 32
    for n, part in enumerate(launch.day_pictures):
        if phone:
            sheet.photo(part.file, 32, y, 270, 190)
            end = sheet.text(332, y + 14, part.when, 36, "gold", 420, bold=True)
            sheet.text(332, end + 6, part.said, 31, "white", 420)
            y += 214
        else:
            x = 32 + n * 246
            sheet.photo(part.file, x, 32, 232, 210)
            end = sheet.text(x + 2, 262, part.when, 25, "gold", 232, bold=True)
            sheet.text(x + 2, end + 4, part.said, 23, "white", 226)
    return sheet.finish(y + 10 if phone else 440, "A day, from morning to your list")


# Six small drawings, on a 100 by 100 square: g is gold, w is white, d is dark.
DRAWN = (
    # A high chair with a crown on it.
    '<path d="M30 88 L36 50 M70 88 L64 50 M33 70 H67" class="s"/><path d="M34 50 V30 H66 V50" class="s"/>'
    '<rect x="24" y="48" width="52" height="8" rx="4" class="g"/><path d="M38 24 V10 L45 17 L50 7 L55 17 L62 10 V24 Z" class="w"/>',
    # A megaphone.
    '<path d="M22 42 H38 L72 22 V78 L38 58 H22 Z" class="g"/><path d="M32 60 L38 82 H50 L44 60" class="s"/>'
    '<path d="M80 38 Q88 50 80 62 M86 28 Q100 50 86 72" class="s"/>',
    # A browser tab, being closed.
    '<rect x="14" y="24" width="72" height="56" rx="7" class="s"/><path d="M14 40 H86" class="s"/>'
    '<path d="M40 50 L60 70 M60 50 L40 70" class="x"/><circle cx="24" cy="32" r="3" class="g"/><circle cx="34" cy="32" r="3" class="g"/>',
    # An hourglass with a small crown.
    '<path d="M30 30 H70 M30 88 H70" class="s"/><path d="M34 30 Q34 52 50 59 Q66 52 66 30 M34 88 Q34 66 50 59 Q66 66 66 88" class="s"/>'
    '<path d="M39 86 Q50 72 61 86 Z" class="g"/><path d="M40 22 V11 L46 16 L50 8 L54 16 L60 11 V22 Z" class="w"/>',
    # A video that is always playing.
    '<rect x="12" y="24" width="76" height="50" rx="7" class="s"/><path d="M42 36 L64 49 L42 62 Z" class="g"/>'
    '<path d="M20 84 H80" class="s"/><circle cx="72" cy="84" r="6" class="w"/>',
    # A cloud and a moon.
    '<path d="M24 74 Q8 72 12 58 Q16 46 30 50 Q34 32 52 36 Q66 38 68 52 Q86 50 86 64 Q86 74 74 74 Z" class="g"/>'
    '<path d="M74 10 Q58 16 62 30 Q68 40 82 34 Q70 30 74 10 Z" class="w"/>',
)


def drawn(sheet, n, x, y, size):
    """Place one small drawing."""
    c, body = sheet.color, DRAWN[n % len(DRAWN)]
    for name, look in (("s", f'fill="none" stroke="{c["gold"]}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"'),
                       ("x", f'fill="none" stroke="{c["white"]}" stroke-width="6" stroke-linecap="round"'),
                       ("g", f'fill="{c["gold"]}"'), ("w", f'fill="{c["white"]}"')):
        body = body.replace(f'class="{name}"', look)
    sheet.raw(f'<g transform="translate({x} {y}) scale({size / 100})">{body}</g>')


def journey(launch, phone):
    """Six characters, what each one says, and the question that catches it."""
    asked = {q.key: q.question for phase in loader.load_registry(ROOT).phases for q in phase.questions}
    sheet = Sheet(PHONE if phone else WIDE)
    card_h, y = (386, 28) if phone else (448, 28)
    for n, who in enumerate(launch.patterns):
        x, w = (28, PHONE - 56) if phone else (28 + (n % 3) * 412, 400)
        top = y if phone else 28 + (n // 3) * (card_h + 14)
        sheet.box(x, top, w, card_h, "raised", "line-strong", 20, 2)
        if phone:
            drawn(sheet, n, x + 20, top + 22, 112)
            end = sheet.text(x + 152, top + 26, who.name, 36, "gold", 560, bold=True)
            end = sheet.text(x + 152, end + 4, f"“{who.says}”", 32, "white", 545, strong=True)
            end = sheet.text(x + 28, max(end, top + 140) + 8, who.does, 30, "body", w - 50)
            sheet.raw(f'<rect x="{x + 28}" y="{end + 14:.0f}" width="5" height="112" fill="{sheet.color["gold"]}"/>')
            end = sheet.text(x + 48, end + 12, launch.catch_label, 27, "gold", strong=True)
            sheet.text(x + 48, end, asked[who.ask], 30, "white", w - 80)
            y += card_h + 16
        else:
            drawn(sheet, n, x + 20, top + 20, 84)
            sheet.text(x + 118, top + 26, who.name, 27, "gold", 270, bold=True, lead=1.18)
            end = sheet.text(x + 24, top + 121, f"“{who.says}”", 25, "white", 356, strong=True)
            sheet.text(x + 24, end + 6, who.does, 23, "body", 356)
            rows = len(wrap(asked[who.ask], 23, 330))
            foot = top + card_h - 50 - rows * 29
            sheet.raw(f'<rect x="{x + 24}" y="{foot:.0f}" width="4" height="{rows * 29 + 24}" fill="{sheet.color["gold"]}"/>')
            foot = sheet.text(x + 42, foot - 2, launch.catch_label, 21, "gold", strong=True)
            sheet.text(x + 42, foot, asked[who.ask], 23, "white", 330)
    if not phone:
        y = 28 + 2 * (card_h + 14)
    h, w = 480 if phone else 290, sheet.width - 56
    sheet.photo("visual/art/L01-s03.webp", 28, y, w, h, 20, 0 if phone else 130, (1200, 800))
    void = sheet.color["void"]
    sheet.raw(f'<defs><linearGradient id="shade" {'x2="0" y1="1" y2="0"' if phone else ""}><stop offset="{0 if phone else .3}" stop-color="{void}" stop-opacity=".93"/>'
              f'<stop offset="{.62 if phone else .76}" stop-color="{void}" stop-opacity="{.9 if phone else .1}"/>'
              f'<stop offset="1" stop-color="{void}" stop-opacity="0"/></linearGradient></defs>'
              f'<rect x="28" y="{y}" width="{w}" height="{h}" rx="20" fill="url(#shade)"/>')
    if phone:
        end = sheet.text(64, y + 196, launch.crown_title, 44, "gold", 660, bold=True)
        end = sheet.text(64, end + 8, f"{launch.crown_names}.", 40, "white", 660, bold=True)
        sheet.text(64, end + 18, launch.crown_line, 34, "white", 640)
    else:
        end = sheet.text(72, y + 50, launch.crown_title, 40, "gold", bold=True)
        end = sheet.text(72, end + 4, f"{launch.crown_names}.", 36, "white", bold=True)
        sheet.text(72, end + 12, launch.crown_line, 28, "white", 620)
    return sheet.finish(y + h + 28, launch.journey_title)


def year(launch, phone):
    """Five points in the year. The pillar only grows, and a gap takes nothing off it."""
    sheet = Sheet(PHONE if phone else WIDE)
    stones, y = (1, 4, 4, 9, 13), 34
    last = len(launch.year) - 1
    for n, step in enumerate(launch.year):
        left, foot, room = (54, y + 206, 520) if phone else (40 + n * 236 + 50, 262, 214)
        for stone in range(stones[n]):
            sheet.box(left, foot - 13 * (stone + 1), 104, 10, "gold", None, 2)
        if n == last:
            sheet.crown(left + 8, foot - 13 * stones[n] - 62, 88)
        if phone:
            end = sheet.text(204, y, step.when, 34, "gold", room, bold=True)
            end = sheet.text(204, end + 2, step.what, 36, "white", room, strong=True)
            sheet.text(204, end + 4, step.why, 30, "body", room + 16)
            y += 262
        else:
            x = 40 + n * 236
            end = sheet.text(x, 292, step.when, 26, "gold", room, bold=True)
            end = sheet.text(x, end + 2, step.what, 27, "white", room, strong=True)
            sheet.text(x, end + 6, step.why, 23, "body", room)
    return sheet.finish(y - 10 if phone else 566, launch.year_title)


def scan(launch, phone):
    """The safety report: every file, and the whole folder, as the scanner printed it."""
    report = json.loads(SCAN.read_text("utf-8"))
    sheet = Sheet(PHONE if phone else WIDE)
    pad, big = (36, 1) if phone else (44, 0)
    row, size = (112, 29) if phone else (52, 24)
    sheet.text(pad, 34, "SkillSpector, by NVIDIA", 40 if phone else 36, "white", bold=True)
    sheet.text(pad, 88, f"Version {report['version']}. Scanned {report['date']}. 0 is best, 100 is worst.",
               30 if phone else 25, "muted")
    y = 150
    for item in [*report["skills"], report["whole"]]:
        good = item["score"] == 0
        sheet.box(pad - 8, y, sheet.width - 2 * pad + 16, row - 8, "raised", None, 10)
        sheet.raw(f'<rect x="{pad - 8}" y="{y}" width="8" height="{row - 8}" fill="{sheet.color["pride-green" if good else "pride-red"]}"/>')
        said = f"{item['severity'].lower()} risk, says {item['recommendation'].replace('_', ' ').lower()}"
        sheet.text(pad + 18, y + 8, item["name"], size, "white", strong=True)
        if big:
            sheet.text(pad + 18, y + 52, said, size, "body")
        else:
            sheet.text(560, y + 8, said, size, "body")
        sheet.raw(f'<text x="{sheet.width - pad - 10}" y="{y + (62 if phone else 33)}" text-anchor="end" font-family="Montserrat" '
                  f'font-weight="700" font-size="{44 if phone else 28}" fill="{sheet.color["pride-green" if good else "pride-red"]}">{item["score"]}/100</text>')
        y += row
    return sheet.finish(y + 24, "SkillSpector's scores")


def drawings():
    """Return every picture this script owns: name to drawing."""
    launch = loader.load_config(ROOT / loader.CONFIG_FILE, ROOT).launch
    makers = {"tour": tour, "trust": trust, "day": day, "journey": journey, "year": year, "scan": scan}
    made = {f"{name}{'-phone' if phone else ''}": make(launch, phone)
            for name, make in makers.items() for phone in (False, True)}
    return {"hero-phone": hero.draw(phone=True), **made}


def stamp(svg):
    """A short fingerprint of a drawing."""
    return hashlib.sha256(svg.encode("utf-8")).hexdigest()[:16]


def main(argv=None) -> int:
    """Draw, check, or save the drawings."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--svg", type=Path)
    args = parser.parse_args(argv)
    made = drawings()
    stamps = {name: stamp(svg) for name, svg in made.items()}
    if args.check:
        kept = json.loads(STAMPS.read_text("utf-8")) if STAMPS.exists() else {}
        stale = [name for name in made if kept.get(name) != stamps[name]
                 or not (FOLDER / f"{name}.webp").exists()]
        if stale:
            print(f"REFUSED: out of date: {', '.join(stale)}. Why: the words, screens or colors changed. "
                  "Fix: python3 scripts/showcase.py", file=sys.stderr)
            return 1
        print("The front page's pictures match their words.")
        return 0
    folder = args.svg or FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, svg in made.items():
        if args.svg:
            (folder / f"{name}.svg").write_text(svg, "utf-8")
        elif hero.photograph(svg, folder / f"{name}.webp"):
            return 1
    STAMPS.write_text(json.dumps(stamps, indent=1) + "\n", "utf-8")
    print(f"Drew {len(made)} pictures in {folder}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
