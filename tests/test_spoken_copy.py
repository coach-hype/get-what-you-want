"""The guardrail for spoken words passes here, and fails when it should.

What this is: tests for scripts/check_spoken_copy.py and the two-field lines.
Why it exists: a check that cannot fail would let builder notes be read aloud.
Benefits: each rule is broken on purpose in a copy, and must be refused.
How to use: run `python3 -m unittest tests.test_spoken_copy -v`.
Next step: read docs/4-explanation/anatomy-of-this-repo.md.
"""
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "scripts", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import check_spoken_copy as guard  # noqa: E402
from ssot import loader  # noqa: E402

WHY = ROOT / "docs" / "4-explanation" / "why"


class CopyCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for folder in ("ssot", "flow"):
            shutil.copytree(ROOT / folder, self.root / folder,
                            ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(ROOT / "flow_runner.py", self.root)

    def edit(self, name, change):
        path = loader.ssot_paths(self.root)[name]
        data = json.loads(path.read_bytes())
        change(data)
        path.write_text(json.dumps(data), encoding="utf-8")

    def question(self, data):
        return data["phases"][0]["questions"][0]["question"]


class GuardTests(CopyCase):
    def test_this_repo_passes(self):
        self.assertEqual(guard.check(), [])
        self.assertEqual(guard.check(self.root), [])

    def test_each_word_rule_refuses_and_points_to_its_pages(self):
        cases = {"you should rest": "no-should.md",
                 "rest now (builder: ask twice)": "no-builder-notes.md",
                 "Muse will ask": "no-tool-names.md",
                 "as Fiore says": "no-author-names.md"}
        for words, card in cases.items():
            with self.subTest(words):
                self.setUp()
                self.edit(loader.REGISTRY_FILE, lambda d: self.question(d).update(
                    spoken=words))
                problems = guard.check(self.root)
                self.assertTrue(problems)
                self.assertIn(f"docs/4-explanation/why/{card}", problems[0])
                self.assertIn("anatomy-of-this-repo.md", problems[0])

    def test_builder_note_may_hold_anything(self):
        self.edit(loader.REGISTRY_FILE, lambda d: self.question(d).update(
            builder_note="Muse should read Fiore (chapter 3)."))
        self.assertEqual(guard.check(self.root), [])

    def test_own_settings_file_with_plain_strings_is_checked(self):
        data = loader.spoken_view(json.loads(
            loader.read_ssot_bytes(loader.CONFIG_FILE, self.root)))
        data["wording"]["paused"] = "You should rest."
        own = self.root / "mine.json"
        own.write_text(json.dumps(data), "utf-8")
        problems = guard.check(self.root, own=own)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("wording.paused", problems[0])

    def test_a_shipped_line_without_two_fields_is_refused(self):
        self.edit(loader.REGISTRY_FILE, lambda d: d["phases"][0]["questions"][0]
                  .update(question="A plain string?"))
        with self.assertRaisesRegex(loader.SsotError, "builder_note"):
            guard.check(self.root)

    def test_a_line_typed_into_code_is_refused(self):
        for source in ('out = {"say": "Good work today."}',
                       'response = f"Saved for {date} now."',
                       'make_acknowledgement("x", "All done here.")',
                       'action.get("message", "Day complete.")\nsay = "All done."'):
            with self.subTest(source):
                (self.root / "flow" / "typed.py").write_text(source, "utf-8")
                problems = guard.check(self.root)
                self.assertTrue(problems)
                self.assertIn("lines-live-in-ssot.md", problems[0])

    def test_a_copied_spoken_line_is_refused_anywhere_in_code(self):
        words = loader.load_config().wording.paused
        (self.root / "flow" / "typed.py").write_text(f"X = {words!r}\n", "utf-8")
        self.assertTrue(guard.check(self.root))


class TwoFieldTests(unittest.TestCase):
    def test_code_gets_the_spoken_words_and_never_the_note(self):
        dumped = (loader.load_registry().model_dump_json()
                  + loader.load_config().model_dump_json())
        self.assertNotIn('"builder_note":', dumped)
        for path in [ROOT / "flow_runner.py", *(ROOT / "flow").glob("*.py")]:
            self.assertNotIn("builder_note", path.read_text("utf-8"), path.name)

    def test_an_older_own_config_still_loads(self):
        data = loader.spoken_view(json.loads(
            loader.read_ssot_bytes(loader.CONFIG_FILE)))
        del data["replies"]
        with tempfile.TemporaryDirectory() as temp:
            own = Path(temp) / "old.json"
            own.write_text(json.dumps(data), "utf-8")
            loaded = loader.load_config(own)
        self.assertEqual(loaded.replies, loader.load_config(
            loader.ssot_paths()[loader.CONFIG_FILE]).replies)


class PageTests(unittest.TestCase):
    def test_every_rule_has_a_why_card(self):
        for rule in loader.load_language_rules().rules:
            self.assertTrue((ROOT / rule.why_card).is_file(), rule.why_card)

    def test_each_settings_file_opens_with_the_same_explanation(self):
        opening = set()
        for name in (*loader.SSOT_FILES, loader.RULES_FILE):
            data = json.loads((ROOT / name).read_bytes())
            self.assertEqual(next(iter(data)), "_about", name)
            self.assertEqual(next(iter(data["_about"])), "anatomy", name)
            opening.add(data["_about"]["anatomy"])
        self.assertEqual(len(opening), 1)
        self.assertIn(loader.load_language_rules().anatomy_page, opening.pop())

    def test_research_quotes_in_why_cards_are_word_for_word(self):
        checked = 0
        for card in WHY.glob("*.md"):
            source = None
            for line in card.read_text("utf-8").splitlines():
                link = re.search(r"\]\((\.\./evidence/[^)#]+)\)", line)
                if link:
                    source = (card.parent / link.group(1)).read_text("utf-8")
                elif line.startswith("> ") and source:
                    self.assertIn(line[2:], source, card.name)
                    checked += 1
                elif line.startswith("## "):
                    source = None
        self.assertGreater(checked, 3)


if __name__ == "__main__":
    unittest.main()
