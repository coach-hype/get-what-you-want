# The ticket runner

**What this is:** one command that builds each open ticket with an AI worker, checks it, merges it, and goes on to the next.
**Why it exists:** nobody should have to watch, decide or remember anything between tickets.
**Benefits:** it is safe to stop and safe to start twice, and every step leaves a record.
**How to use it:** run `bin/run-all-tickets`, then walk away. Use `--status` to look in.
**One next step:** run `bin/run-all-tickets --status`.

## Attribution

This repository adapts Dan Koe's "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda's [breakdown](https://www.instagram.com/share/BAgcXOvWs7).

## What happens to each ticket

1. It gets its own git worktree, made from the newest main.
2. The worker gets `prompt.md` with the ticket's packet from `packets/`.
3. The full test suite, the cold-boot check, the privacy gate and the ticket's own checks run.
4. A failure goes back to the worker with its text, up to `worker.max_attempts`. Then the run stops and prints the step, the reason and the command to carry on.
5. A pass is committed and merged through a GitLab merge request. The public mirror gets it through a GitHub pull request.
6. The worktree is removed and a receipt is written.

After the last ticket, everything is checked once more on main, and one report is written.

## What lives where

| Path | What it is |
|---|---|
| `settings.json` | Every value: order, model, limits, paths, checks |
| `packets/` | Exact steps for each ticket |
| `checks/` | Checks written apart from the workers, which they may not change |
| `prompt.md` | The rules every worker gets |
| `engine.py` | The runner. It holds no ticket facts |
| `owner_config.py` | Keeps a private `config.json` in step with new settings |
| `paths.state_dir` | Outside git: progress, log, receipts, private inputs, the end report |

The tickets in `packets/` that are already merged are a record. The copies of files they once put in place were removed, so each live file is the only copy.

The runner never writes to Linear and never posts anything. What is left for a person is in the receipts and in the end report.
