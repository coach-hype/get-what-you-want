"""Tests for the local store (COA-1428). Temporary databases only."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import store  # noqa: E402
from ssot import loader  # noqa: E402

DAY = "2026-12-27"
TODAY = date.fromisoformat(DAY)


def answers_text(day, *answers):
    """Build a synthetic answers file from (id, key, text) triples."""
    blocks = [f"### {qid} {key} — scheduled first thing GMT, actual "
              f"{day}T07:40:00+00:00 Europe/London\n{text}\n"
              for qid, key, text in answers]
    return f"# Answers {day}\n\n" + "\n".join(blocks)


class StoreCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.answers = self.tmp / "answers"
        self.answers.mkdir()
        self.config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
        self.config["timezone"] = "Europe/London"
        self.config["timezone_label"] = "GMT"
        self.config["paths"]["answers_dir"] = str(self.answers)
        self.config_file = self.tmp / loader.LOCAL_CONFIG_NAME
        self.save_config()
        env = mock.patch.dict(os.environ, {
            loader.CONFIG_ENV: str(self.config_file),
            "HOME": str(self.tmp / "fake-home"),
            "GET_WHAT_YOU_WANT_ANSWERS_DIR": str(self.answers),
        })
        env.start()
        self.addCleanup(env.stop)

    def save_config(self):
        self.config_file.write_text(json.dumps(self.config), encoding="utf-8")

    def write_day(self, day, *answers):
        path = self.answers / f"answers-{day}.md"
        path.write_text(answers_text(day, *answers), encoding="utf-8")
        return path

    def run_tool(self, name, *args):
        return subprocess.run([sys.executable, str(ROOT / name), *args],
                              capture_output=True, text=True)

    def log(self, text):
        path = self.tmp / "answer.txt"
        path.write_text(text, encoding="utf-8")
        return self.run_tool("flow_runner.py", "--date", DAY, "--log",
                             "pain_tolerate", "--answer-file", str(path))


class MigrationTests(StoreCase):
    def test_new_file_gets_every_step(self):
        with store.connect(self.answers) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],
                             len(store.MIGRATIONS))
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)

    def test_older_file_keeps_its_rows(self):
        path = self.write_day(DAY, ("M01", "pain_tolerate", "old walnut answer"))
        older = store.MIGRATIONS[:1]
        with mock.patch.object(store.migrate, "__defaults__", (older,)):
            store.index_answers_file(self.answers, path)
        self.assertEqual(len(store.search_answers(self.answers, "walnut")), 1)

    def test_a_failed_step_changes_nothing(self):
        broken = store.MIGRATIONS + (("CREATE TABLE extra (id)", "NOT SQL"),)
        with store.connect(self.answers) as conn:
            with self.assertRaises(Exception):
                store.migrate(conn, broken)
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],
                             len(store.MIGRATIONS))
            self.assertIsNone(conn.execute(
                "SELECT 1 FROM sqlite_master WHERE name = 'extra'").fetchone())

    def test_newer_file_is_refused(self):
        with store.connect(self.answers) as conn:
            with self.assertRaises(store.StoreError):
                store.migrate(conn, store.MIGRATIONS[:1])

    def test_no_cascade_deletes(self):
        sql = " ".join(statement for step in store.MIGRATIONS for statement in step)
        self.assertNotIn("CASCADE", sql.upper())


class AnswerIndexTests(StoreCase):
    def test_reindex_matches_the_files_and_is_repeatable(self):
        self.write_day("2026-12-26", ("M01", "pain_tolerate", "first walnut"))
        self.write_day(DAY, ("M01", "pain_tolerate", "second walnut"),
                       ("M04", "pain_truth", "a plain truth"))
        self.assertEqual(store.reindex(self.answers), 3)
        before = store.recent_answers(self.answers, 7, TODAY)
        self.assertEqual(store.reindex(self.answers), 3)
        self.assertEqual(store.recent_answers(self.answers, 7, TODAY), before)
        self.assertEqual([row.answer for row in before],
                         ["a plain truth", "second walnut", "first walnut"])

    def test_search_drops_a_removed_answer(self):
        path = self.write_day(DAY, ("M01", "pain_tolerate", "crimson lantern"))
        store.reindex(self.answers)
        self.assertEqual(len(store.search_answers(self.answers, "lantern")), 1)
        path.unlink()
        store.reindex(self.answers)
        self.assertEqual(store.search_answers(self.answers, "lantern"), [])

    def test_search_treats_punctuation_as_text(self):
        self.write_day(DAY, ("M01", "pain_tolerate", 'she said "no" - again'))
        store.reindex(self.answers)
        self.assertEqual(len(store.search_answers(self.answers, 'said "no" -')), 1)

    def test_skips_are_not_answers(self):
        (self.answers / f"answers-{DAY}.md").write_text(
            f"# Answers {DAY}\n\n### M01 pain_tolerate — skipped (no answer)\n")
        self.assertEqual(store.reindex(self.answers), 0)


class QueryTests(StoreCase):
    def test_windows_and_limits_come_from_the_ssot(self):
        self.write_day("2026-12-26", ("M01", "pain_tolerate", "walnut one"))
        self.write_day(DAY, ("M01", "pain_tolerate", "walnut two"))
        store.reindex(self.answers)

        def sizes():
            return (len(store.recent_answers(self.answers, today=TODAY)),
                    len(store.answers_for_question(
                        self.answers, "pain_tolerate", today=TODAY)),
                    len(store.search_answers(self.answers, "walnut")))
        self.assertEqual(sizes(), (2, 2, 2))
        self.config["store"]["queries"].update(
            recent_answers_days=1, answers_for_question_days=1,
            search_answers_limit=1, search_answers_max_limit=1)
        self.save_config()
        self.assertEqual(sizes(), (1, 1, 1))
        with self.assertRaises(store.StoreError) as caught:
            store.search_answers(self.answers, "walnut", 2)
        self.assertEqual(str(caught.exception).count("Fix:"), 1)

    def test_bad_input_is_refused(self):
        for call in (lambda: store.search_answers(self.answers, "  "),
                     lambda: store.recent_answers(self.answers, 0),
                     lambda: store.answers_for_question(self.answers, "nope")):
            with self.assertRaises(store.StoreError):
                call()


class ChangedAnswerTests(StoreCase):
    """Search finds what the person says now, not what they took back."""

    def amend(self, text, *extra):
        path = self.tmp / "changed.txt"
        path.write_text(text, encoding="utf-8")
        done = self.run_tool("flow/repair_amend.py", "--date", DAY, "amend", "--key",
                             "pain_tolerate", "--answer-file", str(path),
                             "--said-file", str(path),
                             "--reason", "test", "--actor", "test", *extra)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def found(self, word):
        return [row.answer for row in store.search_answers(self.answers, word)]

    def test_a_change_is_found_at_once_and_the_old_words_are_not(self):
        self.assertEqual(self.log("my walnut kitchen").returncode, 0)
        self.amend("the crimson garden")
        self.assertEqual(self.found("garden"), ["the crimson garden"])
        self.assertEqual(self.found("walnut"), [])
        self.amend("the cobalt porch")
        self.assertEqual((self.found("porch"), self.found("garden")), (["the cobalt porch"], []))
        text = (self.answers / f"answers-{DAY}.md").read_text("utf-8")
        for words in ("my walnut kitchen", "the crimson garden", "the cobalt porch"):
            self.assertIn(words, text)

    def test_added_words_keep_the_first_ones(self):
        self.assertEqual(self.log("my walnut kitchen").returncode, 0)
        self.amend("and the garden", "--append")
        self.assertEqual(self.found("walnut"), ["my walnut kitchen and the garden"])

    def test_every_query_and_a_rebuild_agree(self):
        self.assertEqual(self.log("my walnut kitchen").returncode, 0)
        self.amend("the crimson garden")
        for _ in range(2):
            self.assertEqual([row.answer for row in store.recent_answers(self.answers, 7, TODAY)],
                             ["the crimson garden"])
            self.assertEqual([row.answer for row in store.answers_for_question(
                self.answers, "pain_tolerate", 7, TODAY)], ["the crimson garden"])
            self.assertEqual(store.reindex(self.answers), 1)

    def test_an_answer_given_again_replaces_the_first(self):
        self.write_day(DAY, ("M01", "pain_tolerate", "first walnut"),
                       ("M01", "pain_tolerate", "second garden"))
        self.assertEqual(store.reindex(self.answers), 1)
        self.assertEqual((self.found("walnut"), self.found("garden")), ([], ["second garden"]))

    def test_a_question_we_no_longer_ask_is_still_found(self):
        self.write_day(DAY, ("M99", "a_retired_question", "an old lantern"))
        self.assertEqual(store.reindex(self.answers), 1)
        self.assertEqual(self.found("lantern"), ["an old lantern"])

    def test_a_broken_index_never_blocks_a_change(self):
        self.assertEqual(self.log("my walnut kitchen").returncode, 0)
        store.database_path(self.answers).write_bytes(b"not a database")
        path = self.tmp / "changed.txt"
        path.write_text("the crimson garden", encoding="utf-8")
        done = self.run_tool("flow/repair_amend.py", "--date", DAY, "amend", "--key",
                             "pain_tolerate", "--answer-file", str(path),
                             "--said-file", str(path),
                             "--reason", "test", "--actor", "test")
        self.assertEqual(done.returncode, 0)
        self.assertIn("store.py reindex", done.stderr)
        self.assertIn("the crimson garden",
                      (self.answers / f"answers-{DAY}.md").read_text("utf-8"))


class RunnerAndCliTests(StoreCase):
    def test_log_then_every_command(self):
        logged = self.log("a synthetic cobalt answer")
        self.assertEqual((logged.returncode, logged.stderr), (0, ""))
        found = json.loads(
            self.run_tool("flow/store.py", "search-answers", "cobalt").stdout)["answers"]
        self.assertEqual([row["answer_sha256"] for row in found],
                         [json.loads(logged.stdout)["answer_sha256"]])
        for args in (["init"], ["reindex"], ["recent-answers", "--days", "3650"],
                     ["answers-for-question", "pain_tolerate"]):
            proc = self.run_tool("flow/store.py", *args)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(json.loads(proc.stdout)["ok"])

    def test_index_failure_never_touches_the_log(self):
        blocked = self.answers / self.config["store"]["file_name"]
        blocked.mkdir()
        proc = self.log("still saved")
        self.assertEqual(proc.returncode, 0)
        receipt = json.loads(proc.stdout)
        self.assertNotIn("index", receipt)
        self.assertEqual(proc.stderr.count("Fix:"), 1)
        self.assertIn("still saved", Path(receipt["file"]).read_text("utf-8"))

    def test_help_names_all_four_parts(self):
        text = self.run_tool("flow/store.py", "--help").stdout
        for part in ("NAME", "PURPOSE", "USAGE", "RECOMMENDED NEXT STEP"):
            self.assertIn(part, text)


if __name__ == "__main__":
    unittest.main()
