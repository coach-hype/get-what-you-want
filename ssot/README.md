# SSOT spine

**What this is:** the one home for every question and every setting in Get What You Want.

**Why it exists:** when the same value lives in two places, one of them goes stale. Here each value lives once, and a wrong or unknown value fails at load time.

**Benefits:**

- One place to look, and one place to edit.
- A typo or a new, undeclared key stops the program with one plain `Fix:` line.
- Any growth in the settings shows up as a reviewable diff in `schema/`.

**How to use it:**

| File | What it holds |
| --- | --- |
| `registry.json` | Daily question wording, ids, keys, slots, and order, plus the four onboarding questions |
| `config.example.json` | Timezone, schedule, paths, spoken-turn timing, wording, commitments, launch copy, onboarding window, unschedule rules |
| `models.py` | The shape of both files. Unknown keys are refused |
| `loader.py` | The only code that opens either file |
| `language_rules.json` | What spoken words may not hold, and the why card for each rule |
| `schema/` | Generated from `models.py`. Never edited by hand |

Your own settings go in `config.json` at the repo root. Git ignores that file.

To add a value: add the field in `models.py`, add the value in the JSON file, then run:

```bash
python3 -m ssot.export_schema
python3 scripts/mirror_setup.py
python3 -m unittest tests.test_ssot_spine -v
```

Upgrading Pydantic is its own change: bump the pin in `requirements.txt`, then run the same three commands.

**One next step:** run `python3 flow/registry.py` from the repo root to see that both files load.

<!-- fill **Credit:** adapted from Dan Koe, "{{launch.article_title}}" ([letter]({{launch.letter_url}}), [X]({{launch.x_post_url}})), via [Ariana Pineda's breakdown]({{launch.breakdown_url}}). -->
**Credit:** adapted from Dan Koe, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X](https://x.com/thedankoe/status/2010751592346030461)), via [Ariana Pineda's breakdown](https://www.instagram.com/share/BAgcXOvWs7).
<!-- /fill -->
