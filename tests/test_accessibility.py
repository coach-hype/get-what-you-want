"""What this is: the checks behind ACCESSIBILITY.md.

Why it exists: a promise on that page fails here when it stops being true.
How to use it: python3 -m unittest tests.test_accessibility
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _folder in (ROOT / "scripts", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import art  # noqa: E402
import hero  # noqa: E402
from ssot import loader  # noqa: E402

MOVES = re.compile(r"<(animate|set\b)|@keyframes|animation\s*:", re.I)


def light(color):
    """Relative luminance, as WCAG defines it."""
    parts = [int(color[n:n + 2], 16) / 255 for n in (1, 3, 5)]
    red, green, blue = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(one, two):
    high, low = sorted((light(one), light(two)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class AccessibilityTests(unittest.TestCase):
    def setUp(self):
        self.colors = hero.tokens()[0]
        self.readme = (ROOT / "README.md").read_text("utf-8")

    def test_the_measure_itself_is_right(self):
        self.assertAlmostEqual(contrast("#000000", "#FFFFFF"), 21.0)
        self.assertLess(contrast("#777777", "#FFFFFF"), 4.5)

    def test_words_in_pictures_stand_out(self):
        for words, behind in (("white", "void"), ("body", "void"), ("muted", "void"),
                              ("gold", "void"), ("muted", "card"), ("white", "raised"),
                              ("void", "gold")):
            with self.subTest(words=words, behind=behind):
                self.assertGreaterEqual(contrast(self.colors[words], self.colors[behind]), 4.5)

    def test_every_pride_color_can_be_seen(self):
        names = [name for name in self.colors if name.startswith(("pride-", "trans-"))]
        self.assertEqual(len(names), 8)
        for name in names:
            with self.subTest(name):
                self.assertGreaterEqual(contrast(self.colors[name], self.colors["void"]), 3)

    def test_nothing_on_the_front_page_moves(self):
        shown = re.findall(r'(?:\]\(|src=")(visual/[^)"]+)', self.readme)
        self.assertGreater(len(shown), 6)
        for name in shown:
            with self.subTest(name):
                self.assertNotIn(Path(name).suffix, (".gif", ".mp4", ".webm"))
                if name.endswith(".svg"):
                    self.assertIsNone(MOVES.search((ROOT / name).read_text("utf-8")))

    def test_every_picture_has_words(self):
        for tag in re.findall(r"<img [^>]+>", self.readme):
            self.assertRegex(tag, r'alt="[^"]+"')
        self.assertNotIn("![](", self.readme)

    def test_every_code_link_opens_a_real_file(self):
        launch = loader.load_config(loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        links = [item.code for item in (*launch.memory, *launch.social_proof) if item.code]
        self.assertGreater(len(links), 4)
        for link in links:
            self.assertTrue((ROOT / link).is_file(), link)

    def test_a_stale_drawing_is_refused(self):
        self.assertEqual(art.main(["--check"]), 0)

    def test_no_question_assumes_a_gender_or_a_partner(self):
        asked = loader.read_ssot_bytes(loader.REGISTRY_FILE, ROOT).decode("utf-8")
        self.assertIsNone(re.search(
            r"\b(gender|husband|wife|boyfriend|girlfriend|his or her|he or she)\b", asked, re.I))


if __name__ == "__main__":
    unittest.main()
