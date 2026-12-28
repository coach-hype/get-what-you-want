"""The parts people copy: docs layout, demo, small examples and skills."""
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "scripts", ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import triadic  # noqa: E402
from ssot import loader  # noqa: E402
from tests.test_store import DAY, StoreCase  # noqa: E402

LINK = re.compile(r"\]\(([^)#\s]+)(?:#[^)]*)?\)")
HABITS = sorted((ROOT / "examples" / "good-habits").glob("*.py"))
READ_IN_A_MINUTE = 40


class DocsLayoutTests(StoreCase):
    """docs/ follows triADiC, and the script works in someone else's project."""

    def test_every_page_is_in_place_and_the_list_is_fresh(self):
        done = self.run_tool("scripts/triadic.py", str(ROOT), "--check")
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_only_the_named_folders_exist(self):
        folders = {path.name for path in (ROOT / "docs").iterdir() if path.is_dir()}
        self.assertEqual(folders, set(triadic.FOLDERS))

    def test_the_rule_opens_with_the_ssot_headings(self):
        wanted = list(loader.load_config().docs.amnesiac_headings)
        self.assertEqual(list(triadic.leads(ROOT / "docs")), wanted)
        opening = (ROOT / "docs" / "TRIADIC.md").read_text("utf-8").split("\n## ")[0]
        self.assertEqual(re.findall(r"^\*\*(.+?):\*\*", opening, re.M), wanted)

    def test_it_works_in_a_project_without_ssot(self):
        """The files the how-to names are enough, and a stray page is caught."""
        mine = self.tmp / "my-project"
        (mine / "docs" / "2-how-to").mkdir(parents=True)
        (mine / "scripts").mkdir()
        shutil.copy2(ROOT / "docs" / "TRIADIC.md", mine / "docs")
        shutil.copy2(ROOT / "scripts" / "triadic.py", mine / "scripts")
        opening = (ROOT / "docs" / "TRIADIC.md").read_text("utf-8").split("\n![")[0]
        (mine / "docs" / "2-how-to" / "page.md").write_text(opening, "utf-8")

        def run():
            return subprocess.run([sys.executable, "scripts/triadic.py"], cwd=mine,
                                  capture_output=True, text=True)

        good = run()
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        self.assertIn("2-how-to/page.md", (mine / "docs" / "README.md").read_text("utf-8"))
        (mine / "docs" / "notes").mkdir()
        (mine / "docs" / "notes" / "stray.md").write_text("# Stray\n", "utf-8")
        bad = run()
        self.assertEqual(bad.returncode, 1)
        self.assertIn("stray.md: not in a triADiC folder", bad.stdout)
        (mine / "docs" / "notes" / "stray.md").rename(mine / "docs" / "stray.txt")
        self.assertIn("stray.txt: not in a triADiC folder", run().stdout)

    def test_a_drifted_copy_of_the_rule_is_caught(self):
        """An edit here fails, a change in the original fails, --update fixes it."""
        mine, original = self.tmp / "mine", self.tmp / "original"
        for folder in (mine / "docs", mine / "scripts", original):
            folder.mkdir(parents=True)
        for name in ("TRIADIC.md", "triadic.svg"):
            shutil.copy2(ROOT / "docs" / name, mine / "docs")
            shutil.copy2(ROOT / "docs" / name, original)
        shutil.copy2(ROOT / "scripts" / "check_triadic_copy.py", mine / "scripts")

        def check(*args):
            return subprocess.run(
                [sys.executable, str(mine / "scripts" / "check_triadic_copy.py"),
                 *map(str, args)], capture_output=True, text=True).returncode

        def edit(folder, old, new):
            page = folder / "TRIADIC.md"
            text = page.read_text("utf-8")
            self.assertIn(old, text)
            page.write_text(text.replace(old, new), "utf-8")

        self.assertEqual((check(), check(original)), (0, 0))
        edit(original, "Amnesiac Protocol", "[Amnesiac Protocol](../private.md)")
        self.assertEqual(check(original), 0, "a link is not a change to the rule")
        edit(mine / "docs", "One file, one job.", "Many jobs.")
        self.assertEqual(check(), 1)
        edit(mine / "docs", "Many jobs.", "One file, one job.")
        edit(original, "One file, one job.", "One page, one job.")
        self.assertEqual((check(), check(original)), (0, 1))
        self.assertEqual(check(original, "--update"), 0)
        self.assertEqual(check(original), 0)

    def test_every_link_between_files_works(self):
        listed = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "*.md"],
                                cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
        broken = [f"{name}: {target}" for name in listed if name and (ROOT / name).exists()
                  and not name.startswith("runner/packets/")  # old tickets, kept as sent
                  for target in LINK.findall((ROOT / name).read_text("utf-8"))
                  if "://" not in target and not ((ROOT / name).parent / target).exists()]
        self.assertEqual(broken, [])


class DemoTests(StoreCase):
    """What the pages show is what the code does."""

    def test_the_readme_shows_the_real_demo(self):
        done = self.run_tool("examples/demo.py")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(done.stdout.rstrip(), (ROOT / "README.md").read_text("utf-8"))

    def test_the_demo_leaves_the_real_answers_alone(self):
        self.run_tool("examples/demo.py")
        self.assertEqual(list(self.answers.iterdir()), [])


class HabitTests(unittest.TestCase):
    """Each example is short, runs alone, and is shown with its real output."""

    def test_each_one_runs_alone_and_stays_short(self):
        page = (ROOT / "examples" / "good-habits" / "README.md").read_text("utf-8")
        self.assertTrue(HABITS)
        for path in HABITS:
            with self.subTest(path.name):
                self.assertLessEqual(len(path.read_text("utf-8").splitlines()),
                                     READ_IN_A_MINUTE)
                done = subprocess.run([sys.executable, "-I", str(path)],
                                      capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(done.stdout.rstrip(), page)


class SkillFolderTests(unittest.TestCase):
    """Every skill under skills/ follows the Agent Skills format."""

    def test_name_matches_folder_and_description_says_when(self):
        for path in sorted((ROOT / "skills").glob("*/SKILL.md")):
            with self.subTest(path.parent.name):
                text = path.read_text("utf-8")
                self.assertIn(f"\nname: {path.parent.name}\n", text)
                description = re.search(r"^description: (.+)$", text, re.M)[1]
                self.assertIn("Use ", description)
                self.assertRegex(description, r"[Nn]ot for|never for")
                self.assertIn("Example", text)


class MoveTests(StoreCase):
    """Commands that moved do not fail quietly for someone with an old skill."""

    def next_turn(self):
        done = self.run_tool("flow_runner.py", "--date", DAY, "--next")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(json.loads(done.stdout)["next_question"])
        return done.stderr

    def test_an_old_installed_skill_is_named_with_its_fix(self):
        folder = self.tmp / "skill"
        self.config["install"]["skill_dirs"] = [str(folder)]
        self.config["install"]["backup_dir"] = str(self.tmp / "backups")
        self.save_config()
        folder.mkdir()  # a copy made by the installer before 3.3.0
        (folder / "BUNDLE_DIR").write_text(f"{ROOT}\n", "utf-8")
        (folder / "SKILL.md").write_text("python3 store.py", "utf-8")
        warned = self.next_turn()
        self.assertIn(str(folder), warned)
        self.assertEqual(warned.count("Fix:"), 1)
        self.run_tool("scripts/install_skill.py")
        self.assertEqual(self.next_turn(), "")


if __name__ == "__main__":
    unittest.main()
