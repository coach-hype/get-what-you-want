# Set up with Grok Bot

**What this is:** the notes for Grok Bot on top of the shared steps.
**Why it exists:** Grok Bot calls a scheduled job a routine.
**Benefits:** you know what to ask for and what is unproven.
**How to use it:** open [the setup steps](../SETUP.md), then use the notes below where they differ.
**One next step:** paste this message into your assistant.

```text
Set up Get What You Want for me.
It is here: https://github.com/coach-hype/get-what-you-want
Read hosts/grok/SETUP.md, INSTALL.md and SKILL.md first.
Then run python3 scripts/setup.py for me.
Ask me its questions one at a time.
Make one routine for each check-in.
When it is ready, ask me the first check-in question.
If you can't run programs or keep files, tell me and stop.
```

From [xAI's Grok Bot pages](https://docs.grok.com/grok-bot/skills-routines-and-automations), read December 29, 2026:

- **Schedule:** ask the Bot that will hold the check-ins to make a routine for each one. A new routine waits for its next time.
- **Time zone:** Settings, then Bot, then Timezone. Match it to `config.json`.
- **Messages:** turn on Notifications for that Bot, or you may not see the check-in.
- **Did it run?** Look at the routine's Run history.
- **Standing instructions:** tell it in chat, or ask it to save the steps as a skill.
- **Typing:** you can type or talk.
- **Not stated on those pages:** whether it can run Python on its cloud computer. Step 2 of the shared steps finds out.
