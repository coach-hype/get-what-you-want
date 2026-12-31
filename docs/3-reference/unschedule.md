# The unschedule

**What this is:** a resettable 90-day season of self-care, fixed commitments, guilt-free play, open work time, and sprints logged after they happen.

**Why it exists:** work booked ahead becomes a debt list. Rest and play go on the calendar first, and the real open time left for work is easier to see and start.

**Benefits:** one onboarding question at a time, open time that passes silently with no missed list, a short break after every sprint, a full day off with zero check-ins, and a fresh season with no debt carried forward.

**How to use it:** run the commands below, one at a time, and follow each `next_step`.

**One next step:** run `python3 flow/unschedule.py onboard`.

## Commands

```bash
python3 flow/unschedule.py onboard
python3 flow/unschedule.py onboard --key KEY --answer-file FILE
python3 flow/unschedule.py onboard --season-file FILE --confirmed yes
python3 flow/unschedule.py show
python3 flow/unschedule.py voids --date YYYY-MM-DD
python3 flow/unschedule.py log-sprint --minutes N --label TEXT [--date YYYY-MM-DD]
python3 flow/unschedule.py reset --confirmed yes [--park LABEL ...]
```

`onboard` asks one question at a time, in order: self-care, fixed commitments, guilt-free play, and the day off. Each answer is saved with the person's words. When all four are answered, write the season as JSON and save it with `--season-file` and `--confirmed yes`. A season is refused when a daily play minimum is not met, when work is booked ahead, or when two blocks overlap.

`show` prints the open season, the current day in the window, and, once the window has passed, offers `reset`. The offer changes nothing by itself.

`voids` prints the open spans for a date, from midnight to midnight, after self-care, fixed commitments, and play are blocked out. Blocks that began the evening before are counted. Spans shorter than the honest-start floor are left out. On the day off the list is empty. Nothing is saved, so unused time passes silently.

`log-sprint` saves a sprint only after it happened. A future date is refused, and minutes below the honest-start floor are refused. A sprint at or above the sprint minimum is quality time; a shorter one is an honest start. The command prints the break line for its tier, the offered break range, and a movement line when the tier calls for movement.

`reset` closes the open season, saves any parked labels under the parked label, clears the onboarding answers, and prints only the wins summary: quality hours and planned play hours, with no missed time listed. A second reset changes nothing.

## Rules in plain words

- Self-care and guilt-free play are scheduled before any work.
- Play has a daily minimum and one full day off each week.
- Play is never cancelled, shortened, or made conditional on work output.
- Future work is never pre-booked. A sprint is logged after it happens.
- A short honest start counts.
- Unworked time expires silently, with no overdue list and no counter.
- The day off pauses the six check-ins. One standby line goes out, and nothing is counted as missed.
- The onboarding questions can run again for a new season. Values live in `ssot/` and are read through `ssot/loader.py`.

## Attribution

<!-- fill {{part:credit-keep}} -->
Inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation. Keep this credit on every copy.
<!-- /fill -->

The unschedule and the idea of guilt-free play come from Neil Fiore, *The Now Habit*.
