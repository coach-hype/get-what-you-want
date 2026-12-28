"""COA-1427: a clear task gets a type, an unclear one gets a choice."""
import unittest

from common import Case


class Types(Case):
    """The task type suggestion through its command."""

    def test_suggest(self):
        """Each type is found by one of its own keywords; no match asks."""
        rules = self.config["task_types"]
        all_words = [w for kind in rules["types"] for w in kind["keywords"]]
        for kind in rules["types"]:
            word = next(w for w in kind["keywords"] if all_words.count(w) == 1)
            out = self.tool("task_types.py", "--answers-dir", self.answers,
                            "suggest", "--text", word)
            self.assertIn(kind["id"], (out["type"], (out["type"] or {}).get("id")
                                       if isinstance(out["type"], dict) else None))
        out = self.tool("task_types.py", "--answers-dir", self.answers,
                        "suggest", "--text", "zzz qqq")
        self.assertIsNone(out["type"])
        self.assertEqual(out["say"], rules["choice_prompt"])


if __name__ == "__main__":
    unittest.main()
