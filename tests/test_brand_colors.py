"""What this is: proof the brand colors live in tokens and stay readable.

Why it exists: typed colors drift, and a new palette can fall below readable contrast.
Benefits: every page uses the same gold, background and muted text, checked automatically.
How to use it: run `python3 -m unittest tests.test_brand_colors` or `bash scripts/check-all.sh`.
One next step: add a token check here before changing another color in `visual/`.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKENS = ROOT / "visual" / "tokens.css"
MARK = ROOT / "visual" / "mark.svg"
APP = ROOT / "space" / "page" / "app.js"

HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{3,8}\b")
COLOR_FUNCTION = re.compile(
    r"\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\s*\(", re.I)


def css_tokens(text):
    """Return the custom properties declared in the :root block, lowercased."""
    block = re.search(r":root\s*\{(.*?)\}", text, re.S)
    if not block:
        raise AssertionError("visual/tokens.css has no :root block")
    return {match.group(1).lower(): match.group(2).strip().lower()
            for match in re.finditer(r"--([\w-]+)\s*:\s*([^;]+);", block.group(1))}


def luminance(color):
    """Return WCAG relative luminance for a #rgb or #rrggbb color."""
    value = color.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    red, green, blue = (int(value[index:index + 2], 16) / 255
                        for index in (0, 2, 4))

    def linear(channel):
        return channel / 12.92 if channel <= 0.04045 else (
            (channel + 0.055) / 1.055) ** 2.4

    return (0.2126 * linear(red) + 0.7152 * linear(green)
            + 0.0722 * linear(blue))


def contrast(first, second):
    """Return the WCAG contrast ratio between two colors."""
    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


class BrandColorTests(unittest.TestCase):
    def test_tokens_have_the_new_brand_colors(self):
        tokens = css_tokens(TOKENS.read_text(encoding="utf-8"))
        self.assertEqual(tokens["gold"], "#d9a352")
        self.assertEqual(tokens["void"], "#060a16")
        self.assertEqual(tokens["muted"], "#a39c96")

    def test_mark_uses_the_new_gold(self):
        mark = MARK.read_text(encoding="utf-8")
        self.assertNotIn("#c4a882", mark.lower())
        self.assertEqual(mark.lower().count('fill="#d9a352"'), 2)

    def test_visual_has_no_old_gold(self):
        for path in sorted((ROOT / "visual").rglob("*")):
            if path.is_file():
                relative = path.relative_to(ROOT).as_posix()
                self.assertNotIn(b"c4a882", path.read_bytes().lower(),
                                 f"{relative} still has the old gold")

    def test_app_js_has_no_typed_colors(self):
        script = APP.read_text(encoding="utf-8")
        self.assertEqual(HEX_COLOR.findall(script), [])
        self.assertEqual(COLOR_FUNCTION.findall(script), [])

    def test_app_js_uses_the_color_tokens(self):
        script = APP.read_text(encoding="utf-8")
        for token in ("--gold", "--gold-hi", "--raised", "--line"):
            self.assertIn(f"var({token})", script)

    def test_text_colors_have_at_least_4_5_to_1_contrast(self):
        tokens = css_tokens(TOKENS.read_text(encoding="utf-8"))
        # Disabled buttons fade with opacity in theme.css and are left out of
        # this text contrast check; this covers the page's four text tokens.
        for text in ("body", "white", "muted", "gold"):
            for background in ("void", "card"):
                ratio = contrast(tokens[text], tokens[background])
                with self.subTest(text=text, background=background,
                                  ratio=round(ratio, 2)):
                    self.assertGreaterEqual(ratio, 4.5)


if __name__ == "__main__":
    unittest.main()
