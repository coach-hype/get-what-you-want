# Your space on Claude

**What this is:** A private Claude page with your day on it.
**Why it exists:** So you can reach your day from anywhere you are signed in.
**Benefits:** You see and type answers on one screen.
**How to use it:** Your assistant follows the steps below.
**One next step:** Publish the page.

## Set up, once

1. Publish `space/page/index.html`, `app.js` and `theme.css` as one private artifact titled "Get What You Want". Add each picture in `visual/art/` to it as `art/<file name>`. Do not share it.
2. Declare the database, owner only: `{"db": {"rules": [{"path": "", "read": "owner", "write": "owner"}]}}`.
3. Fill it (step 1 of "Each turn").
4. Make a thread or Duet channel named "Get What You Want". Put its link in `config.json` under `space.thread_url`. If you cannot make one, ask the person to.

## Each turn

1. Read the page's `inbox` collection. For each document with `status` "waiting": save its `text` to a file and run
   `python3 space/sync.py add --id ID --date DATE --key KEY --answer-file FILE` (add `--slot SLOT` if it has one).
2. Run `python3 space/sync.py file`. Write each result's `status` and `reason` back to `inbox/ID`.
3. Run `python3 space/sync.py export --dir OUT` and write each listed file to its `doc`.

Dictation into the page works in the desktop app or a Chrome-type browser, not the phone app.

## Times

Make one scheduled task for each daytime time in `config.json`, and one for the night plan. The prompt for each: "Run the Get What You Want check-in that is due, following SKILL.md, then update the space." Morning dig starts at the first chat of the day. Evening starts after the last daytime question. `python3 scripts/install_scheduler.py` prints the times.

Not yet tested: whether a Duet cloud computer keeps the folder between sessions. Check that before trusting it with real answers.

## Preview page (version 1, view only)

`page/today.html` shows two screens: Today and Your list. It reads one object shaped like `page/page-data.schema.json` and ships with test data.

- To publish it, put `page/today.html`, `visual/tokens.css`, `visual/mark.svg`, `visual/fonts/` and `visual/art/` side by side in one private page.
- To make one file for a phone: `python3 scripts/build_preview.py preview.html`
