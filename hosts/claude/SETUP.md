# Set up with Claude Duet or Claude

**What this is:** the notes for Claude on top of the shared steps.
**Why it exists:** Claude Duet and Claude Code keep standing instructions in different places.
**Benefits:** you know what to press and what is unproven.
**How to use it:** open [the setup steps](../SETUP.md), then use the notes below where they differ.
**One next step:** paste this message into your assistant.

```text
Set up Get What You Want for me.
It is here: https://github.com/enclave402/get-what-you-want
Read hosts/claude/SETUP.md, INSTALL.md and SKILL.md first.
Then run python3 scripts/setup.py for me.
Ask me its questions one at a time.
Set the check-ins as tasks that repeat.
When it is ready, ask me the first check-in question.
If you can't run programs or keep files, tell me and stop.
```

**Claude Duet** (from [Anthropic's help page](https://support.claude.com/en/articles/17631495-get-started-with-claude-duet), read December 29, 2026)

- **Schedule:** ask it to repeat a task on a schedule. Settings can pause all scheduled tasks, so look there if check-ins stop.
- **Standing instructions:** tell it the rule once. Rules live in Settings, under Rules.
- **Typing:** you can type or talk.
- **Not stated on that page:** whether it can run Python, and whether it keeps files between chats. Step 2 of the shared steps finds out.

**Claude Code** runs on your own computer, by typing. Use its `CLAUDE.md` file in step 4. It can run Python and keeps your files. Use one place for the schedule.
