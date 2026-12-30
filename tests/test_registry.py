"""Acceptance tests for COA-1406 canonical registry and configuration.

All temporary answers live in fresh synthetic temp directories. Tests never
read the live answers directory and prove:
  - question/slot counts derive from ssot/registry.json and match approved totals;
  - schedule content is out of question content and driven by config;
  - new answer headers carry timezone-aware ISO timestamps in the configured
    timezone;
  - legacy answer files parse unchanged through both runner and baseline tools;
  - core Python code contains no hardcoded Eastern Time assumption.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import registry as registry_mod  # noqa: E402
from baseline import measure  # noqa: E402
from ssot import loader  # noqa: E402

CORE_CODE_FILES = [
    ROOT / "flow_runner.py",
    ROOT / "flow/registry.py",
    ROOT / "flow/dialogue_state.py",
    ROOT / "flow/reply_obligations.py",
    ROOT / "flow/voice_adapter.py",
    ROOT / "flow/playback_confirmation.py",
    ROOT / "flow/watchdog.py",
    ROOT / "flow/repair_amend.py",
    ROOT / "flow/meta_router.py",
    ROOT / "baseline" / "measure.py",
] + sorted((ROOT / "scripts").glob("*.py"))


def write_config(tmp, *, timezone="Europe/London", label="GMT", answers_dir=None,
                 daytime=None):
    config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
    config["timezone"] = timezone
    config["timezone_label"] = label
    if answers_dir is not None:
        config["paths"]["answers_dir"] = str(answers_dir)
    if daytime is not None:
        config["schedule"]["daytime_check_ins"] = daytime
    path = Path(tmp) / loader.LOCAL_CONFIG_NAME
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return path


def runner_env(tmp, answers_dir, config_path):
    env = dict(os.environ)
    env["HOME"] = str(Path(tmp) / "fake-home")
    env["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(answers_dir)
    env["GET_WHAT_YOU_WANT_CONFIG"] = str(config_path)
    return env


class RegistryCountTests(unittest.TestCase):
    def test_counts_derive_from_registry_and_match_approved_totals(self):
        registry = registry_mod.load_registry(ROOT)
        ok, derived, approved, mismatches = registry_mod.verify_approved_totals(registry)
        self.assertTrue(ok, mismatches)
        self.assertEqual(derived, approved)
        self.assertEqual(derived["questions"], 30)
        self.assertEqual(
            derived["phases"],
            {
                "morning_excavation": 13,
                "daytime": 6,
                "night_before": 4,
                "evening_synthesis": 7,
            },
        )
        self.assertEqual(derived["slot_questions"], 12)
        self.assertEqual(derived["slots"], 27)
        self.assertEqual(derived["slot_min_total"], 32)
        self.assertEqual(derived["slot_max_total"], 35)

    def test_counts_are_computed_not_hardcoded(self):
        registry = registry_mod.load_registry(ROOT)
        reduced = json.loads(json.dumps(registry))
        # Drop one morning question and one slot from a different question.
        reduced["phases"][0]["questions"].pop()
        for q in reduced["phases"][0]["questions"]:
            if q.get("slots"):
                q["slots"].pop()
                break
        derived = registry_mod.derive_counts(reduced)
        self.assertEqual(derived["questions"], 29)
        self.assertEqual(derived["phases"]["morning_excavation"], 12)
        self.assertEqual(derived["slots"], 24)
        self.assertEqual(derived["slot_questions"], 11)
        ok, _, _, mismatches = registry_mod.verify_approved_totals(reduced)
        self.assertFalse(ok)
        self.assertTrue(mismatches)

    def test_registry_has_no_schedule_content(self):
        registry = registry_mod.load_registry(ROOT)
        for phase in registry["phases"]:
            self.assertNotIn("scheduled", phase)
            for q in phase["questions"]:
                self.assertNotIn("scheduled", q)
        self.assertFalse(
            any("scheduled" in q for p in registry["phases"] for q in p["questions"])
        )


class ConfigurationScheduleTests(unittest.TestCase):
    def test_schedule_labels_come_from_config_timezone_and_times(self):
        registry = registry_mod.load_registry(ROOT)
        cfg = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
        cfg["timezone"] = "Europe/London"
        cfg["timezone_label"] = "GMT"
        cfg["schedule"]["daytime_check_ins"] = [
            "09:05", "10:10", "11:15", "12:20", "13:25", "14:30",
        ]
        cfg["schedule"]["night_before"] = "20:15"
        cfg["schedule"]["evening_synthesis_after"] = "20:45"
        schedule = registry_mod.schedule_config(cfg, registry)
        self.assertEqual(schedule["timezone"], "Europe/London")
        self.assertEqual(schedule["phase_scheduled"]["morning_excavation"],
                         "first thing GMT")
        self.assertEqual(schedule["phase_scheduled"]["daytime"],
                         "timed GMT, one at a time")
        self.assertEqual(schedule["question_scheduled"]["day_1100"], "09:05 GMT")
        self.assertEqual(schedule["question_scheduled"]["day_2100"], "14:30 GMT")
        self.assertEqual(
            schedule["phase_scheduled"]["night_before"],
            "20:15 GMT, plan_date = tomorrow GMT",
        )
        self.assertEqual(
            schedule["phase_scheduled"]["evening_synthesis"],
            "after 20:45 GMT",
        )

    def test_missing_timezone_fails_closed_not_defaulted(self):
        registry = registry_mod.load_registry(ROOT)
        cfg = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
        cfg.pop("timezone")
        with self.assertRaises(registry_mod.RegistryError):
            registry_mod.schedule_config(cfg, registry)

    def test_daytime_count_mismatch_fails_closed(self):
        registry = registry_mod.load_registry(ROOT)
        cfg = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
        cfg["schedule"]["daytime_check_ins"] = ["09:00", "10:00"]
        with self.assertRaises(registry_mod.RegistryError):
            registry_mod.schedule_config(cfg, registry)


class TimezoneTimestampDualReadTests(unittest.TestCase):
    def test_new_header_uses_configured_timezone_iso_timestamp(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            answers_dir = tmp / "answers"
            answers_dir.mkdir()
            config_path = write_config(tmp, answers_dir=answers_dir)
            answer_file = tmp / "answer.txt"
            answer_file.write_text("synthetic timezone answer", encoding="utf-8")
            env = runner_env(tmp, answers_dir, config_path)
            proc = subprocess.run(
                [
                    sys.executable, str(ROOT / "flow_runner.py"),
                    "--date", "2026-12-26", "--log", "pain_tolerate",
                    "--actual-at", "2026-12-26T07:40:00",
                    "--answer-file", str(answer_file),
                ],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            receipt = json.loads(proc.stdout)
            self.assertEqual(receipt["timezone"], "Europe/London")
            self.assertEqual(receipt["actual_at"], "2026-12-26T07:40:00+00:00")
            self.assertEqual(receipt["actual_et"], "07:40")
            text = (answers_dir / "answers-2026-12-26.md").read_text(encoding="utf-8")
            self.assertIn(
                "scheduled first thing GMT, actual "
                "2026-12-26T07:40:00+00:00 Europe/London",
                text,
            )
            self.assertNotIn(" ET", text)
            report = measure.build_report([answers_dir / "answers-2026-12-26.md"])
            event = report["fixtures"][0]["events"][0]
            self.assertEqual(event["actual_et"], "07:40")
            self.assertEqual(event["question_key"], "pain_tolerate")
            status = subprocess.run(
                [sys.executable, str(ROOT / "flow_runner.py"),
                 "--date", "2026-12-26", "--status"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(status.returncode, 0, status.stderr)
            payload = json.loads(status.stdout)
            self.assertEqual(payload["next"]["next_key"], "pain_complaints")
            self.assertEqual(payload["timezone"], "Europe/London")

    def test_legacy_answer_file_parses_unchanged_in_runner_and_baseline(self):
        legacy_text = """# Answers 1999-01-03

### M01 pain_tolerate — scheduled first thing ET, actual 07:50 ET
synthetic legacy morning answer

#### partial M02 pain_complaints slot=complaints — actual 08:05 ET
synthetic legacy complaint alpha

#### partial M02 pain_complaints slot=complaints — actual 08:06 ET
synthetic legacy complaint beta

#### partial M02 pain_complaints slot=complaints — actual 08:07 ET
synthetic legacy complaint gamma

#### partial M02 pain_complaints slot=unchanged — actual 08:08 ET
synthetic legacy unchanged detail

#### nudge pain_complaints — 08:09 ET

### M03 pain_behavior — skipped (no answer)
"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            answers_dir = tmp / "answers"
            answers_dir.mkdir()
            legacy_file = answers_dir / "answers-1999-01-03.md"
            legacy_file.write_text(legacy_text, encoding="utf-8")
            config_path = write_config(tmp, answers_dir=answers_dir)
            env = runner_env(tmp, answers_dir, config_path)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "flow_runner.py"),
                 "--date", "1999-01-03", "--status"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(
                payload["phases"][0]["done"], ["pain_tolerate", "pain_behavior"]
            )
            self.assertIn("pain_complaints", payload["partials"])
            self.assertTrue(payload["partials"]["pain_complaints"]["complete"])
            self.assertEqual(payload["next"]["next_key"], "pain_complaints")
            self.assertEqual(payload["warnings"], [])
            # Completing the legacy partial with --log reads old fragments
            # unchanged and writes a new timezone-aware header.
            proc2 = subprocess.run(
                [sys.executable, str(ROOT / "flow_runner.py"),
                 "--date", "1999-01-03", "--log", "pain_complaints",
                 "--actual-at", "08:10"],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            updated = legacy_file.read_text(encoding="utf-8")
            self.assertIn("synthetic legacy complaint alpha", updated)
            self.assertIn(
                "actual 1999-01-03T08:10:00+00:00 Europe/London", updated
            )
            # Legacy file still parses in baseline metrics after append.
            report = measure.build_report([legacy_file])
            events = report["fixtures"][0]["events"]
            self.assertEqual(len(events), 8)
            self.assertEqual(events[0]["actual_et"], "07:50")
            self.assertEqual(events[0]["scheduled"], "first thing ET")
            self.assertEqual(events[5]["event_type"], "nudge")
            self.assertEqual(events[5]["actual_et"], "08:09")
            self.assertEqual(events[6]["event_type"], "skip")
            self.assertEqual(events[7]["question_key"], "pain_complaints")
            self.assertEqual(events[7]["actual_et"], "08:10")

    def test_legacy_fixtures_reproduce_committed_baseline_snapshot(self):
        paths = measure.resolve_fixtures([str(ROOT / "baseline" / "fixtures")])
        report = measure.build_report(paths)
        expected = (ROOT / "baseline" / "expected" / "baseline-metrics.json").read_text(
            encoding="utf-8"
        )
        self.assertEqual(measure.canonical_json(report), expected)

    def test_scheduler_accepts_configured_morning_time(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            config_path = write_config(tmp, answers_dir=tmp / "answers")
            cfg = loader.spoken_view(json.loads(config_path.read_text(encoding="utf-8")))
            cfg["schedule"]["morning_excavation"] = "07:30"
            config_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "install_scheduler.py"),
                 "--config", str(config_path)],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            spec = json.loads(proc.stdout)["spec"]
            first = spec["entries"][0]
            self.assertEqual(first["trigger"], "cron")
            self.assertEqual(first["time"], "07:30")
            self.assertEqual(first["cron"], "30 7 * * *")
            self.assertEqual(first["timezone"], "Europe/London")

    def test_baseline_snapshot_is_independent_of_runtime_config(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            config_path = write_config(tmp, answers_dir=tmp / "answers")
            env = dict(os.environ)
            env["GET_WHAT_YOU_WANT_CONFIG"] = str(config_path)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "baseline" / "measure.py"),
                 "--fixtures", str(ROOT / "baseline" / "fixtures"),
                 "--check", str(ROOT / "baseline" / "expected" /
                                "baseline-metrics.json")],
                env=env, capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("PASS: baseline metrics reproduce", proc.stdout)


class NoHardcodedEasternAssumptionTests(unittest.TestCase):
    def test_core_code_has_no_hardcoded_eastern_time(self):
        forbidden = [
            re.compile(r"America/New_York"),  # ssot-ok: the literal this test bans
            re.compile(r"ZoneInfo\(\s*[\"']"),
            re.compile(r"\bET\b"),
        ]
        offenders = []
        for path in CORE_CODE_FILES:
            text = path.read_text(encoding="utf-8")
            for pattern in forbidden:
                if pattern.search(text):
                    offenders.append(f"{path.relative_to(ROOT)} matches {pattern.pattern}")
        self.assertEqual(offenders, [])

    def test_setup_html_has_valid_file_list_markup(self):
        page = (ROOT / "setup.html").read_text(encoding="utf-8")
        self.assertNotIn("&lt;/code&gt;", page)
        self.assertIn(
            f"<code>SKILL.md</code>, <code>{loader.REGISTRY_FILE}</code>", page
        )


class PublicValueSingleSourceTests(unittest.TestCase):
    def test_changed_attribution_url_changes_readme_setup_page_and_space_data(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            shutil.copytree(ROOT / "ssot", tmp / "ssot",
                            ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copytree(ROOT / "templates", tmp / "templates")
            config_path = loader.ssot_paths(tmp)[loader.CONFIG_FILE]
            data = json.loads(config_path.read_text(encoding="utf-8"))
            launch = data["launch"]
            old_urls = [launch["letter_url"], launch["x_post_url"],
                        launch["breakdown_url"]]
            new_urls = ["https://example.test/letter",
                        "https://example.test/x-post",
                        "https://example.test/breakdown"]
            launch["letter_url"], launch["x_post_url"], launch["breakdown_url"] = new_urls
            config_path.write_text(json.dumps(data), encoding="utf-8")

            rendered = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "render_public.py"),
                 "--root", str(tmp)],
                capture_output=True, text=True,
            )
            self.assertEqual(rendered.returncode, 0, rendered.stderr)
            readme = (tmp / "README.md").read_text(encoding="utf-8")
            for url in new_urls:
                self.assertIn(url, readme)
            for url in old_urls:
                self.assertNotIn(url, readme)

            setup_out = tmp / "setup.html"
            setup = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "mirror_setup.py"),
                 "--config", str(config_path), "--out", str(setup_out)],
                capture_output=True, text=True, cwd=ROOT,
            )
            self.assertEqual(setup.returncode, 0, setup.stderr)
            page = setup_out.read_text(encoding="utf-8")
            for url in new_urls:
                self.assertIn(url, page)

            answers = tmp / "answers"
            answers.mkdir()
            env = dict(os.environ,
                       GET_WHAT_YOU_WANT_CONFIG=str(config_path),
                       GET_WHAT_YOU_WANT_ANSWERS_DIR=str(answers),
                       HOME=str(tmp / "fake-home"))
            space = subprocess.run(
                [sys.executable, str(ROOT / "space" / "sync.py"), "data"],
                capture_output=True, text=True, env=env, cwd=ROOT,
            )
            self.assertEqual(space.returncode, 0, space.stderr)
            payload = json.loads(space.stdout)
            for url in new_urls:
                self.assertIn(url, space.stdout)
            self.assertEqual(payload["credit"]["letter_url"], new_urls[0])
            self.assertEqual(payload["credit"]["x_post_url"], new_urls[1])
            self.assertEqual(payload["credit"]["breakdown_url"], new_urls[2])

    def test_evidence_cards_and_credit_urls_live_only_in_ssot(self):
        launch = loader.load_config().launch
        self.assertEqual(len(launch.evidence), 3)
        self.assertIn("call or text 988", launch.crisis_line)
        self.assertNotIn("988", (ROOT / "templates" / "README.md.tmpl").read_text(encoding="utf-8"))
        urls = [launch.letter_url, launch.x_post_url, launch.breakdown_url,
                launch.repo_url, launch.python_url, launch.four_rules_url,
                launch.skillspector_url] + [card.url for card in launch.evidence]
        sources = [
            ROOT / "scripts" / "mirror_setup.py",
            ROOT / "space-src" / "data.ts",
            ROOT / "space" / "sync.py",
            ROOT / "space" / "page" / "app.js",
            ROOT / "space" / "page" / "index.html",
            ROOT / "templates" / "README.md.tmpl",
            ROOT / "templates" / "INSTALL.md.tmpl",
            ROOT / "templates" / "CONTRIBUTING.md.tmpl",
        ]
        for url in urls:
            for path in sources:
                self.assertNotIn(url, path.read_text(encoding="utf-8"),
                                 f"{url} is typed in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
