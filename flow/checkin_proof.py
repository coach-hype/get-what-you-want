#!/usr/bin/env python3
"""Check-in proof: did it run, did it arrive, was it answered.

What this is: one row for each timed check-in of a day, with three separate facts.
Why it exists: a job that runs is not a message that arrives. For days the
scheduled jobs failed and nothing showed it.
Benefits: you can see which part broke, and nothing new is stored. The answers
file already holds "ran" and "answered"; the reply records hold "arrived".
How to use:
  python3 flow_runner.py --date DATE --proof
  python3 flow_runner.py --date DATE --arrived KEY --channel text --message-id ID
An answer counts as arrival, because the person must have received the question.
Without an answer or a message id, arrival stays unproven.
Next step: run --proof after the last check-in of the day.
"""
import due
import playback_confirmation as pc
import voice_adapter as va


def check_in_turns(store, date, key):
    """Recorded replies in which a check-in asked this question, oldest first."""
    store.recover_unrecorded(date)
    with store._locked():
        turns = store._read_map("obligations.json").values()
    found = [item for item in turns
             if item.get("date") == date and item.get("mode") == "nudge"
             and item["reply_kind"] != "refusal"
             and item["reply"]["turn_envelope"]["next_action"].get("key") == key]
    return sorted(found, key=pc.recorded_order)


def confirm(store, date, key, channel, message_id):
    """Save proof that the check-in for this question reached the person."""
    if pc.is_voice(channel):
        raise pc.ConfirmationError(
            "voice cannot be confirmed from the command line.",
            "voice is confirmed only by a live playback_finished event.",
            "pass playback events to TurnDelivery.handle_event().")
    turns = check_in_turns(store, date, key)
    if not turns:
        raise pc.ConfirmationError(
            f"no check-in asked {key} on {date}.",
            "only a check-in that ran can arrive.",
            f"run python3 flow_runner.py --date {date} --proof and use a key that ran.")
    text = pc.reply_text(turns[-1]["reply"])
    return pc.ConfirmationLedger(store).confirm(
        turns[-1]["obligation_id"], channel=channel, evidence_id=message_id,
        text_sha256=va.sha256_text(text))


def report(store, phases, schedule, date, now, asked, answered):
    """Rows for the check-ins whose time has come. `asked` maps key to time."""
    times = dict(schedule["daytime_by_key"])
    night = next(p for p in phases if p["phase"] == due.NIGHT)
    times[night["questions"][0]["key"]] = schedule["night_before"]
    today = now.date().isoformat()
    clock = now.strftime("%H:%M")
    ledger = pc.ConfirmationLedger(store)
    rows = []
    for key, time in sorted(times.items(), key=lambda item: item[1]):
        if date > today or (date == today and time > clock):
            continue
        proof = next((entry["confirmation"] for item in check_in_turns(store, date, key)
                      if (entry := ledger.entry(item["obligation_id"])) and entry["confirmation"]),
                     None)
        arrived = "answered" if key in answered else proof and proof["channel"]
        problem = None
        if key not in asked and key not in answered:
            problem = "did_not_run"
        elif not arrived:
            problem = "arrival_unproven"
        rows.append({"key": key, "time": time, "ran": asked.get(key),
                     "arrived": arrived, "answered": key in answered, "problem": problem})
    return rows


__all__ = ["check_in_turns", "confirm", "report"]
