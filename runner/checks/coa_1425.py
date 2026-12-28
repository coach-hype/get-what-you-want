"""COA-1425: the day off is quiet, and a sprint earns a break, not play.

What this is: the acceptance check for COA-1425, Unschedule.
Why it exists: the day off must be quiet.
Benefits: the worker that builds a ticket cannot edit its own exam.
How to use it: the runner runs it; its command is in runner/settings.json.
One next step: read runner/README.md.
"""
import datetime
import json
import unittest

from common import Case


class Season(Case):
    """The unschedule through its commands."""

    def plan(self, *words, code=0):
        """Run the unschedule on this test's folder."""
        return self.tool("flow/unschedule.py", "--answers-dir", self.answers, *words, code=code)

    def start(self, season):
        """Answer the four questions, then save a season."""
        asked = self.plan("onboard")
        for _ in range(4):
            asked = self.plan("onboard", "--key", asked["key"], "--answer-file",
                              self.say("made-up words")) if "key" in asked else asked
        return self.say(json.dumps(season))

    def test_day_off_and_sprint(self):
        """Today as the day off: a quiet nudge. A sprint gives a break line."""
        season = self.config["unschedule"]["example_season"]
        day = datetime.date.fromisoformat(self.today).strftime("%a").lower()
        season = {**season, "day_off": day}
        path = self.start(season)
        self.plan("onboard", "--season-file", path, "--confirmed", "yes")
        out = self.tool("flow_runner.py", "--date", self.today, "--nudge")
        self.assertEqual(out["nudge"], "day_off")
        self.assertEqual(out["message"],
                         self.config["unschedule"]["day_off"]["standby_line"])
        self.assertEqual(self.plan("voids", "--date", self.today)["voids"], [])
        sprint = self.plan("log-sprint", "--minutes", "30", "--label", "draft")
        self.assertTrue(sprint["quality"])
        self.assertIn("30", sprint["say"])

    def test_booked_work_is_refused(self):
        """A season with work booked ahead is not saved."""
        season = {**self.config["unschedule"]["example_season"], "work": []}
        path = self.start(season)
        self.assertIn("Fix:", self.plan("onboard", "--season-file", path,
                                        "--confirmed", "yes", code=1))


if __name__ == "__main__":
    unittest.main()
