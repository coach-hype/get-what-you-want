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

## ADHD retention design standard (owner 2026-12-28)

Oliver 2026-12-28: "These principles must underpin all design for the site." Any change to a screen a person sees follows `~/Documents/Machine-Norms/standards/ADHD-RETENTION-DESIGN-STANDARD.md`. Run `node "$HOME/Documents/Machine-Norms/bin/check-adhd-retention.mjs" .` and put its `ADHD-RETENTION:` proof line in the pull request. That command runs on the owner's machine only. Outside contributors without that folder run `bash scripts/check-all.sh` instead, the public check in [CONTRIBUTING.md](CONTRIBUTING.md), and paste its output in the pull request.
