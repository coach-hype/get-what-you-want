"""Tests for the unschedule season, rules and onboarding questions (COA-1425)."""
import hashlib
import json
import sys
import unittest
from datetime import date as Date
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import registry as registry_mod  # noqa: E402
import space_mirror  # noqa: E402
import store  # noqa: E402
import unschedule  # noqa: E402
from ssot import loader  # noqa: E402
from ssot.models import Season, Unschedule, check_season  # noqa: E402
from tests.test_store import StoreCase  # noqa: E402

ONBOARDING_WORDING_SHA256 = (
    "bd2b173624581970d682ad571277c81c17ff214a6485892a494ff8c543df7a8a"
)


class UnscheduleModelTests(unittest.TestCase):
    def example(self):
        """Return a plain copy of the shipped example season."""
        return loader.load_config().unschedule.example_season.model_dump(
            mode="json")

    def validate_example(self, season):
        """Validate a season as the shipped unschedule's example season."""
        data = loader.load_config().unschedule.model_dump(mode="json")
        data["example_season"] = season
        return Unschedule.model_validate_json(json.dumps(data))

    def assert_one_reason(self, season):
        """Assert one validation error with one plain sentence, and return it."""
        with self.assertRaises(ValidationError) as caught:
            self.validate_example(season)
        errors = caught.exception.errors()
        self.assertEqual(len(errors), 1, errors)
        message = errors[0]["msg"]
        self.assertNotIn("\n", message)
        self.assertEqual(message.rstrip(".").count("."), 0, message)
        return errors[0]

    def test_shipped_example_validates(self):
        config = loader.load_config()
        season = Season.model_validate_json(json.dumps(self.example()))
        self.assertEqual(check_season(season, config.unschedule), season)
        self.assertEqual(self.validate_example(self.example()).example_season,
                         season)

    def test_under_minimum_play_is_refused(self):
        season = self.example()
        season["guilt_free_play"][0]["days"] = ["mon"]
        error = self.assert_one_reason(season)
        self.assertIn("minimum", error["msg"].lower())

    def test_work_list_is_refused(self):
        season = self.example()
        season["work"] = []
        error = self.assert_one_reason(season)
        self.assertEqual(error["type"], "extra_forbidden")
        self.assertEqual(error["loc"][-1], "work")

    def test_work_sprint_block_is_refused(self):
        season = self.example()
        season["hard_landscape"].append({
            "id": "work_sprint_focus",
            "label": "Focus block",
            "days": ["mon"],
            "start": "20:00",
            "end": "21:00",
        })
        error = self.assert_one_reason(season)
        self.assertIn("books work ahead", error["msg"].lower())

    def test_plain_overlap_is_refused(self):
        season = self.example()
        season["hard_landscape"].append({
            "id": "late_meeting",
            "label": "Meeting",
            "days": ["mon"],
            "start": "16:30",
            "end": "17:30",
        })
        error = self.assert_one_reason(season)
        self.assertIn("overlap", error["msg"].lower())

    def test_overlap_past_midnight_is_refused(self):
        season = self.example()
        season["self_care"].append({
            "id": "early_stretch",
            "label": "Stretch",
            "days": ["mon"],
            "start": "06:30",
            "end": "07:30",
        })
        error = self.assert_one_reason(season)
        self.assertIn("overlap", error["msg"].lower())

    def test_registry_totals_and_space_contract_are_unchanged(self):
        registry = registry_mod.load_registry(ROOT)
        ok, derived, approved, mismatches = registry_mod.verify_approved_totals(
            registry)
        self.assertTrue(ok, mismatches)
        self.assertEqual(derived["questions"], 30)
        self.assertEqual(derived["slots"], 27)
        self.assertEqual(derived["slot_questions"], 12)
        self.assertEqual(len(registry["onboarding"]), 4)
        report = space_mirror.check_contract(ROOT)
        self.assertTrue(report["ok"], report["drift"])
        self.assertEqual(report["registry_questions"], 30)
        self.assertEqual(report["space_fields"], 27)

    def test_onboarding_questions_match_approved_wording(self):
        questions = loader.load_registry().onboarding
        self.assertEqual(len(questions), 4)
        joined = "\n".join(question.question for question in questions)
        self.assertEqual(
            hashlib.sha256(joined.encode("utf-8")).hexdigest(),
            ONBOARDING_WORDING_SHA256,
        )


class UnscheduleCase(StoreCase):
    """Shared helpers for the unschedule commands."""

    def setUp(self):
        super().setUp()
        self.tz = ZoneInfo(self.config["timezone"])
        self.now = datetime.now(self.tz).replace(
            hour=12, minute=0, second=0, microsecond=0)
        self.today = self.now.date()
        self._words = 0

    def text_file(self, text):
        self._words += 1
        path = self.tmp / f"words-{self._words}.txt"
        path.write_text(text, encoding="utf-8")
        return path

    def plan_proc(self, *args):
        return self.run_tool(
            "flow/unschedule.py", "--answers-dir", str(self.answers),
            *map(str, args),
        )

    def plan(self, *args, code=0):
        proc = self.plan_proc(*args)
        if code == 0:
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            return json.loads(proc.stdout)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return proc.stderr

    def season_copy(self, **changes):
        data = json.loads(json.dumps(
            self.config["unschedule"]["example_season"]))
        data.update(changes)
        return data

    def answer_questions(self):
        out = self.plan("onboard")
        steps = 0
        while "key" in out:
            steps += 1
            self.assertLessEqual(steps, 4)
            out = self.plan(
                "onboard", "--key", out["key"], "--answer-file",
                self.text_file("made-up words"),
            )
        return out

    def create_season(self, season=None, confirmed="yes", code=0):
        self.answer_questions()
        data = season if season is not None else self.season_copy()
        path = self.text_file(json.dumps(data))
        return self.plan(
            "onboard", "--season-file", path, "--confirmed", confirmed,
            code=code,
        )


class OnboardingCommandTests(UnscheduleCase):
    """The four onboarding questions and the season file."""

    def test_four_answers_then_season(self):
        registry = loader.load_registry()
        first = self.plan("onboard")
        question = registry.onboarding[0]
        self.assertEqual(first["id"], question.id)
        self.assertEqual(first["key"], question.key)
        self.assertEqual(first["question"], question.question)
        import capacity
        import voice_adapter
        expected_ms = voice_adapter.VoiceAdapter().endpoint_threshold_ms(
            "reflection", capacity.current(self.answers))
        self.assertEqual(first["endpoint_silence_ms"], expected_ms)
        out = first
        for item in registry.onboarding:
            self.assertIn("key", out)
            self.assertEqual(out["key"], item.key)
            out = self.plan(
                "onboard", "--key", item.key, "--answer-file",
                self.text_file(f"answer for {item.key}"),
            )
        self.assertNotIn("key", out)
        self.assertIn("--season-file", out["next_step"])
        self.assertIn("--confirmed yes", out["next_step"])
        season = self.season_copy()
        saved = self.plan(
            "onboard", "--season-file", self.text_file(json.dumps(season)),
            "--confirmed", "yes",
        )
        self.assertTrue(saved["ok"])
        self.assertEqual(saved["season_label"], season["season_label"])
        self.assertIsNotNone(
            datetime.fromisoformat(saved["started_at"]).utcoffset())
        shown = self.plan("show")
        self.assertTrue(shown["open"])
        self.assertEqual(shown["day"], 1)
        self.assertEqual(shown["window_days"],
                         self.config["onboarding"]["window_days"])
        self.assertEqual(shown["season"]["season_label"],
                         season["season_label"])

    def test_season_file_refusals(self):
        season_path = self.text_file(json.dumps(self.season_copy()))
        unanswered = self.plan(
            "onboard", "--season-file", season_path, "--confirmed", "yes",
            code=1,
        )
        self.assertEqual(unanswered.count("Fix:"), 1)
        self.assertTrue(unanswered.startswith("REFUSED:"))
        self.answer_questions()
        no_yes = self.plan(
            "onboard", "--season-file", season_path, "--confirmed", "no",
            code=1,
        )
        self.assertEqual(no_yes.count("Fix:"), 1)
        self.plan(
            "onboard", "--season-file", season_path, "--confirmed", "yes",
        )
        second = self.plan(
            "onboard", "--season-file", season_path, "--confirmed", "yes",
            code=1,
        )
        self.assertEqual(second.count("Fix:"), 1)
        self.assertIn("already open", second)
        with store.connect(self.answers) as conn:
            count = conn.execute("SELECT COUNT(*) FROM seasons").fetchone()[0]
        self.assertEqual(count, 1)

    def test_window_passed_offers_reset_only(self):
        self.answer_questions()
        start = self.now - timedelta(days=100)
        path = self.text_file(json.dumps(self.season_copy()))
        saved = unschedule.save_season(
            self.answers, str(path), "yes", now=start)
        shown = unschedule.show_season(
            self.answers, today=self.now.date().isoformat())
        self.assertTrue(shown["window_passed"])
        self.assertEqual(shown["day"], self.config["onboarding"]["window_days"])
        self.assertIn("reset", shown["next_step"])
        self.assertEqual(saved["started_at"], start.isoformat())
        earlier = unschedule.show_season(
            self.answers, today=(start + timedelta(days=2)).date().isoformat())
        self.assertFalse(earlier["window_passed"])
        self.assertEqual(earlier["day"], 3)
        self.assertNotIn("reset", earlier["next_step"])

    def test_help_lists_the_docstring_parts(self):
        proc = self.run_tool("flow/unschedule.py", "--help")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for part in ("NAME", "PURPOSE", "USAGE", "RECOMMENDED NEXT STEP"):
            self.assertIn(part, proc.stdout)


class VoidsTests(UnscheduleCase):
    """Open spans, play, the day off, and silent expiry."""

    def test_week_worked_by_hand(self):
        self.create_season()
        monday = Date(2026, 1, 5)  # ssot-ok: test date year, not the license year
        self.assertEqual(monday.weekday(), 0)
        workday = [
            ("07:00", "09:00", 120),  # ssot-ok: block minutes
            ("17:00", "18:00", 60),
            ("18:30", "19:00", 30),
            ("20:00", "23:00", 180),
        ]
        saturday = [
            ("07:00", "18:00", 660),
            ("18:30", "19:00", 30),
            ("20:00", "23:00", 180),
        ]
        expected = [workday] * 5 + [saturday, []]
        for offset, spans in enumerate(expected):
            day = (monday + timedelta(days=offset)).isoformat()
            out = self.plan("voids", "--date", day)
            found = [(item["start"], item["end"], item["minutes"])
                     for item in out["voids"]]
            self.assertEqual(found, spans)
            self.assertTrue(out["play"])

    def test_block_past_midnight_spills_into_next_day(self):
        season = self.season_copy(
            self_care=[],
            hard_landscape=[{
                "id": "night_shift",
                "label": "Night shift",
                "days": ["mon"],
                "start": "22:00",
                "end": "06:00",
            }],
            guilt_free_play=[{
                "id": "walk",
                "label": "Walk",
                "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
                "start": "12:00",
                "end": "13:00",
                "min_minutes": 60,
                "defended": True,
                "category": self.config["unschedule"]["example_season"][
                    "guilt_free_play"][0]["category"],
            }],
        )
        self.create_season(season)
        monday = self.plan("voids", "--date", "2026-01-05")
        self.assertEqual(
            [(v["start"], v["end"], v["minutes"]) for v in monday["voids"]],
            [("00:00", "12:00", 720), ("13:00", "22:00", 540)],
        )
        tuesday = self.plan("voids", "--date", "2026-01-06")
        self.assertEqual(
            [(v["start"], v["end"], v["minutes"]) for v in tuesday["voids"]],
            [("06:00", "12:00", 360), ("13:00", "24:00", 660)],
        )

    def test_short_gap_below_the_floor_is_left_out(self):
        season = self.season_copy()
        season["self_care"].append({
            "id": "tea",
            "label": "Tea",
            "days": ["mon"],
            "start": "08:00",
            "end": "08:59",
        })
        self.create_season(season)
        monday = self.plan("voids", "--date", "2026-01-05")
        found = [(v["start"], v["end"], v["minutes"])
                 for v in monday["voids"]]
        self.assertEqual(found, [
            ("07:00", "08:00", 60),
            ("17:00", "18:00", 60),
            ("18:30", "19:00", 30),
            ("20:00", "23:00", 180),
        ])
        floor = self.config["unschedule"]["work_void_rules"][
            "honest_start_fallback_minutes"]
        self.assertTrue(all(item[2] >= floor for item in found))

    def test_unused_void_writes_nothing_and_play_stays_the_same(self):
        self.create_season()
        tables = ("seasons", "season_answers", "sprints", "parked_projects")

        def counts():
            with store.connect(self.answers) as conn:
                return {
                    table: conn.execute(
                        f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    for table in tables
                }
        before = counts()
        files_before = sorted(
            path.name for path in self.answers.glob("answers-*.md"))
        monday = self.today - timedelta(days=self.today.weekday())
        out = self.plan("voids", "--date", monday.isoformat())
        self.assertEqual(counts(), before)
        self.assertEqual(
            sorted(path.name for path in self.answers.glob("answers-*.md")),
            files_before,
        )
        play_before = out["play"]
        self.assertTrue(play_before)
        self.plan("log-sprint", "--minutes", "30", "--label", "draft",
                  "--date", monday.isoformat())
        after_logged = self.plan("voids", "--date", monday.isoformat())
        self.assertEqual(after_logged["play"], play_before)
        self.plan("log-sprint", "--minutes", "90", "--label", "more",
                  "--date", monday.isoformat())
        again = self.plan("voids", "--date", monday.isoformat())
        self.assertEqual(again["play"], play_before)

    def test_no_sprint_rows_after_only_voids(self):
        self.create_season()
        day = (self.today - timedelta(days=self.today.weekday())).isoformat()
        self.plan("voids", "--date", day)
        with store.connect(self.answers) as conn:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM sprints").fetchone()[0], 0)


class SprintTests(UnscheduleCase):
    """Retroactive sprints, break tiers, and the honest start."""

    def setUp(self):
        super().setUp()
        self.create_season()
        self.day = (self.today - timedelta(
            days=self.today.weekday())).isoformat()

    def test_each_break_tier_line(self):
        cfg = self.config["unschedule"]
        for minutes in (20, 30, 50):
            with self.subTest(minutes=minutes):
                out = self.plan(
                    "log-sprint", "--minutes", minutes, "--label", "draft",
                    "--date", self.day,
                )
                tier = [item for item in
                        cfg["work_void_rules"]["break_tiers"]
                        if item["from_minutes"] <= minutes][-1]
                parts = [
                    cfg["break_line"].format(minutes=minutes),
                    cfg["break_offer_line"].format(
                        break_min=tier["break_min"],
                        break_max=tier["break_max"]),
                ]
                if tier["movement"]:
                    parts.append(cfg["movement_line"])
                self.assertEqual(out["say"], " ".join(parts))
                self.assertEqual(out["break"], tier)
                quality = minutes >= cfg["work_void_rules"][
                    "min_sprint_minutes"]
                self.assertEqual(out["quality"], quality)
                self.assertEqual(out["honest_start"], not quality)

    def test_two_minute_sprint_is_an_honest_start(self):
        out = self.plan(
            "log-sprint", "--minutes", "2", "--label", "open the file",
            "--date", self.day,
        )
        self.assertFalse(out["quality"])
        self.assertTrue(out["honest_start"])
        self.assertIn("2", out["say"])
        with store.connect(self.answers) as conn:
            row = conn.execute(
                "SELECT minutes, label, date FROM sprints"
            ).fetchone()
        self.assertEqual((row["minutes"], row["label"], row["date"]),
                         (2, "open the file", self.day))

    def test_future_date_and_short_minutes_are_refused(self):
        future = self.today + timedelta(days=1)
        future_error = self.plan(
            "log-sprint", "--minutes", "30", "--label", "draft",
            "--date", future.isoformat(), code=1,
        )
        self.assertEqual(future_error.count("Fix:"), 1)
        floor = self.config["unschedule"]["work_void_rules"][
            "honest_start_fallback_minutes"]
        short_error = self.plan(
            "log-sprint", "--minutes", str(floor - 1), "--label", "too short",
            "--date", self.day, code=1,
        )
        self.assertEqual(short_error.count("Fix:"), 1)
        with store.connect(self.answers) as conn:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM sprints").fetchone()[0], 0)


class ResetTests(UnscheduleCase):
    """Debt-free reset totals, parked labels, and idempotence."""

    def test_reset_totals_parked_label_and_old_season_saved(self):
        self.answer_questions()
        season = self.season_copy()
        path = self.text_file(json.dumps(season))
        start = self.now
        unschedule.save_season(self.answers, str(path), "yes", now=start)
        unschedule.log_sprint(
            self.answers, 30, "first", date=start.date().isoformat(), now=start)
        unschedule.log_sprint(
            self.answers, 60, "second", date=start.date().isoformat(), now=start)
        later = start + timedelta(days=9)
        out = unschedule.reset_season(
            self.answers, "yes", ["garden", "book"], now=later)
        cfg = self.config["unschedule"]
        expected_say = cfg["early_reset_line"].format(
            days=10, window=self.config["onboarding"]["window_days"])
        self.assertEqual(out["say"], expected_say)
        self.assertNotIn("missed", out["say"].lower())
        self.assertEqual(out["parked"], {
            "label": cfg["parked_label"],
            "items": ["garden", "book"],
        })
        self.assertIn("onboard", out["next_step"])
        self.assertIsNone(unschedule.open_season(self.answers))
        with store.connect(self.answers) as conn:
            season_row = conn.execute(
                "SELECT label, ended_at, season FROM seasons").fetchone()
            self.assertEqual(season_row["label"], season["season_label"])
            self.assertEqual(season_row["ended_at"], later.isoformat())
            self.assertEqual(
                json.loads(season_row["season"])["season_label"],
                season["season_label"],
            )
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM season_answers").fetchone()[0], 0)
            parked = [row["label"] for row in conn.execute(
                "SELECT label FROM parked_projects ORDER BY id")]
        self.assertEqual(parked, ["garden", "book"])
        again = unschedule.reset_season(
            self.answers, "yes", ["extra"], now=later + timedelta(days=1))
        self.assertTrue(again["ok"])
        self.assertFalse(again["changed"])
        self.assertIn("No season is open", again["say"])
        with store.connect(self.answers) as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM seasons").fetchone()[0], 1)
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM parked_projects").fetchone()[0], 2)
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM season_answers").fetchone()[0], 0)

    def test_reset_without_open_season_changes_nothing(self):
        out = self.plan("reset", "--confirmed", "yes")
        self.assertTrue(out["ok"])
        self.assertFalse(out["changed"])
        self.assertFalse(store.database_path(self.answers).exists())


class DayOffTests(UnscheduleCase):
    """The day off pauses nudges and conformance without debt."""

    def test_day_off_status_does_not_create_the_database(self):
        self.assertFalse(store.database_path(self.answers).exists())
        self.assertIsNone(
            unschedule.day_off_status(self.answers, self.today.isoformat()))
        self.assertFalse(store.database_path(self.answers).exists())

    def test_day_off_nudge_writes_nothing_and_next_works_when_chosen(self):
        off = "wed"
        self.create_season(self.season_copy(day_off=off))
        monday = self.today - timedelta(days=self.today.weekday())
        wednesday = monday + timedelta(days=2)
        state_dir = self.answers / ".reply-obligations"
        had_state = state_dir.exists()
        status = unschedule.day_off_status(
            self.answers, wednesday.isoformat())
        self.assertIsNotNone(status)
        self.assertEqual(status["standby_line"],
                         self.config["unschedule"]["day_off"]["standby_line"])
        self.assertEqual(
            status["standby_line_time"],
            self.config["unschedule"]["day_off"]["standby_line_time"])
        self.assertIsNone(unschedule.day_off_status(
            self.answers, monday.isoformat()))
        proc = self.run_tool(
            "flow_runner.py", "--date", wednesday.isoformat(), "--nudge")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["nudge"], "day_off")
        self.assertEqual(
            payload["message"],
            self.config["unschedule"]["day_off"]["standby_line"])
        self.assertEqual(payload["turn_envelope"]["outcome"], "day_off")
        self.assertFalse(
            (self.answers / f"answers-{wednesday.isoformat()}.md").exists())
        if not had_state:
            self.assertFalse(state_dir.exists())
        nxt_proc = self.run_tool(
            "flow_runner.py", "--date", wednesday.isoformat(), "--next",
            "--choose-to-talk")
        self.assertEqual(nxt_proc.returncode, 0, nxt_proc.stderr)
        nxt = json.loads(nxt_proc.stdout)
        first_key = loader.load_registry().phases[0].questions[0].key
        self.assertEqual(nxt["next_key"], first_key)

    def test_other_six_weekdays_give_the_normal_question(self):
        off = "wed"
        self.create_season(self.season_copy(day_off=off))
        monday = self.today - timedelta(days=self.today.weekday())
        for offset in range(7):
            day = monday + timedelta(days=offset)
            if day.weekday() == 2:
                continue
            proc = self.run_tool(
                "flow_runner.py", "--date", day.isoformat(), "--nudge")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertEqual(out["nudge"], "sent")
            self.assertTrue(out["next_question"])
            self.assertTrue(
                (self.answers / f"answers-{day.isoformat()}.md").exists())

    def test_conformance_on_day_off_is_ok(self):
        off = "wed"
        self.create_season(self.season_copy(day_off=off))
        monday = self.today - timedelta(days=self.today.weekday())
        wednesday = monday + timedelta(days=2)
        off_proc = self.run_tool(
            "flow/conformance.py", "--answers-dir", str(self.answers),
            "--date", wednesday.isoformat())
        self.assertEqual(off_proc.returncode, 0, off_proc.stderr)
        off_report = json.loads(off_proc.stdout)
        self.assertTrue(off_report["day_off"])
        self.assertTrue(off_report["ok"])
        self.assertEqual(off_report["missing"], [])
        normal_proc = self.run_tool(
            "flow/conformance.py", "--answers-dir", str(self.answers),
            "--date", monday.isoformat())
        self.assertEqual(normal_proc.returncode, 1)
        normal_report = json.loads(normal_proc.stdout)
        self.assertFalse(normal_report["day_off"])
        self.assertFalse(normal_report["ok"])
        self.assertTrue(normal_report["missing"])


class SchedulerTests(UnscheduleCase):
    """The scheduler spec changes only when a season is open."""

    def scheduler(self):
        proc = self.run_tool(
            "scripts/install_scheduler.py", "--config", str(self.config_file))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_spec_without_and_with_a_season(self):
        before = self.scheduler()
        names = [entry["name"] for entry in before["spec"]["entries"]]
        self.assertNotIn("get-what-you-want-day-off", names)
        for entry in before["spec"]["entries"]:
            if entry["cron"] is not None:
                self.assertEqual(entry["cron"].split()[4], "*")
        off = "wed"
        self.create_season(self.season_copy(day_off=off))
        after = self.scheduler()
        day_off = next(
            entry for entry in after["spec"]["entries"]
            if entry["name"] == "get-what-you-want-day-off")
        cfg = self.config["unschedule"]["day_off"]
        hour, minute = cfg["standby_line_time"].split(":")
        self.assertEqual(day_off["time"], cfg["standby_line_time"])
        self.assertEqual(day_off["cron"],
                         f"{int(minute)} {int(hour)} * * 3")
        for entry in after["spec"]["entries"]:
            if entry["cron"] is None:
                continue
            if entry["name"] == "get-what-you-want-day-off":
                continue
            day_field = entry["cron"].split()[4]
            self.assertNotIn("3", day_field.split(","))
            self.assertEqual(
                sorted(int(part) for part in day_field.split(",")),
                [0, 1, 2, 4, 5, 6],
            )
        self.assertTrue(any(
            off in line.lower() and "day off" in line.lower()
            for line in after["instructions"]))
        self.assertNotEqual(before["instructions"], after["instructions"])


class SsotChangeTests(UnscheduleCase):
    """Changing the SSOT copy changes the command results."""

    def test_changed_play_minimum_refuses_the_example_season(self):
        original = self.season_copy()
        self.answer_questions()
        self.config["unschedule"]["play_min_minutes_per_day"] = 90
        self.config["unschedule"]["example_season"][
            "guilt_free_play"][0]["min_minutes"] = 90
        self.save_config()
        loader.clear_cache()
        path = self.text_file(json.dumps(original))
        error = self.plan(
            "onboard", "--season-file", path, "--confirmed", "yes", code=1)
        self.assertIn("90", error)
        self.assertEqual(error.count("Fix:"), 1)

    def test_changed_break_line_changes_the_sprint_say(self):
        changed = "Synthetic break line for {minutes} minutes."
        self.config["unschedule"]["break_line"] = changed
        self.save_config()
        loader.clear_cache()
        self.create_season()
        day = (self.today - timedelta(
            days=self.today.weekday())).isoformat()
        out = self.plan("log-sprint", "--minutes", "30", "--label", "draft",
                        "--date", day)
        self.assertTrue(out["say"].startswith(changed.format(minutes=30)))

    def test_changed_standby_line_changes_the_day_off_nudge(self):
        changed = "Synthetic standby line for this test."
        self.config["unschedule"]["day_off"]["standby_line"] = changed
        self.save_config()
        loader.clear_cache()
        today_name = ("mon", "tue", "wed", "thu", "fri",
                      "sat", "sun")[self.today.weekday()]
        self.create_season(self.season_copy(day_off=today_name))
        proc = self.run_tool(
            "flow_runner.py", "--date", self.today.isoformat(), "--nudge")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["nudge"], "day_off")
        self.assertEqual(payload["message"], changed)


if __name__ == "__main__":
    unittest.main()
