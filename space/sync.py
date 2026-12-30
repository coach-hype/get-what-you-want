#!/usr/bin/env python3
"""What this is: the link between your space page and your answers file.
Why it exists: the answers file is the only record; the page may only show it and hand typed answers to the runner.
How to use it: python3 space/sync.py data | add | file | offer   (--help for each).
Next step: run `python3 space/sync.py offer`.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import private_files  # noqa: E402

OFFER = ("Would you like a space for this? One page with today's questions, your progress and your own "
         "words, next to a thread just for this. Your answers would be stored on {where}. Yes, no, or later.")
HEADER_RE = re.compile(r"^(?:###|####) .*$", re.M)


def runner(answers_dir=None):
    """Import flow_runner for its questions, settings and readers."""
    if answers_dir:
        os.environ["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(answers_dir)
    sys.path.insert(0, str(ROOT))
    import flow_runner
    return flow_runner


def space_dir(fr) -> Path:
    path = fr.ANSWERS_DIR / "space"
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def write_json(path: Path, value) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False))
    tmp.replace(path)


def spoken(value) -> str:
    return value.get("spoken", "") if isinstance(value, dict) else str(value or "")


def bodies(fr, date: str) -> dict:
    """{key: text} of the latest full answer block for each question."""
    text = fr.read_answers(date)
    heads = list(HEADER_RE.finditer(text))
    out = {}
    for i, head in enumerate(heads):
        match = fr.LOGGED_RE.match(head.group(0))
        if match:
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            out[match.group(2)] = text[head.end():end].strip()
    return out


def day(fr, date: str) -> dict:
    logged, full = fr.logged(date), bodies(fr, date)
    answers = {k: {"text": "" if v["skipped"] else full.get(k, ""), "skipped": v["skipped"], "at": v["actual_at"]}
               for k, v in logged.items()}
    parts = {k: v for k, v in fr.partials(date).items() if k not in logged}
    return {"date": date, "answers": answers, "partials": parts}


def followups(fr) -> list:
    run = subprocess.run([sys.executable, str(ROOT / "flow" / "commitment_ledger.py"),
                          "--answers-dir", str(fr.ANSWERS_DIR), "list"], capture_output=True, text=True)
    try:
        items = json.loads(run.stdout).get("items", [])
    except (json.JSONDecodeError, AttributeError):
        return []
    return [{"text": i.get("text") or i.get("title") or "", "status": i.get("status") or i.get("state") or "open",
             "date": i.get("date") or "", "lane": i.get("lane") or "do-now",
             "note": i.get("park_reason") or i.get("due_at") or ""} for i in items]


def personal(fr) -> dict:
    """The person's own layer, written by their assistant. Unknown or malformed parts are dropped."""
    raw = read_json(space_dir(fr) / "personal.json", {})
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    greeting = raw.get("greeting")
    if isinstance(greeting, dict) and greeting.get("text"):
        out["greeting"] = greeting
    out["extras"] = [e for e in raw.get("extras") or [] if isinstance(e, dict) and e.get("title") and e.get("text")]
    notice = raw.get("notice")
    if isinstance(notice, dict) and notice.get("text") and notice.get("evidence"):
        out["notice"] = notice
    return out


def build(fr) -> dict:
    """Everything the page shows. Read only."""
    today = fr.now_local().date().isoformat()
    dates = sorted(p.stem[len("answers-"):] for p in fr.ANSWERS_DIR.glob("answers-*.md"))
    dates = sorted({d for d in dates if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d)} | {today})
    questions = [{"id": q["id"], "key": q["key"], "phase": phase, "phase_label": label,
                  "text": spoken(q["question"]),
                  "slots": [{"name": s["name"], "label": spoken(s["label"]), "min": s["min"], "max": s["max"]}
                            for s in q.get("slots") or []]}
                 for phase, label, q in fr.ALL]
    config = fr.CONFIG
    space = config.get("space") or {}
    launch = config.get("launch") or {}
    return {
        "today": today,
        "name": (config.get("person") or {}).get("name", ""),
        "due_key": fr.due_key(today),
        "held": fr.crisis.held(fr.ANSWERS_DIR, today),
        "crisis": {"phrases": list(fr.CONFIG["playbook"]["crisis_phrases"]),
                   "say": fr.crisis.help_text(), "contacts": fr.CONFIG["crisis"]["contacts"]},
        "thread": {"name": space.get("thread_name") or "Get What You Want", "url": space.get("thread_url") or ""},
        "repo_url": launch.get("repo_url", ""),
        "credit": {
            "article_title": launch.get("article_title", ""),
            "letter_url": launch.get("letter_url", ""),
            "x_post_url": launch.get("x_post_url", ""),
            "breakdown_url": launch.get("breakdown_url", ""),
        },
        "evidence": launch.get("evidence") or [],
        "checkin_times": (config.get("schedule") or {}).get("daytime_check_ins") or [],
        "questions": questions,
        "days": [day(fr, d) for d in dates],
        "followups": followups(fr),
        "personal": personal(fr),
        "inbox": [e for e in read_json(space_dir(fr) / "inbox.json", []) if e["status"] != "filed"],
    }


def export(fr, folder: Path) -> list:
    """One file per database document, for a hosted page: space/meta and days/<date>."""
    everything = build(fr)
    days = everything.pop("days")
    everything.pop("inbox")
    docs = [("space/meta", everything)] + [("days/" + d["date"], d) for d in days]
    out = []
    for doc, value in docs:
        path = folder / (doc + ".json")
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, value)
        out.append({"doc": doc, "file": str(path)})
    return out


def add(fr, date: str, key: str, text: str, slot: str | None = None, entry_id: str | None = None) -> dict:
    """Put a typed answer in the inbox, word for word. Adding the same id twice does nothing."""
    dt.date.fromisoformat(date)
    if not text.strip():
        raise ValueError("empty answer")
    if key not in fr.KEY_BY_KEY:
        raise ValueError(f"unknown question {key}")
    path = space_dir(fr) / "inbox.json"
    inbox = read_json(path, [])
    entry_id = entry_id or uuid.uuid4().hex
    for old in inbox:
        if old["id"] == entry_id:
            return old
    entry = {"id": entry_id, "date": date, "key": key, "slot": slot, "text": text,
             "at": fr.now_local().isoformat(timespec="seconds"), "status": "waiting"}
    if fr.crisis.has_phrase(text):
        # Help is on the entry itself, whatever the runner says about the order.
        entry["say"] = fr.crisis.help_text()
        fr.crisis.hold(fr.ANSWERS_DIR, date)
    write_json(path, inbox + [entry])
    private_files.lock(fr.ANSWERS_DIR)
    return entry


def run_runner(fr, date: str, args: list) -> tuple[bool, str]:
    run = subprocess.run([sys.executable, str(ROOT / "flow_runner.py"), "--date", date, *args],
                         capture_output=True, text=True)
    return run.returncode == 0, (run.stdout + run.stderr).strip()


def file_one(fr, entry: dict) -> None:
    """Hand one waiting answer to the runner. The runner decides; the page never writes the record."""
    date, key, slot, text = entry["date"], entry["key"], entry["slot"], entry["text"].strip()
    before = fr.logged(date).get(key)
    if before and not before["skipped"]:
        same = bodies(fr, date).get(key) == text
        entry.update(status="filed" if same else "refused",
                     reason="" if same else "This question already has an answer. Tell your assistant to change it.")
        return
    late = ["--late"] if before else []
    with tempfile.TemporaryDirectory() as tmp:
        answer = Path(tmp) / "answer.txt"
        answer.write_text(text)
        mode = ["--partial", key, "--slot", slot] if slot else ["--log", key]
        done = slot and text in fr.partials(date).get(key, {}).get(slot, [])
        ok, out = (True, "") if done else run_runner(
            fr, date, [*mode, "--answer-file", str(answer), "--actual-at", entry["at"], *late])
    if ok and slot and fr.slot_progress(date, fr.KEY_BY_KEY[key])["complete"]:
        ok, out = run_runner(fr, date, ["--log", key, "--actual-at", entry["at"], *late])
    if ok:
        try:
            receipt = json.loads(out)
        except json.JSONDecodeError:
            receipt = {}
        entry.update(status="filed", receipt=receipt.get("file_sha256", ""), reason="")
    else:
        entry.update(status="refused", reason=out[:600])


def file_inbox(fr) -> list:
    path = space_dir(fr) / "inbox.json"
    inbox = read_json(path, [])
    touched = []
    for entry in inbox:
        if entry["status"] == "waiting":
            file_one(fr, entry)
            touched.append(entry)
            write_json(path, inbox)
            private_files.lock(fr.ANSWERS_DIR)
    return touched


def offer(fr, answer: str | None, where: str) -> dict:
    """Ask about a space once. The reply is saved so nobody is asked again."""
    path = space_dir(fr) / "offer.json"
    saved = read_json(path, None)
    if answer:
        saved = {"answer": answer, "at": fr.now_local().isoformat(timespec="seconds")}
        write_json(path, saved)
        private_files.lock(fr.ANSWERS_DIR)
    if saved:
        return {"ask": None, "answer": saved["answer"]}
    return {"ask": OFFER.format(where=where), "answer": None}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--answers-dir")
    sub = ap.add_subparsers(dest="command", required=True)
    data = sub.add_parser("data", help="print everything the page shows, as JSON")
    data.add_argument("--out")
    out = sub.add_parser("export", help="write one file per database document for a hosted page")
    out.add_argument("--dir", required=True)
    put = sub.add_parser("add", help="put one typed answer in the inbox")
    put.add_argument("--date", required=True)
    put.add_argument("--key", required=True)
    put.add_argument("--slot")
    put.add_argument("--id")
    put.add_argument("--answer-file", required=True)
    sub.add_parser("file", help="file every waiting answer with the runner")
    ask = sub.add_parser("offer", help="ask once whether the person wants a space")
    ask.add_argument("--answer", choices=["yes", "no", "later"])
    ask.add_argument("--where", default="this computer")
    args = ap.parse_args()
    fr = runner(args.answers_dir)
    try:
        if args.command == "data":
            result = build(fr)
            if args.out:
                Path(args.out).write_text(json.dumps(result, ensure_ascii=False))
                result = {"ok": True, "out": args.out}
        elif args.command == "export":
            result = export(fr, Path(args.dir))
        elif args.command == "add":
            result = add(fr, args.date, args.key, Path(args.answer_file).read_text(), args.slot, args.id)
        elif args.command == "file":
            result = file_inbox(fr)
        else:
            result = offer(fr, args.answer, args.where)
    except ValueError as err:
        sys.exit(f"REFUSED: {err}")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
