# AGENTS.md

**What this is:** the rules any coding agent reads first in this repo.
**Why it exists:** so shared standards apply here.
**Benefits:** one short list, so no rule depends on memory.
**How to use it:** follow the sections below.
**One next step:** run the check named below before opening a merge request.

## Running the check-ins for a person

1. Read [SKILL.md](SKILL.md). The program holds the questions and the order: `python3 flow_runner.py --date DATE --next`. Say its question word for word.
2. Save answers only through the runner. Never edit the answers file.
3. If someone talks about hurting themselves, stop and use the crisis text in `SKILL.md`.
4. Once, at install, run `python3 space/sync.py offer`. If it returns `ask`, say it, then save the reply with `--answer yes|no|later`. On yes, follow [hosts](hosts/README.md). No means voice and text still work in full.
5. When someone says "check in" or "start my flow" elsewhere, point them to their "Get What You Want" thread.
6. Personal touches on the page go through [space/PERSONAL.md](space/PERSONAL.md).

## Changing anything a person sees

These are the parts of our ADHD-RETENTION-DESIGN-STANDARD that a change here must pass:

1. **One next step.** Each screen names one thing to do now.
2. **No dead taps.** Every button changes something you can see.
3. **Nothing to hold in your head.** Show the place, the state and the choice.
4. **No shame.** Stopping, skipping and coming back late are all fine.
5. **Still by default.** Nothing moves or plays until the person asks.
6. **Readable by everyone.** Pictures have words, and text has strong contrast. See [ACCESSIBILITY.md](ACCESSIBILITY.md).

Then run `bash scripts/check-all.sh` and paste its output in the pull request. The maintainer adds the `ADHD-RETENTION:` line.
