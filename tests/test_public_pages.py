"""Acceptance tests for the public pages and contributor kit (COA-1429)."""
import json
import re
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ssot import loader  # noqa: E402
from tests.test_store import StoreCase  # noqa: E402


class PublicPagesTests(StoreCase):
    def copy_site(self):
        """Copy ssot/, templates/ and their rendered pages into a temp root."""
        root = self.tmp / "site"
        shutil.copytree(ROOT / "ssot", root / "ssot",
                        ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "templates", root / "templates")
        for template in sorted((ROOT / "templates").rglob("*.tmpl")):
            target = root / template.relative_to(ROOT / "templates").with_suffix("")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / target.relative_to(root), target)
        return root

    def test_render_public_check_passes_on_the_repository(self):
        done = self.run_tool("scripts/render_public.py", "--check")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(json.loads(done.stdout)["ok"])

    def test_a_changed_license_year_is_caught_and_rendered(self):
        root = self.copy_site()
        config_path = loader.ssot_paths(root)[loader.CONFIG_FILE]
        data = json.loads(config_path.read_text("utf-8"))
        old_year = data["launch"]["license_year"]
        new_year = old_year + 1
        data["launch"]["license_year"] = new_year
        config_path.write_text(json.dumps(data), encoding="utf-8")

        checked = self.run_tool("scripts/render_public.py", "--root", str(root),
                                "--check")
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn("LICENSE", checked.stderr)
        self.assertEqual(checked.stderr.count("Fix:"), 1)

        rendered = self.run_tool("scripts/render_public.py", "--root", str(root))
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        license_text = (root / "LICENSE").read_text("utf-8")
        self.assertIn(f"Copyright (c) {new_year} ", license_text)
        self.assertNotIn(f"Copyright (c) {old_year} ", license_text)

        checked_again = self.run_tool("scripts/render_public.py", "--root",
                                      str(root), "--check")
        self.assertEqual(checked_again.returncode, 0, checked_again.stderr)

    def test_an_unknown_template_field_is_refused_with_one_fix(self):
        root = self.copy_site()
        (root / "templates" / "BAD.md.tmpl").write_text(
            "{{launch.not_a_field}}\n", encoding="utf-8")
        done = self.run_tool("scripts/render_public.py", "--root", str(root),
                             "--check")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stderr.count("Fix:"), 1)

    def test_requirements_dev_pins_the_ssot_version(self):
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        lines = [line.strip() for line in
                 (ROOT / "requirements-dev.txt").read_text("utf-8").splitlines()
                 if line.strip() and not line.strip().startswith("#")]
        self.assertIn(f"skillspector=={launch.skillspector_version}", lines)

    def test_dry_run_skill_is_generic(self):
        text = (ROOT / "skills" / "dry-run" / "SKILL.md").read_text("utf-8")
        self.assertNotIn("/Users/", text)
        self.assertNotIn("~/", text)
        self.assertIsNone(re.search(r"[A-Z]{2,5}-[0-9]{2,}", text))

    def test_contributing_names_the_steps_in_order(self):
        text = (ROOT / "CONTRIBUTING.md").read_text("utf-8").lower()
        steps = ["dry-run", "skillspector",
                 "python3 -m unittest discover -s tests -v",
                 "bash scripts/check-cold-boot.sh"]
        positions = [text.find(step) for step in steps]
        self.assertTrue(all(position >= 0 for position in positions), positions)
        self.assertEqual(positions, sorted(positions))

    def test_pull_request_form_has_four_checkboxes(self):
        text = (ROOT / ".github" / "pull_request_template.md").read_text("utf-8")
        self.assertEqual(len(re.findall(r"^- \[ \]", text, re.M)), 4)


if __name__ == "__main__":
    unittest.main()
