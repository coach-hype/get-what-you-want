#!/usr/bin/env python3
"""Watch one short check-in, start to finish. Made-up answers, real program.

What this is: a demo that runs the real commands and prints what they say.
Why it exists: seeing it work beats reading about it.
Benefits: it takes seconds, and its folder is deleted when it ends.
How to use it: python3 examples/demo.py
  Before setup it plays the recording kept in README.md, and says so.
One next step: open docs/1-tutorials/first-check-in.md and do it yourself.
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DAY = "2027-01-01"


def recording():
    """Print the last real run, which README.md keeps and a test compares."""
    page = (ROOT / "README.md").read_text("utf-8")
    print(page.split("<summary><b>Read the chat in that picture</b></summary>", 1)[1]
          .split("```text\n", 1)[1].split("\n```", 1)[0])
    print("\nThis is a recording. To run it live: python3 scripts/setup.py",
          file=sys.stderr)


def run(folder, script, *args, words=None):
    """Run one real command in a new process and return the JSON it prints."""
    if words is not None:
        said = Path(folder, "said.txt")
        said.write_text(words, "utf-8")
        args += ("--answer-file", str(said))
    env = dict(os.environ, GET_WHAT_YOU_WANT_ANSWERS_DIR=folder,
               GET_WHAT_YOU_WANT_CONFIG=str(loader.ssot_paths()[loader.CONFIG_FILE]))
    done = subprocess.run([sys.executable, str(ROOT / script), *args],
                          env=env, capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def show(who, text):
    """Print one turn, wrapped so it fits a phone."""
    first, *rest = textwrap.wrap(text, 64)
    print(f"{who:>9} | {first}")
    for line in rest:
        print(f"{'':>9} | {line}")


def main():
    with tempfile.TemporaryDirectory() as folder:
        def ask(*args, words=None):
            return run(folder, "flow_runner.py", "--date", DAY, *args, words=words)

        # 1. The program picks the question. The assistant only says it.
        turn = ask("--next")
        show("GeeViz", turn["next_question"])

        # 2. The answer is saved word for word. No receipt, no "saved".
        words = "A kitchen I can't cook in.\nACTION: Clear one shelf"
        show("You", words.replace("\n", " "))
        saved = ask("--log", turn["next_key"], words=words)
        show("program", f"{saved['turn_envelope']['acknowledgement']['message']} "
                        f"Receipt {saved['answer_sha256'][:8]}.")

        # 3. A question with several parts stays open until each part is in.
        turn = saved["next_in_phase"]
        show("GeeViz", turn["next_question"])
        show("You", "I'm always tired.")
        ask("--partial", turn["next_key"], "--slot", "complaints", words="I'm always tired.")

        # 4. Every run is a new process, so nothing here is remembered. It is read.
        print("\n  -- the chat is lost. A new assistant opens the folder. --\n")
        turn = ask("--next")
        show("program", f"Still on {turn['next_id']}. Missing: "
                        + "; ".join(turn["slot_progress"]["remaining"]))

        # 5. What you said you would do is on a list, not in the chat.
        for item in run(folder, "flow/commitment_ledger.py", "list")["items"]:
            show("your list", f"[ ] {item['text']} ({item['state']})")


if __name__ == "__main__":
    try:
        if "--recorded" in sys.argv[1:]:
            raise SystemExit
        from ssot import loader
    except SystemExit:
        recording()
    else:
        main()
