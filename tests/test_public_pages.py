"""Acceptance tests for the public pages and contributor kit (COA-1429)."""
import contextlib
import io
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

from ssot import LOWEST_PYTHON, loader  # noqa: E402
from tests.test_store import StoreCase  # noqa: E402


PRIVATE_PATHS = (
    (r"(^|/)answers-[^/]*\.md$", ("tests/", "baseline/")),
    (r"(^|/)\.reply-obligations/", ()),
    (r"(^|/)config\.json$", ()),
    (r"(^|/)\.env$", ()),
    (r"(^|/)state/", ()),
    (r"(^|/)store\.db$", ()),
)


class PublicPagesTests(StoreCase):
    def copy_site(self, name="site"):
        """Copy ssot/, templates/ and their rendered pages into a temp root."""
        root = self.tmp / name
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
        data = loader.spoken_view(json.loads(config_path.read_text("utf-8")))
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

    def test_readme_shows_launch_copy_and_credits(self):
        config = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT)
        launch = config.launch
        readme = (ROOT / "README.md").read_text("utf-8")
        self.assertEqual(readme.splitlines()[0], f"# {launch.tagline}")
        for text in (launch.technical_statement, launch.plain_statement,
                     launch.origin_hook, launch.article_title):
            self.assertIn(text, readme)
        head = "\n".join(readme.splitlines()[:45])
        self.assertIn("Dan Koe", head)
        self.assertIn("Ariana Pineda", head)
        attribution = loader.load_registry(ROOT).about.attribution
        links = re.findall(r"https://[^\s,)]+", attribution)
        self.assertTrue(links)
        for link in links:
            self.assertIn(link, head)

    def test_readme_has_a_live_test_badge_under_the_tagline(self):
        config = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT)
        lines = (ROOT / "README.md").read_text("utf-8").splitlines()
        after = lines.index(f"**{config.launch.second_line}**<br>") + 1
        status = next(line for line in lines[after:] if line.strip())
        runs = f"{config.launch.repo_url}/actions/workflows/{config.launch.test_workflow}"
        self.assertIn(f"[![Test lab]({runs}/badge.svg?branch=main)]({runs})", status)
        self.assertTrue((ROOT / ".github" / "workflows" / config.launch.test_workflow).is_file())
        self.assertIn(f"{config.launch.license_name} license", status)
        self.assertIn(f"Python {'.'.join(map(str, LOWEST_PYTHON))} or newer", status)
        self.assertNotIn("img.shields.io", "\n".join(lines), "a typed badge proves nothing")

    def test_every_assistant_gets_one_whole_message_on_the_page_and_in_its_setup(self):
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        readme = (ROOT / "README.md").read_text("utf-8")
        start = readme.index("## Start here")
        for host in launch.start.hosts:
            message = launch.start.text_for(host, launch.repo_url)
            with self.subTest(host=host.name):
                self.assertIn(launch.repo_url, message)
                self.assertNotIn("{", message)
                self.assertIn(message, readme[start:])
                page = ROOT / host.setup_page
                self.assertIn(message, page.read_text("utf-8"))
        self.assertLess(readme.index("```text", start), readme.index("```bash", start),
                        "the message to paste comes before any terminal step")

    def test_a_stuck_person_has_a_form_and_both_pages_link_to_it(self):
        form = ROOT / ".github" / "ISSUE_TEMPLATE" / "i-got-stuck.md"
        text = form.read_text("utf-8")
        for asked in ("Start here", "My assistant", "My computer", "last message"):
            self.assertIn(asked, text)
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        link = f"{launch.repo_url}/issues/new?template={form.name}"
        for page in ("README.md", "CONTRIBUTING.md"):
            with self.subTest(page=page):
                self.assertIn(link, (ROOT / page).read_text("utf-8"))

    def test_readme_pictures_exist_and_have_words_for_a_screen_reader(self):
        readme = (ROOT / "README.md").read_text("utf-8")
        shown = re.findall(r"!\[([^\]]*)\]\((visual/[^)]+)\)", readme)
        shown += [(alt, src) for src, alt in
                  re.findall(r'<img src="(visual/[^"]+)"[^>]*alt="([^"]*)">', readme)]
        whole = re.findall(r'<img src="[^"]+" width="[^"]+" alt="[^"]+">', readme)
        self.assertEqual(len(whole), readme.count("<img "),
                         "a picture has no words, or a quote mark broke them")
        self.assertIn("visual/hero.png", [src for _, src in shown])
        for alt, src in shown:
            with self.subTest(picture=src):
                self.assertTrue(alt.strip())
                self.assertTrue((ROOT / src).is_file())
        for src in re.findall(r'srcset="([^"]+)"', readme):
            with self.subTest(phone_picture=src):
                self.assertTrue((ROOT / src).is_file())

    def test_a_stale_banner_or_demo_picture_is_refused(self):
        scripts = str(ROOT / "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import demo_svg
        import hero
        import showcase
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(hero.main(["--check"]), 0)
            self.assertEqual(demo_svg.main(["--check"]), 0)
            self.assertEqual(showcase.main(["--check"]), 0)
            with mock.patch.object(showcase, "year", return_value="<svg/>"):
                self.assertEqual(showcase.main(["--check"]), 1)
            with mock.patch.object(hero, "draw", return_value="<svg/>"):
                self.assertEqual(hero.main(["--check"]), 1)
            with mock.patch.object(demo_svg, "demo_output", return_value="You | Something new"):
                self.assertEqual(demo_svg.main(["--check"]), 1)

    def test_python_badge_reads_lowest_python(self):
        scripts = str(ROOT / "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import render_public
        with mock.patch.object(render_public, "LOWEST_PYTHON", (3, 13)):
            self.assertEqual(
                render_public.render("{{ssot.lowest_python}}", None), "3.13")

    def test_changed_ssot_values_change_the_readme_facts(self):
        root = self.copy_site()
        config_path = loader.ssot_paths(root)[loader.CONFIG_FILE]
        data = loader.spoken_view(json.loads(config_path.read_text("utf-8")))
        old_score = data["launch"]["skillspector_score"]
        new_score = old_score + 1
        old_license = data["launch"]["license_name"]
        new_license = "Changed-License"
        data["launch"]["skillspector_score"] = new_score
        data["launch"]["license_name"] = new_license
        config_path.write_text(json.dumps(data), encoding="utf-8")

        rendered = self.run_tool("scripts/render_public.py", "--root", str(root))
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        readme = (root / "README.md").read_text("utf-8")
        self.assertIn(f"scores {new_score} on", readme)
        self.assertNotIn(f"scores {old_score} on", readme)
        self.assertIn(f"{new_license} license", readme)
        self.assertNotIn(f"{old_license} license", readme)

    def test_other_products_are_a_separate_block_that_links_straight_to_their_own_sites(self):
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        readme = (ROOT / "README.md").read_text("utf-8")
        before, section = readme.split(f"## {launch.products_title}\n", 1)
        section = section.split("\n## ", 1)[0]
        self.assertIn(launch.products_intro, section)
        self.assertIn("Each one is separate", launch.products_intro)
        positions = []
        for product in launch.products:
            with self.subTest(product=product.name):
                link = f'<a href="{product.url}">{product.name}</a>'
                self.assertIn(link, section)
                positions.append(section.index(link))
                self.assertIn(f'<a href="{product.url}"><img src="{product.file}"', section)
                self.assertIn(product.line, section)
                self.assertNotIn(f'"{product.url}"', before)
                self.assertTrue((ROOT / product.file).is_file())
        self.assertEqual(positions, sorted(positions))
        links = set(re.findall(r'(?:href="|\]\()([^")]+)', section))
        self.assertEqual(links, {product.url for product in launch.products},
                         "this block sends people to the products and nowhere else")

    def test_the_score_and_the_six_files_on_the_front_page_are_true(self):
        page = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch.page
        card = (ROOT / "docs" / "3-reference" / "repo-scorecard.md").read_text("utf-8")
        got, out_of = map(int, re.search(
            r"^\| \*\*Total\*\* .*\*\*(\d+) of (\d+)\*\* \|$", card, re.M).groups())
        self.assertIn(f"{got} out of {out_of}", page["scored"])
        self.assertIn(f"The {out_of - got} points we missed", page["scored_why"])
        files = list((ROOT / "examples" / "good-habits").glob("*.py"))
        self.assertEqual(len(files), 6)
        longest = max(len(file.read_text("utf-8").splitlines()) for file in files)
        self.assertIn(f"{longest} lines or fewer", page["six_files_why"])

    def test_changed_ssot_values_change_the_readme_copy(self):
        root = self.copy_site()
        config_path = loader.ssot_paths(root)[loader.CONFIG_FILE]
        data = loader.spoken_view(json.loads(config_path.read_text("utf-8")))
        old_url = data["launch"]["products"][1]["url"]
        new_url = "https://changed.example/item"
        old_plain = data["launch"]["plain_statement"]
        new_plain = "A changed plain statement for the copy test."
        data["launch"]["products"][1]["url"] = new_url
        data["launch"]["plain_statement"] = new_plain
        config_path.write_text(json.dumps(data), encoding="utf-8")

        rendered = self.run_tool("scripts/render_public.py", "--root", str(root))
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        readme = (root / "README.md").read_text("utf-8")
        self.assertIn(new_plain, readme)
        self.assertNotIn(old_plain, readme)
        self.assertIn(new_url, readme)
        self.assertNotIn(old_url, readme)

    def test_the_journey_names_each_character_with_a_real_question(self):
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        readme = (ROOT / "README.md").read_text("utf-8")
        section = readme.split(f"## {launch.journey_title}\n", 1)[1].split("\n## ", 1)[0]
        asked = {q.key: q.question for phase in loader.load_registry(ROOT).phases
                 for q in phase.questions}
        for pattern in launch.patterns:
            with self.subTest(pattern=pattern.name):
                self.assertIn(f'| {pattern.name} | "{pattern.says}" | {pattern.does} | '
                              f"{asked[pattern.ask]} |", section)
        for crown in launch.crowns:
            self.assertIn(crown, section)
        self.assertIn("Robert Moore and Douglas Gillette", section)
        self.assertIn("examples are ours", section)

    def test_jung_moore_and_gillette_are_described_from_sources_with_the_limits_said(self):
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        readme = (ROOT / "README.md").read_text("utf-8")
        for entry in launch.lineage:
            with self.subTest(claim=entry.claim):
                self.assertIn(f"- {entry.claim} ([source]({entry.url}))", readme)
                self.assertTrue(entry.url.startswith("https://"))
        self.assertIn(launch.lineage_closing, readme)
        for page in ("README.md", "CREDITS.md"):
            self.assertNotIn("not tested research", (ROOT / page).read_text("utf-8"))

    def test_the_numbers_in_the_copy_match_the_questions(self):
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        count = {phase.phase: len(phase.questions) for phase in loader.load_registry(ROOT).phases}
        self.assertEqual(count["morning_excavation"], 13)
        self.assertIn("Thirteen questions", launch.year[0].why)
        self.assertEqual(count["daytime"], 6)
        self.assertIn("Six short check-ins", launch.year[1].why)

    def test_the_scan_result_is_shown_whole(self):
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        report = json.loads((ROOT / "visual" / "scan.json").read_text("utf-8"))
        listed = subprocess.run(["git", "ls-files", "SKILL.md", "*/SKILL.md"], cwd=ROOT,
                                capture_output=True, text=True).stdout.split()
        if listed:
            self.assertEqual({item["name"] for item in report["skills"]}, set(listed))
        self.assertEqual(launch.skillspector_files, len(report["skills"]))
        self.assertEqual({item["score"] for item in report["skills"]}, {launch.skillspector_score})
        self.assertEqual((report["version"], report["date"]),
                         (launch.skillspector_version, launch.skillspector_date))
        section = (ROOT / "README.md").read_text("utf-8").split("## Is it safe?\n", 1)[1]
        section = section.split("\n## ", 1)[0]
        self.assertIn(f"it says {report['whole']['score']} out of 100: don't install", section)
        self.assertIn("doesn't endorse it", section)

    def test_readme_shows_social_proof_block_after_see_it_work(self):
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        readme = (ROOT / "README.md").read_text("utf-8")
        see = readme.index("## See it work")
        proof = readme.index("## What it's built on")
        later = readme.index("## Inspired by Dan Koe")
        self.assertLess(see, proof)
        self.assertLess(proof, later)
        block = readme[proof:later]
        self.assertIn(launch.social_proof_intro, block)
        self.assertIn(launch.social_proof_closing, block)
        self.assertIn("Dan Koe", block)
        self.assertTrue(4 <= len(launch.social_proof) <= 6)
        self.assertIn(launch.evidence_intro, block)
        for entry in (*launch.social_proof, *launch.evidence):
            self.assertIn(entry.claim, block)
            self.assertIn(f"({entry.url})", block)
            self.assertRegex(entry.checked_on, r"^\d{4}-\d{2}-\d{2}$")

    def test_social_proof_links_are_https_or_an_existing_repo_file(self):
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        for entry in launch.social_proof:
            with self.subTest(entry.claim):
                if entry.url.startswith("https://"):
                    continue
                path = Path(entry.url)
                self.assertFalse(path.is_absolute())
                self.assertNotIn("..", path.parts)
                self.assertTrue((ROOT / path).is_file(), entry.url)

    def test_letter_proof_entry_points_at_the_launch_letter_url(self):
        root = self.copy_site()
        config_path = loader.ssot_paths(root)[loader.CONFIG_FILE]
        data = json.loads(config_path.read_text("utf-8"))
        first = data["launch"]["social_proof"][0]
        self.assertNotIn("url", first)
        self.assertEqual(first["url_field"], "letter_url")
        loaded = loader.load_config(config_path, root)
        self.assertEqual(loaded.launch.social_proof[0].url,
                         loaded.launch.letter_url)

    def test_changed_ssot_social_proof_copy_changes_the_readme_block(self):
        root = self.copy_site()
        config_path = loader.ssot_paths(root)[loader.CONFIG_FILE]
        data = loader.spoken_view(json.loads(config_path.read_text("utf-8")))
        old_claim = data["launch"]["social_proof"][0]["claim"]
        new_claim = "A changed proof claim for the copy test."
        old_intro = data["launch"]["social_proof_intro"]
        new_intro = "A changed intro for the copy test."
        old_link = data["launch"]["social_proof"][1]["url"]
        new_link = "https://changed.example/proof"
        data["launch"]["social_proof"][0]["claim"] = new_claim
        data["launch"]["social_proof_intro"] = new_intro
        data["launch"]["social_proof"][1]["url"] = new_link
        config_path.write_text(json.dumps(data), encoding="utf-8")

        rendered = self.run_tool("scripts/render_public.py", "--root", str(root))
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        readme = (root / "README.md").read_text("utf-8")
        self.assertIn(new_claim, readme)
        self.assertNotIn(old_claim, readme)
        self.assertIn(new_intro, readme)
        self.assertNotIn(old_intro, readme)
        self.assertIn(new_link, readme)
        self.assertNotIn(old_link, readme)

    def test_social_proof_entry_without_url_or_checked_on_is_refused(self):
        for change in ("no_url", "no_url_field", "no_checked_on"):
            with self.subTest(change):
                root = self.copy_site(change)
                config_path = loader.ssot_paths(root)[loader.CONFIG_FILE]
                data = loader.spoken_view(json.loads(config_path.read_text("utf-8")))
                if change == "no_url":
                    data["launch"]["social_proof"][1].pop("url")
                elif change == "no_url_field":
                    data["launch"]["social_proof"][0].pop("url_field")
                else:
                    data["launch"]["social_proof"][1].pop("checked_on")
                config_path.write_text(json.dumps(data), encoding="utf-8")
                done = self.run_tool("scripts/render_public.py", "--root",
                                     str(root), "--check")
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn("REFUSED", done.stderr)
                self.assertIn("Fix:", done.stderr)

    def test_day_pictures_render_and_every_file_is_listed_in_the_art_license(self):
        launch = loader.load_config(
            loader.ssot_paths(ROOT)[loader.CONFIG_FILE], ROOT).launch
        readme = (ROOT / "README.md").read_text("utf-8")
        license_text = (ROOT / "visual" / "LICENSE-ART.md").read_text("utf-8")
        self.assertGreaterEqual(len(launch.day_pictures), 3)
        self.assertIn("visual/show/day.webp", readme)
        for picture in launch.day_pictures:
            with self.subTest(picture.file):
                self.assertIn(picture.alt, readme)
                self.assertIn(picture.caption, readme)
                self.assertTrue((ROOT / picture.file).is_file(), picture.file)
                self.assertIn(f"`art/{Path(picture.file).name}`", license_text)

    def test_changed_ssot_day_picture_changes_the_readme(self):
        root = self.copy_site()
        config_path = loader.ssot_paths(root)[loader.CONFIG_FILE]
        data = loader.spoken_view(json.loads(config_path.read_text("utf-8")))
        old_caption = data["launch"]["day_pictures"][0]["caption"]
        new_caption = "A changed day caption for the copy test."
        data["launch"]["day_pictures"][0]["caption"] = new_caption
        config_path.write_text(json.dumps(data), encoding="utf-8")
        rendered = self.run_tool("scripts/render_public.py", "--root", str(root))
        self.assertEqual(rendered.returncode, 0, rendered.stderr)
        readme = (root / "README.md").read_text("utf-8")
        self.assertIn(new_caption, readme)
        self.assertNotIn(old_caption, readme)

    def test_no_answers_state_or_config_are_tracked(self):
        listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT,
                                capture_output=True, text=True)
        files = listed.stdout.split("\0") if listed.returncode == 0 else []
        files = [name for name in files if name]
        hits = []
        for name in files:
            for pattern, skipped in PRIVATE_PATHS:
                if any(name.startswith(prefix) for prefix in skipped):
                    continue
                if re.search(pattern, name):
                    hits.append(name)
        self.assertEqual(hits, [])

    def test_pull_request_form_has_four_checkboxes(self):
        text = (ROOT / ".github" / "pull_request_template.md").read_text("utf-8")
        self.assertEqual(len(re.findall(r"^- \[ \]", text, re.M)), 4)


if __name__ == "__main__":
    unittest.main()
