"""Tests for one tiny step at a time (COA-1426)."""
import json
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import capacity  # noqa: E402
import commitment_ledger  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402
from tests.test_store import StoreCase  # noqa: E402


class MicroCase(StoreCase):
    """Shared helpers for the micro-sequence tests."""

    def setUp(self):
        super().setUp()
        self.tz = ZoneInfo(self.config["timezone"])
        self.now = datetime.now(self.tz).replace(
            hour=12, minute=0, second=0, microsecond=0)
        self.today = self.now.date().isoformat()
        self.rules = self.config["micro_sequence"]
        registry = loader.load_registry()
        questions = [question for phase in registry.phases
                     for question in phase.questions]
        self.key = questions[0].key
        self.other_key = questions[1].key
        self._words = 0

    def micro_proc(self, *args):
        return self.run_tool(
            "flow/micro_sequence.py", "--answers-dir", str(self.answers),
            *map(str, args),
        )

    def micro(self, *args, code=0):
        proc = self.micro_proc(*args)
        if code == 0:
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            return json.loads(proc.stdout)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        self.assertTrue(proc.stderr.startswith("REFUSED:"), proc.stderr)
        self.assertEqual(proc.stderr.count("Fix:"), 1, proc.stderr)
        return proc.stderr

    def words(self, text):
        self._words += 1
        path = self.tmp / f"words-{self._words}.txt"
        path.write_text(text, encoding="utf-8")
        return path

    def steps_file(self, steps):
        self._words += 1
        path = self.tmp / f"steps-{self._words}.json"
        path.write_text(json.dumps(steps), encoding="utf-8")
        return path

    def make_items(self, texts, old_days=None):
        marker = self.config["commitments"]["action_marker"]
        body = "words\n" + "\n".join(f"{marker} {text}" for text in texts)
        proc = self.run_tool(
            "flow_runner.py", "--date", self.today, "--log", self.key,
            "--answer-file", str(self.words(body)),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        listed = json.loads(self.run_tool(
            "flow/commitment_ledger.py", "--answers-dir", str(self.answers),
            "list",
        ).stdout)["items"]
        rows = []
        for index, text in enumerate(texts):
            item = next(row for row in listed if row["text"] == text)
            if old_days is not None:
                threshold = self.config["commitments"]["commitment_stall_days"]
                moved = self.now - timedelta(days=threshold + old_days[index])
                commitment_ledger.bind(
                    self.answers, item["id"],
                    self.config["commitments"]["lanes"][0], now=moved,
                )
            rows.append(item)
        return rows[0] if len(rows) == 1 else rows

    def make_item(self, text="call the dentist", old=False, days=1):
        return self.make_items([text], [days] if old else None)

    def make_plan(self, actions=("open the form", "type my name", "save the file"),
                  item_id=None, minutes=2):
        steps = [{"action": action, "minutes": minutes}
                 for action in actions]
        args = ["plan", "--goal", "form", "--steps-file",
                self.steps_file(steps), "--confirmed", "yes"]
        if item_id is not None:
            args += ["--item-id", item_id]
        return self.micro(*args)

    def obligation_snapshot(self):
        folder = self.answers / ".reply-obligations"
        if not folder.exists():
            return {}
        return {
            str(path.relative_to(folder)): path.read_bytes()
            for path in sorted(folder.rglob("*")) if path.is_file()
        }


class TriggerTests(MicroCase):
    """Each trigger fires on its own, in order, and a quiet check stays quiet."""

    def test_dropped_commitment_fires_alone(self):
        item = self.make_item(old=True)
        out = self.micro("evaluate", "--date", self.today,
                         "--question-key", self.key)
        self.assertEqual(out["trigger"], "dropped_commitment")
        self.assertEqual(
            out["say"],
            self.rules["offer_line"].replace("{item}", item["text"]),
        )
        self.assertEqual(out["intervention_id"], self.rules["intervention_id"])

    def test_verbal_cue_fires_alone(self):
        out = self.micro("evaluate", "--date", self.today,
                         "--question-key", self.key,
                         "--text-file", self.words("I'm stuck"))
        self.assertEqual(out["trigger"], "verbal_cue")
        self.assertIn(self.rules["phase_lines"]["intercept"], out["say"])
        self.assertIn(self.rules["phase_lines"]["shrink"], out["say"])
        self.assertEqual(out["intervention_id"], self.rules["intervention_id"])

    def test_latency_fires_alone(self):
        out = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--latency-ms", self.rules["latency_trigger_ms"] + 1,
        )
        self.assertEqual(out["trigger"], "latency")
        self.assertIn(self.rules["phase_lines"]["intercept"], out["say"])
        self.assertIn(self.rules["phase_lines"]["shrink"], out["say"])

    def test_stall_ratio_fires_alone(self):
        expected = 2
        out = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--dictation-seconds", self.rules["stall_ratio_trigger"] * expected,
            "--expected-seconds", expected,
        )
        self.assertEqual(out["trigger"], "stall_ratio")
        self.assertIn(self.rules["phase_lines"]["shrink"], out["say"])

    def test_low_capacity_fires_alone(self):
        item = self.make_item(text="water the plants")
        capacity.set_mode(
            self.answers, self.rules["low_capacity_modes"][0], "yes",
            capacity.DEFAULT_REASON, now=self.now,
        )
        loader.clear_cache()
        out = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--item-id", item["id"],
        )
        self.assertEqual(out["trigger"], "low_capacity")
        self.assertEqual(
            out["say"],
            self.rules["offer_line"].replace("{item}", item["text"]),
        )
        self.assertEqual(out["intervention_id"], self.rules["intervention_id"])

    def test_order_puts_dropped_commitment_before_verbal_cue(self):
        self.make_item(old=True)
        out = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--text-file", self.words("I'm stuck"),
            "--latency-ms", self.rules["latency_trigger_ms"] + 1,
        )
        self.assertEqual(out["trigger"], "dropped_commitment")

    def test_quiet_check_has_no_say(self):
        out = self.micro("evaluate", "--date", self.today,
                         "--question-key", self.key,
                         "--text-file", self.words("All good here"))
        self.assertIsNone(out["trigger"])
        self.assertNotIn("say", out)
        self.assertNotIn("intervention_id", out)

    def test_quadrant_no_quadrant_with_light_fires_and_full_does_not(self):
        item = self.make_item(text="water the plants")
        quadrant = self.rules["no_quadrant"]
        capacity.set_mode(
            self.answers, self.rules["low_capacity_modes"][0], "yes",
            capacity.DEFAULT_REASON, now=self.now,
        )
        loader.clear_cache()
        fired = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--item-id", item["id"], "--quadrant", quadrant,
        )
        self.assertEqual(fired["trigger"], "low_capacity")
        capacity.set_mode(
            self.answers, self.config["capacity"]["default_mode"], "yes",
            capacity.DEFAULT_REASON, now=self.now,
        )
        loader.clear_cache()
        quiet = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--item-id", item["id"], "--quadrant", quadrant,
        )
        self.assertIsNone(quiet["trigger"])
        self.assertNotIn("say", quiet)

    def test_oldest_stalled_item_is_offered_once_per_check_in(self):
        oldest, newer = self.make_items(
            ["call the dentist", "buy a lamp"], old_days=[4, 1])
        first = self.micro("evaluate", "--date", self.today,
                           "--question-key", self.key)
        self.assertEqual(first["trigger"], "dropped_commitment")
        self.assertEqual(first["item_id"], oldest["id"])
        self.assertIn(oldest["text"], first["say"])
        self.assertNotIn(newer["text"], first["say"])
        again = self.micro("evaluate", "--date", self.today,
                           "--question-key", self.key)
        self.assertIsNone(again["trigger"])
        with store.connect(self.answers) as conn:
            rows = conn.execute("SELECT * FROM micro_offers").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["response"], "waiting")
        no = self.micro("respond", "--date", self.today,
                        "--question-key", self.key, "--decision", "no")
        self.assertEqual(no["say"], self.config["playbook"]["decline_reply"])
        self.assertEqual(
            self.micro("evaluate", "--date", self.today,
                       "--question-key", self.key)["trigger"],
            None,
        )
        items = commitment_ledger.list_items(self.answers)["items"]
        still = next(row for row in items if row["id"] == oldest["id"])
        self.assertEqual(still["state"], "stalled")
        next_check = self.micro("evaluate", "--date", self.today,
                                "--question-key", self.other_key)
        self.assertEqual(next_check["trigger"], "dropped_commitment")
        self.assertEqual(next_check["item_id"], oldest["id"])
        with store.connect(self.answers) as conn:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM micro_offers").fetchone()[0],
                2,
            )

    def test_respond_yes_returns_the_shrink_line(self):
        self.micro("evaluate", "--date", self.today, "--question-key", self.key,
                   "--text-file", self.words("I'm stuck"))
        yes = self.micro("respond", "--date", self.today,
                         "--question-key", self.key, "--decision", "yes")
        self.assertEqual(
            yes["say"], self.rules["phase_lines"]["shrink"])

    def test_crisis_phrase_returns_only_the_protocol(self):
        phrase = self.config["playbook"]["crisis_phrases"][0]
        out = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--text-file", self.words(f"Sometimes {phrase}."),
        )
        self.assertEqual(out["kind"], "crisis")
        self.assertEqual(out["say"], self.config["playbook"]["crisis_protocol"])
        self.assertNotIn("trigger", out)
        self.assertNotIn("intervention_id", out)
        self.assertEqual(set(out), {"ok", "command", "kind", "say", "next_step"})


class PlanAndStepTests(MicroCase):
    """A checked plan speaks one step at a time and stamps an honest start."""

    def test_plan_returns_only_step_one(self):
        actions = ["open the form", "type my name", "save the file"]
        out = self.make_plan(actions=actions)
        self.assertEqual(out["step"]["action"], actions[0])
        self.assertEqual(out["step"]["position"], 1)
        self.assertIn(actions[0], out["say"])
        dumped = json.dumps(out)
        for other in actions[1:]:
            self.assertNotIn(other, dumped)

    def test_oversize_step_is_refused_with_one_fix(self):
        actions = ["open the form", "type my name", "save the file"]
        bad_minutes = self.rules["max_step_minutes"] + 1
        steps = [
            {"action": actions[0], "minutes": bad_minutes},
            *[{"action": name, "minutes": self.rules["min_step_minutes"]}
              for name in actions[1:]],
        ]
        stderr = self.micro(
            "plan", "--goal", "form", "--steps-file",
            self.steps_file(steps), "--confirmed", "yes", code=1,
        )
        self.assertIn(
            f'Fix: split "{actions[0]}" into steps of at most '
            f'{self.rules["max_step_minutes"]} minutes.', stderr,
        )
        with store.connect(self.answers) as conn:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM micro_plans").fetchone()[0],
                0,
            )

    def test_plan_is_refused_without_yes_wrong_count_or_empty_action(self):
        actions = ["open the form", "type my name", "save the file"]
        steps = [{"action": name, "minutes": self.rules["min_step_minutes"]}
                 for name in actions]
        self.micro("plan", "--goal", "form", "--steps-file",
                   self.steps_file(steps), "--confirmed", "no", code=1)
        too_few = steps[:self.rules["min_steps"] - 1]
        self.micro("plan", "--goal", "form", "--steps-file",
                   self.steps_file(too_few), "--confirmed", "yes", code=1)
        too_many = steps + [dict(steps[0])] * (
            self.rules["max_steps"] - len(steps) + 1)
        self.micro("plan", "--goal", "form", "--steps-file",
                   self.steps_file(too_many), "--confirmed", "yes", code=1)
        empty = [{"action": "   ", "minutes": self.rules["min_step_minutes"]},
                 *steps[1:]]
        self.micro("plan", "--goal", "form", "--steps-file",
                   self.steps_file(empty), "--confirmed", "yes", code=1)

    def test_next_holds_one_step_and_no_other_step_text(self):
        actions = ["open the form", "type my name", "save the file"]
        made = self.make_plan(actions=actions)
        out = self.micro("next", "--plan-id", made["plan_id"])
        self.assertEqual(out["step"]["action"], actions[0])
        self.assertEqual(
            out["say"],
            self.rules["phase_lines"]["action_lock"].replace(
                "{step}", actions[0]),
        )
        dumped = json.dumps(out)
        self.assertIn(actions[0], dumped)
        for other in actions[1:]:
            self.assertNotIn(other, dumped)

    def test_finishing_step_one_stamps_the_item_and_clears_stalled(self):
        actions = ["open the form", "type my name", "save the file"]
        item = self.make_item(old=True, days=2)
        stalled_before = commitment_ledger.stalled(
            self.answers, now=self.now)
        self.assertEqual([row["id"] for row in stalled_before["items"]],
                         [item["id"]])
        made = self.make_plan(actions=actions, item_id=item["id"])
        out = self.micro("done", "--plan-id", made["plan_id"])
        self.assertTrue(out["honest_start_win"])
        self.assertEqual(out["say"], self.rules["win_line"])
        self.assertEqual(out["step"]["action"], actions[1])
        self.assertNotIn(actions[2], json.dumps(out))
        self.assertNotIn("points", json.dumps(out))
        self.assertNotIn("token", json.dumps(out))
        with store.connect(self.answers) as conn:
            events = [row["event"] for row in conn.execute(
                "SELECT event FROM commitment_events WHERE item_id = ? "
                "ORDER BY id", (item["id"],)).fetchall()]
            row = conn.execute(
                "SELECT state, last_moved_at FROM commitments WHERE id = ?",
                (item["id"],)).fetchone()
        self.assertIn("honest_start", events)
        self.assertEqual(row["state"], "open")
        after = commitment_ledger.stalled(self.answers, now=self.now)
        self.assertEqual(after["items"], [])

    def test_reply_obligations_are_unchanged(self):
        item = self.make_item(old=True)
        before = self.obligation_snapshot()
        made = self.make_plan(item_id=item["id"])
        self.micro("next", "--plan-id", made["plan_id"])
        self.micro("done", "--plan-id", made["plan_id"])
        self.micro("evaluate", "--date", self.today, "--question-key", self.key,
                   "--text-file", self.words("I'm stuck"))
        self.micro("respond", "--date", self.today, "--question-key", self.key,
                   "--decision", "no")
        self.assertEqual(self.obligation_snapshot(), before)


class DerivationTests(MicroCase):
    """Editing SSOT values in a config copy changes the command output."""

    def test_changed_latency_trigger_changes_the_result(self):
        latency = self.rules["latency_trigger_ms"] + 1
        fired = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--latency-ms", latency,
        )
        self.assertEqual(fired["trigger"], "latency")
        self.config["micro_sequence"]["latency_trigger_ms"] = (
            self.rules["latency_trigger_ms"] * 2)
        self.save_config()
        loader.clear_cache()
        quiet = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--latency-ms", latency,
        )
        self.assertIsNone(quiet["trigger"])

    def test_changed_trigger_pattern_changes_the_result(self):
        fired = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--text-file", self.words("a wall of awful moment"),
        )
        self.assertEqual(fired["trigger"], "verbal_cue")
        self.config["micro_sequence"]["trigger_patterns"] = [r"\bzonk\b"]
        self.save_config()
        loader.clear_cache()
        quiet = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--text-file", self.words("a wall of awful moment"),
        )
        self.assertIsNone(quiet["trigger"])
        hit = self.micro(
            "evaluate", "--date", self.today, "--question-key", self.key,
            "--text-file", self.words("a zonk moment"),
        )
        self.assertEqual(hit["trigger"], "verbal_cue")

    def test_changed_offer_line_changes_the_say(self):
        item = self.make_item(old=True)
        first = self.micro("evaluate", "--date", self.today,
                           "--question-key", self.key)
        self.assertEqual(
            first["say"],
            self.rules["offer_line"].replace("{item}", item["text"]),
        )
        self.config["micro_sequence"]["offer_line"] = "Try {item} now."
        self.save_config()
        loader.clear_cache()
        second = self.micro("evaluate", "--date", self.today,
                            "--question-key", self.other_key)
        self.assertEqual(second["trigger"], "dropped_commitment")
        self.assertEqual(
            second["say"], f"Try {item['text']} now.",
        )


if __name__ == "__main__":
    unittest.main()
