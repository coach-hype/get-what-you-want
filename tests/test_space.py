"""What this is: proof that the space files typed answers through the runner, word for word, once."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import re
import threading
import urllib.request
from http.server import HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATE = "2026-12-20"


class SpaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {**os.environ, "GET_WHAT_YOU_WANT_ANSWERS_DIR": self.tmp.name}

    def sync(self, *args):
        run = subprocess.run([sys.executable, str(ROOT / "space" / "sync.py"), *args],
                             capture_output=True, text=True, env=self.env, cwd=ROOT)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def add(self, key, text, *extra):
        path = Path(self.tmp.name) / "in.txt"
        path.write_text(text)
        return self.sync("add", "--date", DATE, "--key", key, "--answer-file", str(path), *extra)

    def day(self):
        return next((d for d in self.sync("data")["days"] if d["date"] == DATE), {"answers": {}})

    def test_single_answer_is_filed_word_for_word_once(self):
        self.add("pain_tolerate", "made up: my kitchen,  I can't cook in it", "--id", "one")
        self.add("pain_tolerate", "made up: my kitchen,  I can't cook in it", "--id", "one")
        filed = self.sync("file")
        self.assertEqual([e["status"] for e in filed], ["filed"])
        self.assertEqual(self.day()["answers"]["pain_tolerate"]["text"],
                         "made up: my kitchen,  I can't cook in it")
        self.assertEqual(self.sync("file"), [])

    def test_out_of_order_is_refused_and_kept(self):
        self.add("pain_behavior", "made up")
        entry = self.sync("file")[0]
        self.assertEqual(entry["status"], "refused")
        self.assertIn("out of order", entry["reason"])
        self.assertEqual(self.day()["answers"], {})

    def test_multi_part_question_closes_when_every_part_is_in(self):
        self.add("pain_tolerate", "made up first")
        for n in range(3):
            self.add("pain_complaints", f"made up complaint {n}", "--slot", "complaints")
        self.add("pain_complaints", "made up unchanged", "--slot", "unchanged")
        self.assertEqual({e["status"] for e in self.sync("file")}, {"filed"})
        self.assertIn("made up unchanged", self.day()["answers"]["pain_complaints"]["text"])

    def test_offer_is_asked_once(self):
        self.assertIn("space for this", self.sync("offer")["ask"])
        self.sync("offer", "--answer", "later")
        self.assertIsNone(self.sync("offer")["ask"])

    def test_malformed_personal_parts_are_dropped(self):
        folder = Path(self.tmp.name) / "space"
        folder.mkdir()
        (folder / "personal.json").write_text(json.dumps(
            {"extras": [{"title": "Lesson", "text": "Bonjour"}, "junk"], "notice": {"text": "no evidence"}}))
        personal = self.sync("data")["personal"]
        self.assertEqual(len(personal["extras"]), 1)
        self.assertNotIn("notice", personal)

    def test_the_page_shows_all_seven_pictures_and_the_local_server_sends_them(self):
        sys.path.insert(0, str(ROOT / "space"))
        self.addCleanup(sys.path.remove, str(ROOT / "space"))
        import serve
        shown = set(re.findall(r"L\d\d-s\d\d", (ROOT / "space" / "page" / "app.js").read_text()))
        self.assertEqual(shown, {p.stem for p in (ROOT / "visual" / "art").glob("*.webp")})
        self.assertEqual(len(shown), 7)
        server = HTTPServer(("127.0.0.1", 0), None)
        server.RequestHandlerClass = serve.handler(None, server.server_port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for name in shown:
            with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/art/{name}.webp") as got:
                self.assertEqual(got.headers["Content-Type"], "image/webp")
                self.assertEqual(got.read(), (ROOT / "visual" / "art" / f"{name}.webp").read_bytes())


if __name__ == "__main__":
    unittest.main()
