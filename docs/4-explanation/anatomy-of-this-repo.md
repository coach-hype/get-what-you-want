# Anatomy of this repo

**What this is:** the name of each part of this project, what goes in it, and why.
**Why it exists:** you should be able to change one thing without breaking the rest, even if you do not write code.
**Benefits:** you know where your words go before you type them.
**How to use it:** find the part in the table, then read its section.
**One next step:** open `ssot/registry.json` and find one question.

## The two kinds of words

| Part | Who it is for | Read aloud? |
|---|---|---|
| **Spoken copy** | the person using it | Yes, exactly as written |
| **Builder note** | people and assistants who build | Never |

In a settings file they sit side by side:

```json
"question": {
  "spoken": "What rest/play/walk blocks are locked first?",
  "builder_note": "From Neil Fiore's Unschedule: rest and play go on the calendar first."
}
```

**What goes in `spoken`:** only words you want a person to hear. Plain, kind, and whole.

**What goes in `builder_note`:** sources, reminders, who does what, anything else. It can be empty.

**Why it is built this way:** the assistant reads lines aloud word for word. Notes once got read aloud too. Now the program is only ever handed `spoken`, so a note cannot slip out.

## The parts

| Part | Where | What goes in it | Why it is built that way |
|---|---|---|---|
| **Settings files** | `ssot/` | every question, line and number | one home for each thing, so nothing goes stale |
| Questions | `ssot/registry.json` | the daily and season questions, in order | the order and wording stay the same every day |
| Other lines and settings | `ssot/config.example.json` | replies, offers, times, limits | change how it talks without touching code |
| Your own settings | `config.json` | your copy of the file above | git ignores it, so your details stay yours |
| Word rules | `ssot/language_rules.json` | what spoken words may not hold | a fork keeps the way of talking by default |
| **Why cards** | `docs/4-explanation/why/` | one short reason for each rule | a refusal teaches instead of only blocking |
| **The program** | `flow_runner.py`, `flow/` | the steps: what to ask next, what to save | a program remembers reliably; a model does not |
| **The skill** | `SKILL.md` | how an assistant runs the program | any assistant can follow it |
| **Guardrails** | `scripts/`, `tests/` | checks that run before each commit | mistakes are caught on your computer, at no cost |
| **Research** | `docs/4-explanation/evidence/` | the studies and dry runs, word for word | reasons can be checked, not taken on trust |
| **Decisions** | `docs/arc42/` | what was chosen, and the limits | nobody has to remember a chat |

## The rules for spoken words

| Rule | Why card |
|---|---|
| Never tell a person what they should do | [no should](why/no-should.md) |
| No parentheses or builder notes | [no builder notes](why/no-builder-notes.md) |
| No agent or tool names | [no tool names](why/no-tool-names.md) |
| No author names, except to give credit | [no author names](why/no-author-names.md) |
| No spoken words typed into code | [lines live in ssot](why/lines-live-in-ssot.md) |

## Change a line

1. Open the file in `ssot/`.
2. Edit the words in `spoken`.
3. Check them:

```bash
python3 scripts/check_spoken_copy.py
```

To check your own settings file too:

```bash
python3 scripts/check_spoken_copy.py --own config.json
```

Turn the commit checks on once, and they run by themselves:

```bash
bash scripts/install_hook.sh
```
