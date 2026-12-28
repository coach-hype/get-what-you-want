"""Tests for the help log (COA-1424)."""
import json
import sys
import unittest
import uuid
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import capacity  # noqa: E402
import intervention_log  # noqa: E402
import store  # noqa: E402
from ssot.models import InterventionTelemetryEvent  # noqa: E402
from tests.test_store import StoreCase  # noqa: E402


class LogCase(StoreCase):
    def setUp(self):
        super().setUp()
        self.tz = ZoneInfo(self.config["timezone"])
        self.now = datetime.now(self.tz).replace(
            hour=12, minute=0, second=0, microsecond=0)
        self.state_ids = [
            state["state_id"] for state in self.config["playbook"]["states"]]
        self.intervention_ids = [
            item["id"] for item in self.config["playbook"]["interventions"]]

    def save_event(self, **overrides):
        fields = {
            "state": self.state_ids[0],
            "intervention_id": self.intervention_ids[0],
            "response": "ACCEPTED",
            "outcome": "HONEST_START_WIN",
            "checkin_slot": 1,
            "confidence": 0.9,
            "confirmed": "yes",
            "now": self.now,
        }
        fields.update(overrides)
        return intervention_log.record(
            self.answers, fields.pop("state"),
            fields.pop("intervention_id"), fields.pop("response"),
            fields.pop("outcome"), fields.pop("checkin_slot"), **fields)


class RoundTripTests(LogCase):
    def test_one_event_round_trips_with_the_current_mode(self):
        capacity.set_mode(
            self.answers, "LIGHT", "yes", capacity.DEFAULT_REASON,
            now=self.now)
        event = self.save_event(checkin_slot=3, confidence=0.9)
        uuid.UUID(event.event_id)
        self.assertEqual(event.timestamp, self.now.isoformat())
        self.assertEqual(event.capacity_mode_at_event, "LIGHT")
        with store.read_only(self.answers) as conn:
            row = conn.execute(
                "SELECT * FROM intervention_events WHERE event_id = ?",
                (event.event_id,),
            ).fetchone()
        stored = InterventionTelemetryEvent(**dict(row))
        self.assertEqual(stored, event)
        self.assertEqual(stored.detected_state, self.state_ids[0])
        self.assertEqual(stored.intervention_id, self.intervention_ids[0])

    def test_confidence_can_be_none(self):
        event = self.save_event(confidence=None)
        self.assertIsNone(event.confidence_score)

    def test_summary_counts_by_state_intervention_slot_and_outcome(self):
        first, second = self.state_ids[:2]
        one, two = self.intervention_ids[:2]
        rows = [
            (first, one, 1, "ACCEPTED", "HONEST_START_WIN"),
            (first, two, 2, "DECLINED", "ABANDONED"),
            (second, one, 2, "ACCEPTED", "FULL_COMPLETION"),
            (second, one, 6, "MODIFIED", "PAUSED_CLEAN"),
        ]
        for index, (state, intervention, slot, response, outcome) in enumerate(rows):
            self.save_event(
                state=state, intervention_id=intervention,
                checkin_slot=slot, response=response, outcome=outcome,
                now=self.now.replace(second=index))
        counts = intervention_log.summary(self.answers)
        self.assertEqual(counts["by_state"], {first: 2, second: 2})
        self.assertEqual(counts["by_intervention"], {one: 3, two: 1})
        self.assertEqual(counts["by_slot"], {"1": 1, "2": 2, "6": 1})
        self.assertEqual(counts["by_outcome"], {
            "HONEST_START_WIN": 1,
            "ABANDONED": 1,
            "FULL_COMPLETION": 1,
            "PAUSED_CLEAN": 1,
        })

    def test_summary_on_a_fresh_folder_creates_no_file(self):
        path = store.database_path(self.answers)
        self.assertFalse(path.exists())
        counts = intervention_log.summary(self.answers)
        self.assertEqual(counts["by_state"], {})
        self.assertFalse(path.exists())


class RefusalTests(LogCase):
    def test_record_refuses_without_yes_and_unknown_ids(self):
        with self.assertRaises(intervention_log.InterventionLogError) as caught:
            self.save_event(confirmed="no")
        self.assertIn("Fix:", str(caught.exception))
        with self.assertRaises(intervention_log.InterventionLogError) as caught:
            self.save_event(state="not_a_state_xyz")
        text = str(caught.exception)
        self.assertIn("Fix:", text)
        for state_id in self.state_ids:
            self.assertIn(state_id, text)
        with self.assertRaises(intervention_log.InterventionLogError) as caught:
            self.save_event(intervention_id="not_an_intervention_xyz")
        text = str(caught.exception)
        self.assertIn("Fix:", text)
        for intervention_id in self.intervention_ids:
            self.assertIn(intervention_id, text)
        self.assertEqual(intervention_log.summary(self.answers)["by_state"], {})

    def test_cli_refusal_is_one_line_with_a_fix(self):
        proc = self.run_tool(
            "flow/intervention_log.py", "--answers-dir", str(self.answers),
            "record", "--state", self.state_ids[0],
            "--intervention-id", self.intervention_ids[0],
            "--response", "ACCEPTED", "--outcome", "HONEST_START_WIN",
            "--checkin-slot", "1", "--confirmed", "no")
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(proc.stderr.startswith("REFUSED:"), proc.stderr)
        self.assertEqual(proc.stderr.count("Fix:"), 1, proc.stderr)

    def test_cli_record_and_summary_round_trip(self):
        proc = self.run_tool(
            "flow/intervention_log.py", "--answers-dir", str(self.answers),
            "record", "--state", self.state_ids[0],
            "--intervention-id", self.intervention_ids[0],
            "--response", "ACCEPTED", "--outcome", "HONEST_START_WIN",
            "--checkin-slot", "2", "--confidence", "0.9",
            "--confirmed", "yes")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        saved = json.loads(proc.stdout)
        self.assertTrue(saved["ok"])
        self.assertEqual(
            saved["event"]["detected_state"], self.state_ids[0])
        summary = self.run_tool(
            "flow/intervention_log.py", "--answers-dir", str(self.answers),
            "summary")
        self.assertEqual(summary.returncode, 0, summary.stderr)
        counts = json.loads(summary.stdout)
        self.assertEqual(counts["by_state"], {self.state_ids[0]: 1})
        self.assertEqual(counts["by_slot"], {"2": 1})

    def test_model_refuses_an_extra_field(self):
        base = {
            "event_id": str(uuid.uuid4()),
            "timestamp": self.now.isoformat(),
            "checkin_slot": 1,
            "detected_state": self.state_ids[0],
            "confidence_score": 0.9,
            "intervention_id": self.intervention_ids[0],
            "user_response": "ACCEPTED",
            "execution_outcome": "HONEST_START_WIN",
            "capacity_mode_at_event": "FULL",
        }
        self.assertEqual(set(InterventionTelemetryEvent.model_fields), set(base))
        for extra, value in (("task_energy_quadrant", "RED_HIGH_DEMAND"),  # ssot-ok: invented forbidden field value, coincides with a config quadrant name
                             ("reward_stamped", {"gold_blocks_added": 1})):
            with self.subTest(extra):
                with self.assertRaises(ValidationError):
                    InterventionTelemetryEvent(**base, **{extra: value})


if __name__ == "__main__":
    unittest.main()
