"""COA-1426: one step at a time, and oversize steps are refused."""
import json
import unittest

from common import Case


class Steps(Case):
    """The tiny plan through its commands."""

    def micro(self, *words, code=0):
        """Run the micro sequence on this test's folder."""
        return self.tool("micro_sequence.py", "--answers-dir", self.answers,
                         *words, code=code)

    def test_stuck_then_steps(self):
        """A stuck phrase gets an offer; a plan shows one step."""
        where = ("--date", self.today, "--question-key", "pain_tolerate")
        out = self.micro("evaluate", *where, "--text-file", self.say("I'm stuck"))
        self.assertEqual(out["trigger"], "verbal_cue")
        out = self.micro("evaluate", *where, "--text-file", self.say("All good here"))
        self.assertIsNone(out["trigger"])
        limits = self.config["micro_sequence"]
        names = ["open the form", "type my name", "save the file"]
        small = [{"action": name, "minutes": 2} for name in names]
        out = self.micro("plan", "--goal", "form", "--steps-file",
                         self.say(json.dumps(small)), "--confirmed", "yes")
        self.assertIn(names[0], json.dumps(out))
        self.assertNotIn(names[1], json.dumps(out))
        big = [{**small[0], "minutes": limits["max_step_minutes"] + 1}, *small[1:]]
        self.assertIn("Fix:", self.micro(
            "plan", "--goal", "form", "--steps-file", self.say(json.dumps(big)),
            "--confirmed", "yes", code=1))


if __name__ == "__main__":
    unittest.main()
