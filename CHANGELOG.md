# What changed

**What this is:** the changes a user would notice, newest first.
**Why it exists:** you should be able to see what an update will do before you take it.
**Benefits:** anything you have to do is written next to the change that needs it.
**How to use it:** find your version, then read upward. Yours is `bundle_version` in `ssot/config.example.json`.
**One next step:** updating from 2.4.0? Do the two steps right below.

The first number goes up when something you use has moved or stopped working. The second goes up for something new, and the third for a fix.

## 3.14.6 (2027-01-02)

**If you already use it:** run `python3 scripts/pointer_block.py add` on the same file again, or paste `pointer_block.py show` into your assistant's settings again.

- **"Check in" always gets a question:** when you asked for a check-in after a timed one had already gone out, the assistant's standing lines said to run the timed command, which answers "quiet", so it said nothing. Now a timed check-in and one you ask for run different commands, and the one you ask for always asks the next question.

Security fixes: none in this version.

## 3.14.5 (2026-12-31)

**If you already use it:** nothing to do.

- **The truth about days away:** the front page said you'd pick up at the same question after three days. You come back to a fresh day, with every saved word kept.
- **One list of packages:** the install page and the setup page said there was only one package. Now they point to `requirements.txt`, and the program reads its list from there too.
- **Updating in Muse:** the steps now run `setup.py` first, which adds any missing package. Before, they only ran the check.

Security fixes: none in this version.

## 3.14.4 (2026-12-31)

**If you already use it:** nothing to do.

- **A new front page:** it opens on pictures of the real screens, a day and the year.
- **The AI we fixed in 3.14.3 now passes:** Codex got the new-day story right three times out of three.
- **A dead link:** the source for the line about Carl Jung works again.

Security fixes: none in this version.

## 3.14.3 (2026-12-31)

**If you already use it:** update the whole folder, so your assistant gets the new line.

- **Save only what is new:** one AI saved yesterday's answer again as today's, because the question was the same. The instructions now say not to. We have not rechecked that AI yet.

Security fixes: none in this version.

## 3.14.2 (2026-12-30)

**If you already use it:** if you downloaded it with git, run `git remote set-url origin https://github.com/coach-hype/get-what-you-want` once.

- **New address:** the GitHub account is now called `coach-hype`. Every link and setup message uses the new name.

Security fixes: none in this version.

## 3.14.1 (2026-12-30)

**If you already use it:** update the whole folder, not only SKILL.md. The new instructions use a new command.

- **Your own AI answers a crisis:** the program used to hand it a script to read out. Now it only stops the questions until you say resume, and your AI helps the way it normally would. The phone page has no AI, so it still shows help links.
- **The questions really stop:** an assistant could give help without telling the program, and the next check-in offered an ordinary question. `python3 flow/crisis.py hold` stops them, whatever words were used.
- **A check-in asks the right question:** when an earlier question was still open, an assistant could guess what to say, and lose the answer. The instructions now say to ask the program every time a check-in is due.

Security fixes: none in this version.

## 3.14.0 (2026-12-30)

**If you already use it:** nothing to do. Your settings still work. If a command says a package is missing, run `python3 scripts/setup.py` again.

- **The front page's commands work as typed:** `python3` is your computer's own Python, and it has none of the packages. The program now switches to the private one that setup made. Before this, setup said "Nothing is broken," and the next command stopped.
- **Works when your computer has only some of the packages:** before, the program thought it was set up, and stopped with an error. GitHub's own Mac caught this one.
- **One fix, not three steps:** if you skip setup, the error names one command.
- **See the demo first:** `python3 examples/demo.py` plays a recording of a real run before you install anything.
- **Setup can repair itself:** run it again to put back missing packages. It leaves your settings alone.
- **Made for more people:** nothing on the front page moves, each picture has its words, and a test measures the contrast. [What we checked, and what we haven't](ACCESSIBILITY.md).
- **A plugin for Claude Code:** two lines set it up.
- **Each idea links to its source and its code:** Dan Koe, Ariana Pineda, and where to buy Neil Fiore's book.
- **A cleaner folder:** the private tool that built this project is gone from the public copy.

Security fixes: none in this version.

## 3.13.2 (2026-12-30)

**If you already use it:** run `python3 flow/store.py reindex` once, so search finds answers you changed before this update.

- **Search finds what you changed:** if you change an answer, search now finds the new words. It used to find only the old ones. Your first words are still kept in your answers file.
- **Changed answers keep every word:** if your assistant cuts your new answer short, the program now refuses it and shows the missing words. `repair_amend.py amend` needs `--said-file`, the message you said it in.
- **Your answer is saved first:** an assistant could ask the same question again and lose the answer you had just given. The instructions now say to save it before anything else.
- **Stop means stop:** when you ask to pause, no question comes until you say resume, or until the next day. It used to say "Flow paused" and could still ask.

Security fixes: none in this version.

## 3.13.1 (2026-12-30)

**If you already use it:** update SKILL.md, or your assistant may still promise too much.

- **Honest about privacy:** your assistant used to say your answers were private. Now, if you ask, it tells you that the file stays in your folder and that the company behind the assistant can hear or read what you say.
- **A fairer test lab:** telling someone where their answers are kept no longer counts as a false claim that something was just saved.

Security fixes: none in this version.

## 3.13.0 (2026-12-30)

**If you already use it:** nothing to do.

- **A test lab:** made-up people now play whole days with a copy of the program, and code checks what was really saved. Anyone can add a story. Start at [lab/README.md](lab/README.md).
- **One clock:** every part of the program now asks one file what time it is, so tests can play tomorrow or a missed week.

Security fixes: none in this version.

## 3.12.1 (2026-12-30)

**If you already use it:** nothing to do.

- **Setup finishes on a new computer:** `python3 scripts/setup.py` used to stop with "Pydantic is not installed" right after installing it. Now it goes on to the four questions. If it stopped for you, run the same command again.

Security fixes: none in this version.

## 3.12.0 (2026-12-30)

**If you already use it:** nothing to do.

**What it is:** a free daily check-in you talk to, built for ADHD brains. This is the version for the first public release, New Year 2027.

**How to start:** copy one message from [Start here](README.md#start-here) and paste it into your assistant.

- **Start in one message:** the README and each setup page open with a message to paste. The terminal steps are still there, below it.
- **A calmer first report:** on day one, `python3 scripts/doctor.py` says "Later" for things that can't have happened yet, not "CHECK". It no longer asks about your name when it matches the example.
- **See it before you try it:** the README shows a banner, the demo as a chat, a day in three pictures and the page on made-up data.
- **Stuck?** There is a list of fixes in Start here, and an "I got stuck" form on GitHub. It doesn't run on Windows yet.

**Credit:** adapted from Dan Koe's "How to fix your entire life in 1 day", via Ariana Pineda. This is not his product.

Security fixes: none in this version.

## 3.11.1 (2026-12-29)

**If you already use it:** nothing to do. The next save locks the real answers folder.

- **A linked answers folder is locked too:** if the answers folder path is a shortcut, the folder it points to is set to owner-only after each save. Links inside the folder are still never followed.
- **No empty export:** `python3 scripts/my_answers.py export --to FILE` stops and makes no file when there are no answers yet.

Security fixes: if the answers folder path is a shortcut, the real folder is now locked to its owner.

## 3.11.0 (2026-12-29)

**If you already use it:** nothing to do.

- **One setup command:** `python3 scripts/setup.py` makes `.venv`, installs `requirements.txt`, asks four questions and saves `config.json` with only your six personal sections, then runs `scripts/doctor.py`. It changes nothing when `config.json` already exists.

Security fixes: none in this version.

## 3.10.0 (2026-12-29)

**If you already use it:** nothing to do.

- **New brand colors:** gold is now `#D9A352`, the background is `#060A16` and muted text is `#A39C96`. The page and its crown mark take them from `visual/tokens.css`.

Security fixes: none in this version.

## 3.9.0 (2026-12-29)

**If you already use it:** nothing to do.

- **Take your answers with you:** `python3 scripts/my_answers.py export --to FILE` writes every day's answers, oldest first and word for word, into one new file only you can read. It never overwrites.

Security fixes: none in this version.

## 3.8.0 (2026-12-29)

**If you already use it:** nothing to do. The next save fixes the modes for you.

- **Your answers folder is private:** after each save the answers folder is set to owner-only (`0700`) and the program's own files to `0600`. Other files are left alone.

Security fixes: the answers folder and the program's own files in it are readable only by you after each save.

## 3.7.0 (2026-12-29)

**If you already use it:** nothing to do. An older `config.json` picks up the new words by itself.

- **It hears more than shame:** it now also notices shutdown, brain fog and overwhelm. Crisis words still come first.
- **Fewer wrong guesses:** "I ate too much" or "stuck in traffic" no longer counts as a feeling.
- **One command for every check:** `bash scripts/check-all.sh`. GitHub runs it on each change, on Mac and Linux.

Security fixes: none in this version.

## 3.6.0 (2026-12-29)

**If you already use it, do this once:** run `python3 scripts/doctor.py`.

- **Doctor:** one command checks the whole setup and gives one fix for each problem.
- **Setup notes for each assistant:** [hosts](hosts/README.md) covers Claude Duet, ChatGPT Dots, Grok Bot, Muse Bot and any other, by voice or by typing. It says what has not been tested.
- **Your own files stay yours:** `scripts/pointer_block.py` adds a marked block to a file your assistant reads, and can take it out again.
- **Python 3.11 or newer** is now stated, and an older one gets a plain answer.

Security fixes: none in this version.

## 3.5.1 (2026-12-29)

**If you already use it:** nothing to do.

- **Old settings keep working:** a `config.json` from an earlier version stopped every command after a setting was added or removed. New settings now come from the shipped file, and retired ones are ignored. Your own values always win.

Security fixes: none in this version.

## 3.5.0 (2026-12-29)

**If you already use it, do this once:** run `python3 scripts/install_scheduler.py` and replace your old scheduled commands with the new ones.

- **Scheduled check-ins find their own way:** the commands now use this folder and its own Python. `paths.python` and `paths.skill_dir` are no longer needed; an old `config.json` that has them still works.
- **Proof of delivery:** `flow_runner.py --proof` shows which check-ins ran, arrived and were answered.
- **Failures get said:** if a scheduled check-in breaks, the assistant tells you once, in plain words.

Security fixes: none in this version.

## 3.4.0 (2026-12-29)

**If you already use it, do this once:** run `python3 scripts/install_scheduler.py` and replace your old scheduled commands with the new ones. If you use the Claude page, publish it and fill it again. Your own `config.json` still works.

- **Crisis words:** every answer is now checked by the program. Help comes first, with links to call or text, and your questions wait until you say so. It matches set phrases, so it can miss some.
- **Check-ins follow the clock:** `flow_runner.py --due` asks the question for this time of day. An unfinished morning no longer blocks the rest of the day.
- **Shorter turns:** `--say` prints only the words to speak and how to save the reply.

Security fixes: none in this version.

## 3.3.0 (2026-12-28)

**If you already use it, do this once:** run `python3 scripts/install_skill.py`. Your own `config.json` still works.

- **Installed skill:** the installer now links each skill folder to this one. Update this folder and every assistant has the update, with no second step.
- **Older copies:** a copied skill folder is moved to `install.backup_dir`, never deleted.

Security fixes: none in this version.

## 3.2.0 (2026-12-28)

**If you already use it, do this once:** update your installed copy with `python3 scripts/install_skill.py`. Your own `config.json` still works.

- **Spoken words and builder notes:** each line now has a `spoken` field and a `builder_note` field. Only `spoken` is read aloud.
- **Guardrails:** the commit checks refuse builder notes, tool names, author names, banned words and lines typed into code. Each refusal links a short why card.
- **New page:** [anatomy of this repo](docs/4-explanation/anatomy-of-this-repo.md).
- **Small wording changes:** one night question now says "Pick up to three.", and a few offers no longer say "just".

Security fixes: none in this version.

## 3.1.0 (2026-12-28)

Seven fixes from the [simulated ADHD dry run](docs/4-explanation/evidence/adhd-dry-run/README.md).

**If you already use it, do this once:** update your installed copy of the skill with `python3 scripts/install_skill.py`. Your own `config.json` still works. To get the plain talk, silence, early reset and shame fixes, copy these from `ssot/config.example.json` into it: the `router` block, `response_retries`, `early_reset_line` and `playbook_cues`.

- **Day off:** `flow_runner.py --next` says the rest line and asks nothing. Add `--choose-to-talk` when you want a question anyway.
- **Plain talk:** whole sentences such as "Can we stop for a minute" now pause, skip, repeat or explain. An answer that only contains those words is still saved as an answer.
- **Silence:** a question is repeated once, then held for you.
- **Early reset:** starting a season over before it ends no longer says the season is complete.
- **Shame:** words such as "I completely ruined this week" now lead to the help the playbook has for that.
- **Two night questions:** the builder notes at the end are gone, so they are no longer read aloud.
- **Corrections:** changing one part of an answer that was logged whole is refused, with the way to fix it. It used to say "amended" when nothing had changed.

Security fixes: none in this version.

## 3.0.0 (2026-12-28)

**If you already use it, do this once:**

1. Update your installed copy of the skill: `python3 scripts/install_skill.py`
2. If you wrote down any command other than `flow_runner.py`, add `flow/` in front. `python3 store.py` is now `python3 flow/store.py`.

Your answers and your `config.json` need no change.

Moved:

- Eighteen program files are now in `flow/`. `flow_runner.py` stays where it was.
- The docs follow [triADiC](docs/TRIADIC.md). `BUILD-YOUR-SPACE.md`, `SPACE-SPEC.md` and `DATA-CONTRACT.md` moved into `docs/`, and so did the walkthroughs.

New:

- A demo you can watch: `python3 examples/demo.py`
- Six [good habits](examples/good-habits/README.md) to copy, a [blank skill](skills/template/SKILL.md), and two [lessons](docs/README.md).
- `flow_runner.py --next` warns when your installed skill is out of date.
- `bash scripts/install_hook.sh` makes git refuse a commit that breaks the docs layout, the five opening lines or the one-home rule.
- This file, [SECURITY.md](SECURITY.md), and a [scorecard](docs/3-reference/repo-scorecard.md) against five model projects.

Security fixes: none in this version.

## 2.4.0 (2026-12-26 to 2026-12-28)

The version built before the public launch. It went from the first public files to the whole daily flow: the check-ins, the answers file, voice timing, the commitment list, low-energy help and rest-first planning. The reasons are in [the decisions](docs/arc42/decisions.md).

Security fixes: none recorded.
