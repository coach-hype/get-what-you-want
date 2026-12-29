"""Tests for the short skill, its installer and its evals (COA-1424)."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

from ssot import loader  # noqa: E402
from tests.test_store import StoreCase  # noqa: E402


class SkillTextTests(StoreCase):
    def skill_text(self):
        return (ROOT / "SKILL.md").read_text(encoding="utf-8")

    def test_live_files_fit_the_budget(self):
        skill = loader.load_config().skill
        size = sum((ROOT / name).stat().st_size for name in skill.live_files)
        budget = skill.live_budget_bytes
        self.assertLessEqual(
            size, budget,
            f"the always-loaded skill files are {size} bytes; the budget is "
            f"{budget} bytes. Fix: move detail into references/",
        )

    def test_skill_is_short_with_minimal_front_matter(self):
        text = self.skill_text()
        lines = text.splitlines()
        self.assertLess(len(lines), 500)  # ssot-ok: skill line limit
        self.assertEqual(lines[0], "---")
        closing = lines.index("---", 1)
        fields = {}
        for line in lines[1:closing]:
            match = re.match(r"^([A-Za-z_][A-Za-z0-9_-]*):\s*(.*)$", line)
            self.assertIsNotNone(match, f"bad front matter line: {line!r}")
            fields[match.group(1)] = match.group(2).strip()
        self.assertEqual(set(fields), {"name", "description"})
        name = fields["name"].strip("\"'")
        self.assertRegex(name, r"^[a-z]+(-[a-z]+)*$")
        description = fields["description"].strip().strip("\"'")
        self.assertTrue(description)

    def test_crisis_block_holds_the_ssot_protocol_exactly(self):
        text = self.skill_text()
        match = re.search(
            r"^## Crisis comes first\s*$\n(.*?)(?=^## |\Z)",
            text, re.MULTILINE | re.DOTALL,
        )
        self.assertIsNotNone(match)
        quoted = []
        for line in match.group(1).splitlines():
            if line.startswith(">"):
                line = line[1:]
                if line.startswith(" "):
                    line = line[1:]
                quoted.append(line)
        crisis_text = "\n".join(quoted)
        protocol = self.config["playbook"]["crisis_protocol"]
        self.assertIn(protocol, crisis_text)

    def test_every_state_id_is_named_in_the_skill(self):
        text = self.skill_text()
        for state in self.config["playbook"]["states"]:
            self.assertIn(state["state_id"], text)

    def test_every_python_command_names_an_existing_file(self):
        text = self.skill_text()
        names = re.findall(r"python3\s+([A-Za-z0-9_./-]+\.py)\b", text)
        self.assertTrue(names)
        for name in names:
            self.assertTrue(
                (ROOT / name).is_file(),
                f"SKILL.md names missing command file {name}",
            )

    def test_playbook_check_passes(self):
        proc = self.run_tool("flow/playbook.py", "check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["ok"])


class InstallerTests(StoreCase):
    def set_dirs(self, *folders):
        self.backups = self.tmp / "backups"
        self.config["install"]["skill_dirs"] = [str(folder) for folder in folders]
        self.config["install"]["backup_dir"] = str(self.backups)
        self.save_config()

    def install(self, *args):
        return self.run_tool("scripts/install_skill.py", *args)

    def test_an_old_copy_is_backed_up_and_linked(self):
        old, new = self.tmp / "old-copy", self.tmp / "parent" / "new"
        old.mkdir()
        (old / "SKILL.md").write_text("old skill", encoding="utf-8")
        (old / "notes.txt").write_text("keep this file", encoding="utf-8")
        self.set_dirs(old, new)
        before = (ROOT / "SKILL.md").read_bytes()

        failed = self.install("--check")
        self.assertEqual(failed.returncode, 1)
        self.assertEqual(failed.stderr.count("Fix:"), 1, failed.stderr)
        self.assertIn(str(old), failed.stderr)
        self.assertFalse(new.parent.exists())
        self.assertFalse(old.is_symlink())

        installed = self.install()
        self.assertEqual(installed.returncode, 0, installed.stderr)
        report = json.loads(installed.stdout)
        self.assertTrue(report["changed"])
        for folder in (old, new):
            self.assertTrue(folder.is_symlink())
            self.assertTrue(folder.samefile(ROOT))
        backup = Path(report["folders"][0]["backup"])
        self.assertTrue(backup.is_relative_to(self.backups))
        self.assertEqual((backup / "SKILL.md").read_text("utf-8"), "old skill")
        self.assertEqual((backup / "notes.txt").read_text("utf-8"), "keep this file")
        self.assertIsNone(report["folders"][1]["backup"])
        self.assertEqual((ROOT / "SKILL.md").read_bytes(), before)

        again = self.install()
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertFalse(json.loads(again.stdout)["changed"])
        checked = self.install("--check")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        self.assertEqual(len(list(self.backups.iterdir())), 1)

    def test_a_link_to_somewhere_else_is_moved_here(self):
        other, broken = self.tmp / "other", self.tmp / "broken"
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / "notes.txt").write_text("untouched", encoding="utf-8")
        other.symlink_to(elsewhere)
        broken.symlink_to(self.tmp / "gone")
        self.set_dirs(other, broken)
        self.assertEqual(self.install("--check").returncode, 1)
        self.assertEqual(self.install().returncode, 0)
        self.assertTrue(other.samefile(ROOT) and broken.samefile(ROOT))
        self.assertEqual((elsewhere / "notes.txt").read_text("utf-8"), "untouched")

    def test_a_folder_that_overlaps_the_bundle_is_refused(self):
        for folder in (ROOT.parent, ROOT / "skills"):
            with self.subTest(folder=folder):
                self.set_dirs(folder)
                refused = self.install()
                self.assertEqual(refused.returncode, 1)
                self.assertIn("overlaps this bundle", refused.stderr)
                self.assertFalse(folder.is_symlink())
                self.assertFalse(self.backups.exists())

    def test_a_config_without_a_backup_folder_still_loads(self):
        self.set_dirs()
        del self.config["install"]["backup_dir"]
        self.save_config()
        self.assertEqual(self.install().returncode, 0)

    def test_empty_list_reports_nothing_to_install(self):
        self.set_dirs()
        for args in ((), ("--check",)):
            proc = self.install(*args)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertTrue(report["ok"])
            self.assertIn("no install folders are listed", report["message"])


class EvalTests(StoreCase):
    def test_eval_check_passes_on_the_repository_file(self):
        proc = self.run_tool("scripts/check_skill_evals.py")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report["should_trigger"], 8)
        self.assertEqual(report["should_not_trigger"], 8)
        self.assertEqual(len(report["turns"]), 3)
        self.assertTrue(all(turn["ok"] for turn in report["turns"]))

    def write_evals(self, data):
        path = self.tmp / "evals-copy.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_eval_check_catches_a_wrong_outcome(self):
        data = json.loads(
            (ROOT / "evals" / "skill-evals.json").read_text(encoding="utf-8"))
        data["sample_session"]["turns"][0]["outcome"] = "wrong_outcome"
        path = self.write_evals(data)
        proc = self.run_tool("scripts/check_skill_evals.py", "--evals", str(path))
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        self.assertFalse(report["ok"])
        self.assertTrue(report["mismatches"])

    def test_eval_check_catches_a_duplicate_prompt(self):
        data = json.loads(
            (ROOT / "evals" / "skill-evals.json").read_text(encoding="utf-8"))
        data["should_trigger"][1] = data["should_trigger"][0]
        path = self.write_evals(data)
        proc = self.run_tool("scripts/check_skill_evals.py", "--evals", str(path))
        self.assertEqual(proc.returncode, 1)
        report = json.loads(proc.stdout)
        self.assertFalse(report["ok"])
        self.assertTrue(report["duplicates"])


if __name__ == "__main__":
    unittest.main()
