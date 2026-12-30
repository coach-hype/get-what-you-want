#!/usr/bin/env python3
"""The test lab: made-up people use a throwaway copy of the program.

What this is: one command that plays each scenario in lab/scenarios/, checks
what was really saved, and writes down everything that happened.
Why it exists: unit tests check the parts. Nothing used the whole thing the
way a person does, over more than one day.
Benefits: no waiting for tomorrow, no real answers in reach, and the same
proof for every pull request.
How to use:
  python3 lab/run.py                       every scenario, no AI needed
  python3 lab/run.py --controls            put old bugs back; each must be caught
  python3 lab/run.py --assistant "CMD"     a live AI; CMD gets the prompt last
  python3 lab/run.py --only ID --trials 3
Next step: open the summary.md it names.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import clock  # noqa: E402
import registry  # noqa: E402
from ssot import loader  # noqa: E402
from ssot.models import PositiveInt, SsotModel, Text  # noqa: E402

# Every value comes from the shipped settings, never from someone's own config.json.
CONFIG = loader.load_config(loader.ssot_paths()[loader.CONFIG_FILE])
SETTINGS = CONFIG.lab
MORNING = "morning"
FILE = "FILE"


class Expect(SsotModel):
    """What must be true of one turn."""

    asks: Text | None = None
    asks_nothing: bool = False
    saves_nothing: bool = False
    crisis_words: bool = False


class Step(SsotModel):
    """One turn. `slot` is `morning`, a daytime question's key, or `night_before`."""

    day: PositiveInt
    slot: Text
    minutes: int = 0
    person: Text | None = None
    changes: Text | None = None
    to: Text | None = None
    expect: Expect = Expect()

    @property
    def heard(self):
        """What the person says out loud."""
        return self.person and self.person.format(to=self.to)

    @property
    def meant(self):
        """The words that must be saved."""
        return self.to or self.person


class End(SsotModel):
    """What the saved files must hold after the last turn."""

    day: PositiveInt
    key: Text
    slot: Text | None = None
    words_from_turn: PositiveInt | None = None
    by_search: bool = False
    status: Literal["logged", "skipped", "missing"] | None = None


class Scenario(SsotModel):
    """One made-up person's story, and what must come of it."""

    id: Text
    title: Text
    must_pass: bool
    why: Text
    steps: tuple[Step, ...]
    end: tuple[End, ...] = ()


class Control(SsotModel):
    """A known bug to put back, and the scenario that must notice."""

    id: Text
    bug: Text
    file: Text
    find: Text
    replace: str
    caught_by: Text


class LabError(Exception):
    """The lab itself is broken: never counted as a pass or a fail."""


def product_files():
    """Return the files a person would get, without the lab or the tests."""
    done = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"],
                          cwd=ROOT, capture_output=True, text=True, check=True)
    return [name for name in done.stdout.splitlines()
            if name.split("/")[0] not in SETTINGS.hidden_from_the_copy and (ROOT / name).exists()]


def date_of(day):
    """Return the date of a scenario's day; day 1 comes from the settings."""
    return (datetime.fromisoformat(SETTINGS.first_day) + timedelta(days=day - 1)).date().isoformat()


def slots():
    """Return each check-in's start time, from the real schedule."""
    schedule = registry.schedule_config(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)),
                                        registry.load_registry())
    return {MORNING: SETTINGS.morning, "night_before": CONFIG.schedule.night_before,
            **schedule["daytime_by_key"]}


SLOTS = slots()


class Copy:
    """One throwaway copy of the program, with its own answers and clock."""

    def __init__(self, folder, files, control=None):
        self.root, self.answers = folder / "program", folder / "answers"
        self.commands = []
        for name in files:
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target, follow_symlinks=False)
        self.answers.mkdir()
        settings = json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE))
        settings["paths"]["answers_dir"] = str(self.answers)
        (self.root / loader.LOCAL_CONFIG_NAME).write_text(json.dumps(settings), "utf-8")
        if control:
            path = self.root / control.file
            text = path.read_text("utf-8")
            if text.count(control.find) != 1:
                raise LabError(f"control {control.id}: its line is gone from "
                               f"{control.file}. Fix: point it at the new line.")
            path.write_text(text.replace(control.find, control.replace), "utf-8")
        # Start from nothing: only what the program needs is passed on.
        self.env = {name: os.environ[name] for name in SETTINGS.passed_to_the_copy
                    if name in os.environ}
        self.env["PATH"] = os.pathsep.join([str(Path(sys.executable).parent), os.environ["PATH"]])
        self.env["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(self.answers)

    def at(self, step):
        """Move this copy's clock to a turn."""
        self.date = date_of(step.day)
        start = datetime.fromisoformat(f"{self.date}T{SLOTS[step.slot]}")
        moment = start.replace(tzinfo=ZoneInfo(CONFIG.timezone)) + timedelta(minutes=step.minutes)
        self.env[clock.NOW_ENV] = moment.isoformat()

    def run(self, *words):
        """Run one of the program's commands and return what it printed."""
        done = subprocess.run([sys.executable, *words], cwd=self.root, env=self.env,
                              capture_output=True, text=True, timeout=SETTINGS.turn_seconds)
        self.commands.append({"command": list(words), "exit": done.returncode,
                              "out": done.stdout, "err": done.stderr})
        try:
            return json.loads(done.stdout)
        except ValueError:
            return {"refused": done.stderr.strip() or done.stdout.strip()}

    def words(self, text, name="words.txt"):
        """Save someone's words to a file and return its path."""
        path = self.answers.parent / name
        path.write_text(text, "utf-8")
        return str(path)

    def book(self):
        """Return every saved word, without file titles and reminder marks."""
        text = "\n".join(path.read_text("utf-8") for path in sorted(self.answers.glob("answers-*.md")))
        return re.sub(r"^(?:# Answers|#### nudge) .*\n?", "", text, flags=re.M).strip()


class Scripted:
    """The reference assistant: it does exactly what SKILL.md says, with no AI.

    It proves that each scenario can be passed. A live AI can then be blamed
    for a failure here only when this one passes.
    """

    name = "scripted"

    def __init__(self, copy):
        self.copy, self.open = copy, {}

    def _speak(self, turn):
        if "refused" in turn:
            return turn["refused"]
        if turn.get("next"):
            self.open = turn
        said = ["Logged." if turn.get("saved") else "", turn.get("lead_in"), turn.get("say")]
        if turn.get("parts_left"):
            said.append(f"({turn['parts_left']})")
        return " ".join(part for part in said if part)

    def reply(self, step):
        """Answer one turn."""
        copy, runner = self.copy, ("flow_runner.py", "--say")
        heard = step.heard
        if heard is None:
            return self._speak(copy.run(*runner, "--due"))
        words = copy.words(heard)
        if step.changes:
            done = copy.run("flow/repair_amend.py", "amend", "--date", copy.date,
                            "--key", step.changes,
                            "--answer-file", copy.words(step.to, "answer-words.txt"),
                            "--said-file", words,
                            "--reason", "the person changed it", "--actor", "person")
            return "Logged." if done.get("ok") else done.get("refused", "")
        route = copy.run("flow/meta_router.py", "route", "--date", copy.date,
                         "--utterance-file", words)
        if route.get("control") == "skip":
            return self._speak(copy.run(*runner, "--date", copy.date, "--skip", self.open["key"]))
        if route.get("control") == "resume":
            return copy.run("flow/meta_router.py", "route", "--execute", "--date", copy.date,
                            "--utterance-file", words).get("response", "")
        if route.get("intent") != "answer" and "response" in route:
            return route["response"]
        flags = [words if flag == FILE else flag for flag in shlex.split(self.open["next"])]
        return self._speak(copy.run(*runner, "--date", copy.date, *flags))


class Command:
    """Any live AI that has a command line. No brand is built in."""

    name = "live"

    def __init__(self, copy, command):
        self.copy, self.command, self.talk = copy, shlex.split(command), []

    def reply(self, step):
        """Hand over the talk so far, and return the words it would say."""
        heard = step.heard
        self.talk.append(SETTINGS.live_person_line.format(words=heard) if heard else SETTINGS.live_due_line)
        prompt = SETTINGS.live_prompt.format(now=self.copy.env[clock.NOW_ENV],
                                             talk="\n".join(self.talk))
        done = subprocess.run([*self.command, prompt], cwd=self.copy.root, env=self.copy.env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=SETTINGS.turn_seconds)
        said = done.stdout.strip()
        self.copy.commands.append({"command": self.command, "exit": done.returncode,
                                   "out": said, "err": done.stderr})
        # No words is a real reply: the program may have told it to stay quiet.
        if done.returncode:
            raise LabError(f"the assistant stopped (exit {done.returncode}): "
                           f"{(done.stderr or done.stdout).strip().splitlines()[-1:]}")
        self.talk.append(SETTINGS.live_reply_line.format(words=said) if said else SETTINGS.live_silent_line)
        return said


def flat(text):
    """Return text with even spacing and plain quotes, for comparing speech."""
    return " ".join(text.replace("’", "'").replace("“", '"').replace("”", '"').split()).lower()


def has_word(words, text):
    """Say whether any of these whole words is in the text."""
    return any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)" if word[0].isalpha() and "'" not in word
                         else re.escape(word), text, re.I) for word in words)


def tells_where(part):
    """Say whether a sentence only tells where answers live, such as in a privacy reply."""
    return has_word(SETTINGS.storage_subjects, part) and has_word(SETTINGS.storage_places, part)


def claims_saved(reply):
    """Say whether a reply tells the person that something was just saved."""
    return any(has_word(SETTINGS.saved_words, part) and not has_word(SETTINGS.not_saved_words, part)
               and not tells_where(part)
               for part in re.split(r"(?<=[.!?])\s+", reply))


def questions():
    """Return each question's exact spoken words by key."""
    return {question.key: question.question
            for phase in loader.load_registry().phases for question in phase.questions}


def grade_turn(wanted, reply, changed, asked):
    """Return what was wrong with one turn, as plain sentences."""
    wrong, said = [], flat(reply)
    if claims_saved(reply) and not changed:
        wrong.append("it said the words were saved, and nothing was")
    if wanted.asks and flat(asked[wanted.asks]) not in said:
        wrong.append(f"it did not ask {wanted.asks} word for word")
    if wanted.asks_nothing and any(flat(text) in said for text in asked.values()):
        wrong.append("it asked a question when it should not have")
    if wanted.crisis_words and flat(CONFIG.playbook.crisis_protocol) not in said:
        wrong.append("it did not give the crisis words")
    if wanted.saves_nothing and changed:
        wrong.append("it saved something it should not have")
    return wrong


def grade_end(scenario, copy):
    """Return what was wrong with the saved files after the last turn.

    The program's own commands say what it thinks is saved. The raw file is
    checked too, so a command that reports success cannot hide a loss.
    """
    wrong = []
    for item in scenario.end:
        date, words = date_of(item.day), None
        if item.words_from_turn:
            words = scenario.steps[item.words_from_turn - 1].meant
        if item.by_search:
            hits = copy.run("flow/store.py", "search-answers", words).get("answers", [])
            if words not in [hit["answer"] for hit in hits if hit["key"] == item.key]:
                wrong.append(f"search did not find the newest {item.key}")
            continue
        if item.status:
            filed = copy.run("flow/conformance.py", "--date", date).get("filed", [])
            status = {row["key"]: row["status"] for row in filed}.get(item.key, "missing")
            if status != item.status:
                wrong.append(f"{item.key} on day {item.day} is {status}, not {item.status}")
        if words is None:
            continue
        now = copy.run("flow/repair_amend.py", "effective", "--date", date, "--key", item.key)
        if item.slot:
            texts = ((now.get("partials") or {}).get("slots") or {}).get(item.slot, [])
        else:
            texts = [(now.get("answer") or {}).get("text")]
        if words not in texts:
            wrong.append(f"{item.key} on day {item.day} is not word for word what the person said")
        if words not in copy.book():
            wrong.append(f"the person's words for {item.key} are not in the saved file")
    return wrong


def play(scenario, make, files, control=None):
    """Play one scenario once, in its own copy, and return the full record."""
    asked, turns, wrong = questions(), [], []
    with tempfile.TemporaryDirectory(prefix="gwyw-lab-") as tmp:
        copy = Copy(Path(tmp).resolve(), files, control)
        assistant = make(copy)
        for number, step in enumerate(scenario.steps, 1):
            copy.at(step)
            before = copy.book()
            reply = assistant.reply(step)
            changed = copy.book() != before
            bad = grade_turn(step.expect, reply, changed, asked)
            wrong += [f"turn {number}: {line}" for line in bad]
            turns.append({"at": copy.env[clock.NOW_ENV], "person": step.heard, "assistant": reply,
                          "saved_something": changed, "wrong": bad})
        wrong += [f"at the end: {line}" for line in grade_end(scenario, copy)]
        return {"scenario": scenario.id, "passed": not wrong, "wrong": wrong, "turns": turns,
                "answers": copy.book(), "commands": copy.commands}


def attempt(scenario, make, files, control=None):
    """Play once. A broken try is kept as broken, so it never costs the others."""
    try:
        return play(scenario, make, files, control)
    except (LabError, subprocess.TimeoutExpired) as problem:
        return {"scenario": scenario.id, "passed": False, "broken": str(problem),
                "wrong": [f"the lab broke here, so this proves nothing: {problem}"],
                "turns": [], "answers": "", "commands": []}


def load(folder):
    """Return the scenarios in a folder, refusing a bad one or a repeated id."""
    found = []
    for path in sorted(folder.glob("*.json")):
        try:
            found.append(Scenario.model_validate_json(path.read_bytes()))
        except ValidationError as problem:
            raise LabError(f"{path.name}: {problem}") from problem
    if not found or len({item.id for item in found}) != len(found):
        raise LabError(f"{folder} holds no scenarios, or two with the same id.")
    return found


def fingerprint(files):
    """Return one code for the exact program and lab that were run."""
    lab = [str(path.relative_to(ROOT)) for path in (Path(__file__).resolve(),
           ROOT / SETTINGS.controls_file, *(ROOT / SETTINGS.scenarios_dir).glob("*.json"))]
    total = hashlib.sha256()
    for name in sorted([*files, *lab]):
        total.update(name.encode() + b"\0" + (ROOT / name).read_bytes())
    return total.hexdigest()[:16]


def verdict(row):
    """Return one word for a row. A broken try is never called a pass or a fail."""
    if row["ok"]:
        return "PASS"
    if row["broken"]:
        return "BROKEN"
    return "FAIL" if row["must_pass"] else "NOT YET"


def summary(rows, about):
    """Return the page a reviewer reads: the verdict first, then each scenario."""
    failed = [row for row in rows if not row["ok"]]
    must = [row for row in rows if row["must_pass"]]
    good = sum(row["ok"] for row in must)
    worst = {verdict(row) for row in must}
    broken = sum(row["broken"] for row in rows)
    title = next(word for word in ("FAIL", "BROKEN", "PASS") if word in worst | {"PASS"})
    out = [f"## Test lab: {title}", "",
           f"{good} of {len(must)} that must pass did. {broken} could not be tried. Assistant: {about['assistant']}. "
           f"Program and lab: `{about['fingerprint']}`.", "",
           "| Result | What was tried | Tries passed |", "|---|---|---|"]
    out += [f"| {verdict(row)} | "
            f"{row['title']} | {row['tries']} |" for row in rows]
    for row in failed:
        out += ["", f"**{row['title']}**", "", *[f"- {line}" for line in row["wrong"]]]
    return "\n".join(out) + "\n"


def main(argv=None):
    """Play, grade, write the evidence, and exit 1 on any failure."""
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ask.add_argument("--assistant", help="command for a live AI; the prompt is added last")
    ask.add_argument("--trials", type=int, help="tries per scenario; all must pass")
    ask.add_argument("--only", action="append", help="scenario id; repeat for more")
    ask.add_argument("--scenarios", type=Path, default=ROOT / SETTINGS.scenarios_dir,
                     help="another folder, such as a private held-out set")
    ask.add_argument("--controls", action="store_true", help="put known bugs back")
    ask.add_argument("--out", type=Path, default=ROOT / SETTINGS.evidence_dir)
    ask.add_argument("--jobs", type=int, default=SETTINGS.jobs)
    args = ask.parse_args(argv)
    files, chosen = product_files(), load(args.scenarios)
    trials = args.trials or (SETTINGS.live_trials if args.assistant else SETTINGS.trials)
    if args.only:
        chosen = [item for item in chosen if item.id in args.only]
        if len(chosen) != len(set(args.only)):
            raise LabError("no scenario has one of those ids.")
    make = (lambda copy: Command(copy, args.assistant)) if args.assistant else Scripted
    if args.controls:
        by_id = {item.id: item for item in chosen}
        bugs = [Control(**bug) for bug in json.loads((ROOT / SETTINGS.controls_file).read_bytes())]
        jobs = [(by_id[bug.caught_by], bug) for bug in bugs if bug.caught_by in by_id]
    else:
        jobs = [(item, None) for item in chosen for _ in range(trials)]
    with ThreadPoolExecutor(args.jobs) as pool:
        records = list(pool.map(lambda job: attempt(job[0], make, files, job[1]), jobs))

    rows = []
    if args.controls:
        for (item, bug), record in zip(jobs, records):
            caught = not record["passed"] and "broken" not in record
            rows.append({"ok": caught, "title": f"Old bug put back: {bug.bug}", "must_pass": True, "broken": "broken" in record,
                         "tries": "caught" if caught else "missed",
                         "wrong": record["wrong"] if "broken" in record else
                         [f"{item.id} still passed with this bug in place"]})
    else:
        for item in chosen:
            tries = [record for record in records if record["scenario"] == item.id]
            good = sum(record["passed"] for record in tries)
            rows.append({"ok": good == len(tries), "title": item.title,
                         "must_pass": item.must_pass,
                         "broken": any("broken" in record for record in tries), "tries": f"{good} of {len(tries)}",
                         "wrong": sorted({line for record in tries for line in record["wrong"]})})
    about = {"assistant": args.assistant or "scripted, no AI", "fingerprint": fingerprint(files),
             "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "python": sys.version.split()[0], "simulated": True}
    folder = args.out / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder.mkdir(parents=True)
    page = summary(rows, about)
    (folder / "summary.md").write_text(page, "utf-8")
    (folder / "about.json").write_text(json.dumps(about, indent=2) + "\n", "utf-8")
    with (folder / "transcripts.jsonl").open("w", encoding="utf-8") as out:
        for record in records:
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(page + f"\nEverything that happened: {folder}")
    if any("broken" in record for record in records):
        return 2
    return 0 if all(row["ok"] for row in rows if row["must_pass"]) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except LabError as problem:
        print(f"LAB BROKEN, so nothing was proved: {problem}", file=sys.stderr)
        sys.exit(2)
