#!/usr/bin/env python3
"""Due: which check-in fits the time of day.

What this is: one rule that turns the schedule, the clock and what is already
answered into the question that is due now.
Why it exists: an unfinished morning used to block every later check-in.
Benefits: each check-in gets its turn, a missed one closes with no debt, and
nothing extra is stored.
How to use:
  due.open_keys(PHASES, SCHEDULE, done, now)   # first is due; [] is a quiet time
The rule: the morning is open until the first daytime check-in. A daytime
question is open until the next slot starts. The night plan and the evening
stay open until midnight, after a daytime question that starts with them.
Next step: run python3 flow_runner.py --due
"""

MORNING, DAYTIME = "morning_excavation", "daytime"
NIGHT, EVENING = "night_before", "evening_synthesis"


def open_keys(phases, schedule, done, now):
    """First unanswered question of each open slot, in the order to ask them."""
    clock = now.strftime("%H:%M")
    questions = {phase["phase"]: [q["key"] for q in phase["questions"]] for phase in phases}
    later = sorted([(schedule["night_before"], NIGHT),
                    (schedule["evening_synthesis_after"], EVENING)])
    later = [(start, phase) for start, phase in later if start <= clock]
    slots = []
    reached = [(start, key) for key, start in schedule["daytime_by_key"].items()
               if start <= clock]
    if reached:
        start, key = max(reached)
        if not any(opened > start for opened, _phase in later):
            slots.append([key])
    elif not later:
        morning = schedule["morning_excavation"]
        if morning == "first_thing" or morning <= clock:
            slots.append(questions[MORNING])
    slots += [questions[phase] for _start, phase in later]
    waiting = [[key for key in slot if key not in done] for slot in slots]
    return [slot[0] for slot in waiting if slot]
