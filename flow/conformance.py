#!/usr/bin/env python3
"""NAME
  flow/conformance.py: check one day's session against the question registry.

PURPOSE
  What this is: a read-only check over one date's answers file and
  .reply-obligations/receipts.json.
  Why it exists: a session can look finished while a registry question has no
  logged answer and no deliberate skip.
  Benefits: one command reports the questions asked in receipt order, the
  registry order, the answers filed, and the missing keys. A deliberate --skip
  passes as skipped, and only an unanswered question with no skip fails.

USAGE
  python3 flow/conformance.py [--answers-dir DIR] [--date YYYY-MM-DD]
  Every run prints one JSON object. Exit 0 only when no registry key is missing.
  A missing answers file means every key is missing. A missing receipts file
  means asked is empty.

RECOMMENDED NEXT STEP
  Run: python3 flow/conformance.py --answers-dir DIR --date YYYY-MM-DD
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date as Date
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import reply_obligations as ro  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402


class ConformanceError(store.StoreError):
    """Fail-closed error naming what failed, why, and the one fix."""


def _valid_date(text):
    try:
        if Date.fromisoformat(text).isoformat() == text:
            return text
    except (TypeError, ValueError):
        pass
    raise ConformanceError(
        f"invalid date {text!r}.",
        "a date that does not exist cannot match a session log.",
        "pass a real date as YYYY-MM-DD.",
    )


def _registry_keys_and_ids():
    registry = loader.load_registry()
    keys = []
    ids = {}
    for phase in registry.phases:
        for question in phase.questions:
            keys.append(question.key)
            ids[question.key] = question.id
    return keys, ids


def _read_receipts(folder):
    path = folder / ro.STATE_DIR_NAME / "receipts.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConformanceError(
            f"cannot read receipts file {path} (error: {exc}).",
            "the session check reads turn and commit receipts to list asked questions.",
            "repair or remove the damaged receipts file and rerun reconcile.",
        )
    if not isinstance(data, dict):
        raise ConformanceError(
            f"receipts file {path} is not a JSON object of records.",
            "receipts map receipt ids to records.",
            "repair or remove the damaged receipts file and rerun reconcile.",
        )
    return data


def _asked_from_receipts(receipts, date, registry_ids):
    ordered = []
    for index, receipt in enumerate(receipts.values()):
        if not isinstance(receipt, dict) or receipt.get("date") != date:
            continue
        kind = receipt.get("receipt_kind")
        if kind is None:
            if "response" not in receipt:
                continue
        elif kind not in ("turn", "commit"):
            continue
        try:
            sequence = int(receipt.get("sequence") or 0)
        except (TypeError, ValueError):
            sequence = 0
        ordered.append((sequence, index, receipt))
    ordered.sort(key=lambda item: (item[0], item[1]))
    asked = []
    seen = set()
    for _sequence, _index, receipt in ordered:
        response = receipt.get("response")
        if not isinstance(response, dict):
            continue
        envelope = response.get("turn_envelope")
        if not isinstance(envelope, dict):
            continue
        action = envelope.get("next_action")
        if not isinstance(action, dict):
            continue
        if action.get("type") not in ("ask", "log"):
            continue
        key = action.get("key")
        if not isinstance(key, str) or not key or key in seen:
            continue
        seen.add(key)
        qid = action.get("id")
        asked.append({
            "id": qid if isinstance(qid, str) and qid else registry_ids.get(key),
            "key": key,
        })
    return asked


def _filed_from_answers(folder, date, registry_ids):
    path = folder / f"answers-{date}.md"
    if not path.exists():
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ConformanceError(
            f"cannot read answers file {path} (error: {exc}).",
            "the session check reads answers-file blocks to list filed answers.",
            "check the answers file and its permissions, then rerun.",
        )
    entries = {}
    for block in ro.parse_answer_blocks(text):
        kind = block.get("kind")
        if kind not in ("log", "skip"):
            continue
        key = block.get("key")
        if not isinstance(key, str) or not key:
            continue
        status = "logged" if kind == "log" else "skipped"
        qid = block.get("question_id") or registry_ids.get(key)
        if key in entries:
            if status == "logged" or entries[key]["status"] != "logged":
                entries[key]["status"] = status
        else:
            entries[key] = {"id": qid, "key": key, "status": status}
    return list(entries.values())


def _day_off_status(folder, date):
    """Return the day-off status on a season day off, or None."""
    if not (HERE / "flow/unschedule.py").exists():
        return None
    try:
        import unschedule
        return unschedule.day_off_status(folder, date)
    except (Exception, SystemExit):
        return None


def check_day(answers_dir, date):
    """Return the conformance report for one date in one answers folder."""
    date = _valid_date(date)
    folder = Path(answers_dir).expanduser()
    registry_order, registry_ids = _registry_keys_and_ids()
    receipts = _read_receipts(folder)
    asked = _asked_from_receipts(receipts, date, registry_ids)
    filed = _filed_from_answers(folder, date, registry_ids)
    filed_keys = {entry["key"] for entry in filed}
    day_off = _day_off_status(folder, date) is not None
    if day_off:
        missing = []
        ok = True
        next_step = (
            f"Today is the day off for {date}; no question is missing."
        )
    else:
        missing = [key for key in registry_order if key not in filed_keys]
        ok = not missing
        if ok:
            next_step = (
                f"Nothing is missing for {date}; every registry question has an "
                "answer or a skip."
            )
        else:
            next_step = (
                f"Run python3 flow_runner.py --date {date} --next to continue the day."
            )
    return {
        "ok": ok,
        "command": "conformance",
        "date": date,
        "day_off": day_off,
        "asked": asked,
        "registry_order": registry_order,
        "filed": filed,
        "missing": missing,
        "next_step": next_step,
    }


def main(argv=None) -> int:
    """Run the check and print its JSON report."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers-dir", help="answers folder (default: configured)")
    parser.add_argument(
        "--date", help="session date as YYYY-MM-DD (default: today in configured timezone)")
    args = parser.parse_args(argv)
    try:
        folder = ro.resolve_answers_dir(args.answers_dir)
        date = args.date or datetime.now(
            ZoneInfo(loader.load_config().timezone)
        ).date().isoformat()
        report = check_day(folder, date)
    except (store.StoreError, loader.SsotError, ro.ObligationError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if not report["ok"]:
        missing = ", ".join(report["missing"])
        print(
            f"REFUSED: no answer and no skip for {missing}. "
            "Why: a deliberate skip passes, and a registry question with no "
            "logged answer and no skip does not. "
            f"Fix: python3 flow_runner.py --date {report['date']} --next",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
