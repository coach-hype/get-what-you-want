"""Tests for noticing which kind of task gets heavy (COA-1427)."""
import json
import re
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import commitment_ledger  # noqa: E402
import micro_sequence  # noqa: E402
import store  # noqa: E402
import task_types  # noqa: E402
from ssot import loader  # noqa: E402
from tests.test_store import DAY, StoreCase  # noqa: E402


class TaskTypesCase(StoreCase):
    """Shared helpers for the task type tests."""

    def setUp(self):
        super().setUp()
        self.tz = ZoneInfo(self.config["timezone"])
        self.now = datetime(2026, 12, 27, 12, 0, tzinfo=self.tz)  # ssot-ok: test date year, not the license year
        self.rules = self.config["task_types"]
        self.types = self.rules["types"]
        self.playbook = self.config["playbook"]
        registry = loader.load_registry()
        self.phase_keys = {
            phase.phase: phase.questions[0].key for phase in registry.phases
        }
        self.morning_key = self.phase_keys["morning_excavation"]
        self.evening_key = self.phase_keys["evening_synthesis"]
        self.daytime_key = next(
            key for phase, key in self.phase_keys.items()
            if not any(phase.startswith(word)
                       for word in self.rules["ask_in"])
        )
        self._words = 0
        self._log_index = 0

    def words(self, text):
        self._words += 1
        path = self.tmp / f"words-{self._words}.txt"
        path.write_text(text, encoding="utf-8")
        return path

    def tt(self, *args, code=0):
        proc = self.run_tool(
            "flow/task_types.py", "--answers-dir", str(self.answers),
            *map(str, args),
        )
        if code == 0:
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            return json.loads(proc.stdout)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertTrue(proc.stderr.startswith("REFUSED:"), proc.stderr)
        self.assertEqual(proc.stderr.count("Fix:"), 1, proc.stderr)
        return proc.stderr

    def make_items(self, texts):
        marker = self.config["commitments"]["action_marker"]
        body = "plain words\n" + "\n".join(
            f"{marker} {text}" for text in texts)
        log_day = f"2026-12-{10 + self._log_index:02d}"
        self._log_index += 1
        proc = self.run_tool(
            "flow_runner.py", "--date", log_day, "--log", self.morning_key,
            "--answer-file", str(self.words(body)),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        listed = json.loads(self.run_tool(
            "flow/commitment_ledger.py", "--answers-dir", str(self.answers),
            "list",
        ).stdout)["items"]
        return [next(item for item in listed if item["text"] == text)
                for text in texts]

    def type_keyword(self, kind):
        all_words = [word for other in self.types
                     for word in other["keywords"]]
        for word in kind["keywords"]:
            if all_words.count(word) != 1:
                continue
            pattern = rf"(?<!\w){re.escape(word)}(?!\w)"
            if any(re.search(pattern, other_word)
                   for other in self.types if other is not kind
                   for other_word in other["keywords"]):
                continue
            return word
        return kind["keywords"][0]

    def tag(self, item_id, type_id, *, method="keyword", confirmed="yes",
            now=None):
        return task_types.tag(
            self.answers, item_id, type_id, method, confirmed,
            now=now or self.now,
        )

    def drop_at(self, item_id, when, reason="stalled"):
        return task_types.drop(
            self.answers, item_id, reason, dropped_at=when,
        )

    def setup_drops(self, kind=None, count=None, when=None, reason="stalled"):
        kind = kind or self.types[0]
        count = self.rules["drop_threshold"] if count is None else count
        word = self.type_keyword(kind)
        labels = ("zebra", "quartz", "violet", "harbor", "maple",
                  "cobalt", "thunder", "meadow", "copper", "lagoon")
        items = self.make_items([f"{word} {labels[index]}"
                                 for index in range(count)])
        when = when or self.now - timedelta(days=1)
        for index, item in enumerate(items):
            self.tag(item["id"], kind["id"])
            self.drop_at(item["id"], when + timedelta(minutes=index), reason)
        return kind, items

    def pattern(self, now=None, key=None, date=DAY):
        loader.clear_cache()
        return task_types.pattern(
            self.answers, date, key or self.morning_key,
            now=now or self.now,
        )

    def question_rows(self):
        with store.connect(self.answers) as conn:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM type_questions ORDER BY id").fetchall()]

    def drop_rows(self):
        with store.connect(self.answers) as conn:
            return [dict(row) for row in conn.execute(
                "SELECT * FROM task_drops ORDER BY id").fetchall()]

    def state_row(self):
        with store.connect(self.answers) as conn:
            row = conn.execute(
                "SELECT * FROM task_type_state WHERE id = 1").fetchone()
            return dict(row) if row else None


class SuggestTests(TaskTypesCase):
    def test_each_type_is_found_by_its_keyword(self):
        for kind in self.types:
            with self.subTest(kind["id"]):
                word = self.type_keyword(kind)
                out = task_types.suggest(f"Please handle {word} today")
                self.assertEqual(out["type"]["id"], kind["id"])
                self.assertEqual(
                    out["say"],
                    self.rules["suggest_line"].format(
                        type_name=kind["spoken_name"]),
                )
                self.assertGreaterEqual(
                    out["confidence"], self.rules["confidence_cutoff"])

    def test_single_keyword_uses_ssot_confidence(self):
        kind = self.types[0]
        out = task_types.suggest(self.type_keyword(kind))
        self.assertEqual(
            out["confidence"], self.rules["one_match_confidence"])
        more = " ".join(kind["keywords"][:2])
        both = task_types.suggest(more)
        self.assertEqual(both["confidence"], 1.0)

    def test_tie_and_unknown_text_give_choice_prompt(self):
        first = self.type_keyword(self.types[0])
        second = self.type_keyword(self.types[1])
        tie = task_types.suggest(f"{first} and {second}")
        self.assertIsNone(tie["type"])
        self.assertEqual(tie["say"], self.rules["choice_prompt"])
        self.assertEqual(tie["confidence"], self.rules["tie_confidence"])
        unknown = task_types.suggest("zzz qqq")
        self.assertIsNone(unknown["type"])
        self.assertEqual(unknown["confidence"], 0)
        self.assertEqual(unknown["say"], self.rules["choice_prompt"])

    def test_whole_word_does_not_match_inside_another_word(self):
        kind = self.types[0]
        word = self.type_keyword(kind)
        if word.isalpha():
            out = task_types.suggest(f"{word}ic")
            self.assertIsNone(out["type"])

    def test_cli_suggest_matches_every_type(self):
        for kind in self.types:
            with self.subTest(kind["id"]):
                word = self.type_keyword(kind)
                out = self.tt("suggest", "--text", word)
                self.assertEqual(out["type"]["id"], kind["id"])


class TagTests(TaskTypesCase):
    def test_no_tag_without_yes_and_unknown_ids_refused(self):
        item = self.make_items(["handle the tax form"])[0]
        kind = self.types[0]
        stderr = self.tt(
            "tag", "--item-id", item["id"], "--type", kind["id"],
            "--method", "keyword", "--confirmed", "no", code=1,
        )
        self.assertIn("Fix:", stderr)
        with store.connect(self.answers) as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM task_tags").fetchone()[0], 0)
        for args in (
            ("tag", "--item-id", "missing-item", "--type", kind["id"],
             "--method", "keyword", "--confirmed", "yes"),
            ("tag", "--item-id", item["id"], "--type", "missing-type",
             "--method", "keyword", "--confirmed", "yes"),
        ):
            self.tt(*args, code=1)
        with store.connect(self.answers) as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM task_tags").fetchone()[0], 0)

    def test_tag_again_replaces_the_old_tag(self):
        item = self.make_items(["handle the tax form"])[0]
        first, second = self.types[0], self.types[1]
        self.tt(
            "tag", "--item-id", item["id"], "--type", first["id"],
            "--method", "keyword", "--confirmed", "yes",
        )
        out = self.tt(
            "tag", "--item-id", item["id"], "--type", second["id"],
            "--method", "model", "--confirmed", "yes",
        )
        self.assertEqual(out["type_id"], second["id"])
        with store.connect(self.answers) as conn:
            rows = conn.execute("SELECT * FROM task_tags").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["type_id"], second["id"])
        self.assertEqual(rows[0]["method"], "model")

    def test_assent_adds_tag_suggestion_and_saves_no_tag(self):
        item = self.make_items(["plain words with no marker"])[0]
        self.assertTrue(item["text"])
        text = f"file the {self.type_keyword(self.types[0])}"
        proposed = task_types.suggest(text)
        self.assertIsNotNone(proposed["type"])
        proc = self.run_tool(
            "flow/commitment_ledger.py", "--answers-dir", str(self.answers),
            "propose", "--date", item["date"], "--key", item["key"],
            "--text", text,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        candidate = json.loads(proc.stdout)["candidate"]
        proc = self.run_tool(
            "flow/commitment_ledger.py", "--answers-dir", str(self.answers),
            "assent", "--candidate-id", candidate["id"], "--decision", "yes",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertIn("tag_suggestion", out)
        self.assertEqual(
            out["tag_suggestion"]["type"]["id"],
            self.types[0]["id"],
        )
        with store.connect(self.answers) as conn:
            self.assertEqual(conn.execute(
                "SELECT COUNT(*) FROM task_tags").fetchone()[0], 0)


class PatternTests(TaskTypesCase):
    def test_three_drops_in_window_ask_once_morning_or_evening_only(self):
        kind = self.types[0]
        word = self.type_keyword(kind)
        items = self.make_items([
            f"{word} one", f"{word} two", f"{word} three",
        ])
        for index, item in enumerate(items):
            self.tag(item["id"], kind["id"])
            self.drop_at(item["id"], self.now - timedelta(days=index + 1))
        quiet_day = self.pattern(key=self.daytime_key)
        self.assertIsNone(quiet_day["type"])
        self.assertNotIn("say", quiet_day)
        self.assertEqual(self.question_rows(), [])
        asked = self.pattern(key=self.morning_key)
        self.assertEqual(asked["type"]["id"], kind["id"])
        expected_say = " ".join([
            self.rules["question_line"].format(
                type_name=kind["spoken_name"]),
            self.rules["skip_line"],
        ])
        self.assertEqual(asked["say"], expected_say)
        self.assertEqual(len(self.question_rows()), 1)
        self.assertEqual(self.question_rows()[0]["outcome"], "asked")
        again = self.pattern(now=self.now + timedelta(hours=1),
                             key=self.morning_key)
        self.assertIsNone(again["type"])
        self.assertNotIn("say", again)
        self.assertEqual(len(self.question_rows()), 1)
        later = self.now + timedelta(
            days=self.rules["question_cadence_days"] + 1)
        spoke = self.pattern(now=later, key=self.evening_key)
        self.assertEqual(spoke["type"]["id"], kind["id"])
        self.assertEqual(len(self.question_rows()), 2)

    def test_drops_outside_window_do_not_count(self):
        kind = self.types[0]
        outside = self.now - timedelta(
            days=self.rules["drop_window_days"] + 2)
        self.setup_drops(kind=kind, when=outside)
        out = self.pattern()
        self.assertIsNone(out["type"])
        self.assertNotIn("say", out)
        self.assertEqual(self.question_rows(), [])

    def test_tied_drops_use_ssot_order(self):
        first, second = self.types[0], self.types[1]
        first_word = self.type_keyword(first)
        second_word = self.type_keyword(second)
        items = self.make_items([
            f"{first_word} one", f"{first_word} two", f"{first_word} three",
            f"{second_word} one", f"{second_word} two", f"{second_word} three",
        ])
        for index, item in enumerate(items[:3]):
            self.tag(item["id"], first["id"])
            self.drop_at(item["id"], self.now - timedelta(days=index + 1))
        for index, item in enumerate(items[3:]):
            self.tag(item["id"], second["id"])
            self.drop_at(item["id"], self.now - timedelta(days=index + 1))
        out = self.pattern()
        self.assertEqual(out["type"]["id"], first["id"])

    def test_more_drops_wins_over_ssot_order(self):
        first, second = self.types[0], self.types[1]
        first_word = self.type_keyword(first)
        second_word = self.type_keyword(second)
        items = self.make_items([
            f"{first_word} one", f"{first_word} two", f"{first_word} three",
            f"{second_word} one", f"{second_word} two",
            f"{second_word} three", f"{second_word} four",
        ])
        for index, item in enumerate(items[:3]):
            self.tag(item["id"], first["id"])
            self.drop_at(item["id"], self.now - timedelta(days=index + 1))
        for index, item in enumerate(items[3:]):
            self.tag(item["id"], second["id"])
            self.drop_at(item["id"], self.now - timedelta(days=index + 1))
        out = self.pattern()
        self.assertEqual(out["type"]["id"], second["id"])

    def test_skip_ends_it(self):
        kind, _items = self.setup_drops()
        asked = self.pattern()
        self.assertEqual(asked["type"]["id"], kind["id"])
        skipped = self.tt("answer", "--skip")
        self.assertEqual(skipped["outcome"], "skipped")
        self.assertNotIn("intervention", skipped)
        rows = self.question_rows()
        self.assertEqual(rows[-1]["outcome"], "skipped")
        self.assertIsNone(rows[-1]["reply"])
        self.tt("answer", "--text-file", str(self.words("a reply")), code=1)

    def test_answer_returns_matched_intervention(self):
        kind, _items = self.setup_drops()
        self.pattern()
        reply = "The steps blur together and I keep circling."
        out = self.tt("answer", "--text-file", str(self.words(reply)))
        self.assertEqual(out["outcome"], "answered")
        self.assertEqual(
            out["intervention"]["id"], kind["intervention_id"])
        self.assertIn(out["say"], out["intervention"]["example_spoken_offers"])
        rows = self.question_rows()
        self.assertEqual(rows[-1]["reply"], reply)
        self.assertEqual(rows[-1]["outcome"], "answered")

    def test_crisis_wins(self):
        kind, _items = self.setup_drops()
        self.pattern()
        phrase = self.playbook["crisis_phrases"][0]
        out = self.tt(
            "answer", "--text-file", str(self.words(f"I {phrase}")),
        )
        self.assertEqual(out["kind"], "crisis")
        self.assertEqual(out["say"], self.playbook["crisis_protocol"])
        self.assertNotIn("intervention", out)
        rows = self.question_rows()
        self.assertEqual(rows[-1]["outcome"], "asked")
        self.assertIsNone(rows[-1]["reply"])

    def test_clean_slate_resets_and_counts_itself(self):
        kind, items = self.setup_drops()
        reset_time = self.now + timedelta(hours=1)
        out = task_types.clean_slate(self.answers, now=reset_time)
        self.assertEqual(out["say"],
                         loader.load_config().replies.clean_slate)
        self.assertEqual(
            set(out), {"ok", "command", "say", "next_step"})
        state = self.state_row()
        self.assertEqual(state["clean_slate_reset_count"], 1)
        self.assertEqual(state["counts_from"], reset_time.isoformat())
        quiet = task_types.pattern(
            self.answers, DAY, self.morning_key, now=reset_time,
        )
        self.assertIsNone(quiet["type"])
        for index, item in enumerate(items):
            self.drop_at(
                item["id"], reset_time + timedelta(minutes=index + 1),
                reason="declined",
            )
        after = task_types.pattern(
            self.answers, DAY, self.morning_key,
            now=reset_time + timedelta(minutes=10),
        )
        self.assertEqual(after["type"]["id"], kind["id"])
        again = task_types.clean_slate(
            self.answers, now=reset_time + timedelta(hours=2))
        self.assertEqual(again["say"],
                         loader.load_config().replies.clean_slate)
        self.assertEqual(
            self.state_row()["clean_slate_reset_count"], 2)

    def test_hook_stalled_records_drop_at_stalled_at(self):
        kind, items = self.setup_drops()
        # setup_drops already used stalled once; use a fresh tagged item.
        item = self.make_items([
            f"{self.type_keyword(kind)} fresh",
        ])[0]
        self.tag(item["id"], kind["id"])
        old = self.now - timedelta(days=10)
        commitment_ledger.bind(
            self.answers, item["id"],
            self.config["commitments"]["lanes"][0], now=old,
        )
        stalled = commitment_ledger.stalled(
            self.answers, now=self.now)
        row = next(row for row in stalled["items"]
                   if row["id"] == item["id"])
        drops = [drop for drop in self.drop_rows()
                 if drop["item_id"] == item["id"]]
        self.assertEqual(len(drops), 1)
        self.assertEqual(drops[0]["reason"], "stalled")
        self.assertEqual(drops[0]["dropped_at"], row["stalled_at"])

    def test_hook_micro_decline_records_drop_at_offered_at(self):
        kind = self.types[0]
        item = self.make_items([
            f"{self.type_keyword(kind)} tiny",
        ])[0]
        self.tag(item["id"], kind["id"])
        old = self.now - timedelta(days=10)
        commitment_ledger.bind(
            self.answers, item["id"],
            self.config["commitments"]["lanes"][0], now=old,
        )
        out = micro_sequence.evaluate(
            self.answers, DAY, self.morning_key, now=self.now)
        self.assertEqual(out["trigger"], "dropped_commitment")
        micro_sequence.respond(
            self.answers, DAY, self.morning_key, "no", now=self.now)
        with store.connect(self.answers) as conn:
            offered = conn.execute(
                "SELECT offered_at FROM micro_offers "
                "WHERE date = ? AND question_key = ?",
                (DAY, self.morning_key),
            ).fetchone()["offered_at"]
        declined = [drop for drop in self.drop_rows()
                    if drop["item_id"] == item["id"]
                    and drop["reason"] == "declined"]
        self.assertEqual(len(declined), 1)
        self.assertEqual(declined[0]["dropped_at"], offered)


class DerivationAndSafetyTests(TaskTypesCase):
    def test_every_type_intervention_exists_and_validator_refuses_missing(self):
        ids = {item["id"] for item in self.playbook["interventions"]}
        for kind in self.types:
            self.assertIn(kind["intervention_id"], ids)
        bad = json.loads(json.dumps(self.config))
        bad["task_types"]["types"][0]["intervention_id"] = "missing_help"
        with self.assertRaises(loader.SsotError):
            loader.parse_config(json.dumps(bad))

    def test_changed_threshold_changes_result(self):
        original = self.config["task_types"]["drop_threshold"]
        self.setup_drops()
        self.config["task_types"]["drop_threshold"] = original + 1
        self.save_config()
        loader.clear_cache()
        quiet = task_types.pattern(
            self.answers, DAY, self.morning_key, now=self.now)
        self.assertIsNone(quiet["type"])
        self.config["task_types"]["drop_threshold"] = original
        self.save_config()
        loader.clear_cache()
        asked = task_types.pattern(
            self.answers, DAY, self.morning_key, now=self.now)
        self.assertIsNotNone(asked["type"])

    def test_changed_window_changes_result(self):
        inside = self.now - timedelta(days=10)
        self.setup_drops(when=inside)
        self.config["task_types"]["drop_window_days"] = 5
        self.save_config()
        loader.clear_cache()
        quiet = task_types.pattern(
            self.answers, DAY, self.morning_key, now=self.now)
        self.assertIsNone(quiet["type"])
        self.config["task_types"]["drop_window_days"] = 20
        self.save_config()
        loader.clear_cache()
        asked = task_types.pattern(
            self.answers, DAY, self.morning_key, now=self.now)
        self.assertIsNotNone(asked["type"])

    def test_changed_wording_changes_say(self):
        kind = self.types[0]
        word = self.type_keyword(kind)
        new_line = "New line for {type_name}?"
        self.config["task_types"]["suggest_line"] = new_line
        self.save_config()
        loader.clear_cache()
        out = task_types.suggest(word)
        self.assertEqual(
            out["say"], new_line.format(type_name=kind["spoken_name"]))
        new_question = "New question for {type_name}?"
        self.config["task_types"]["question_line"] = new_question
        self.save_config()
        loader.clear_cache()
        self.setup_drops(kind=kind)
        asked = task_types.pattern(
            self.answers, DAY, self.morning_key, now=self.now)
        self.assertEqual(
            asked["say"],
            f"{new_question.format(type_name=kind['spoken_name'])} "
            f"{self.rules['skip_line']}",
        )

    def test_no_output_shows_a_drop_count(self):
        kind, items = self.setup_drops()
        asked = self.pattern()
        threshold = str(self.rules["drop_threshold"])
        number = re.compile(rf"(?<!\w){re.escape(threshold)}(?!\w)")
        outputs = [
            task_types.suggest(self.type_keyword(kind)),
            self.tag(items[0]["id"], kind["id"], now=self.now),
            task_types.drop(
                self.answers, items[0]["id"], "declined",
                dropped_at=self.now,
            ),
            asked,
            self.tt("answer", "--skip"),
            task_types.clean_slate(self.answers, now=self.now),
        ]
        for out in outputs:
            dumped = json.dumps(out, ensure_ascii=False)
            self.assertNotIn("count", dumped.lower())
            self.assertNotIn("drops", dumped.lower())
            self.assertIsNone(number.search(dumped), dumped)
        reply = task_types.suggest(self.type_keyword(kind))
        dumped_reply = json.dumps(reply, ensure_ascii=False).lower()
        self.assertNotIn("drops", dumped_reply)
        self.assertNotIn("count", dumped_reply)


if __name__ == "__main__":
    unittest.main()