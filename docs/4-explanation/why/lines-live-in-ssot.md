# Why spoken words are never typed into code

**What this is:** the reason every spoken line lives in a settings file under `ssot/`.
**Why it exists:** a line typed into code cannot be found, checked or changed by a person who does not code.
**Benefits:** one place to read and edit every word the assistant says.
**How to use it:** add the line under `ssot/`, then read it through `ssot/loader.py`.
**One next step:** see `replies` in `ssot/config.example.json`.

## The plain version

SSOT means single source of truth: one home for each thing. If a sentence is typed into the code, the rules above never see it, and a second copy can drift from the first.

## Source

The house rule in [the decisions](../../arc42/decisions.md), and Oliver's design call, 2026-12-28. What each part is: [anatomy of this repo](../anatomy-of-this-repo.md).
