# Set up with Muse Bot

**What this is:** the notes for Muse on top of the shared steps.
**Why it exists:** Muse keeps its files on its own cloud computer, and some setups read several files every turn.
**Benefits:** you add one block and lose none of your own words.
**How to use it:** open [the setup steps](../SETUP.md), then use the notes below where they differ.
**One next step:** paste this message into your assistant.

```text
Set up Get What You Want for me.
It is here: https://github.com/coach-hype/get-what-you-want
Read hosts/muse/SETUP.md, INSTALL.md and SKILL.md first.
Then run python3 scripts/setup.py for me.
Ask me its questions one at a time.
Keep the folder on your own computer, and set the check-in times.
When it is ready, ask me the first check-in question.
If you can't run programs or keep files, tell me and stop.
```

- **Its own computer:** [Meta](https://ai.meta.com/muse/) calls it a persistent Linux computer. Keep this folder and the answers there.
- **Voice or typing:** both work, says the same page.
- **Schedule:** ask in the main chat. Meta's page does not explain how, so check the list it gives you with `doctor.py --jobs FILE`.
- **Standing instructions:** if your Muse reads `AGENTS.md`, add the block there only. Leave `SOUL.md` and `HEARTBEAT.md` alone. The block already says a heartbeat must not send a second check-in.
- **Update:** pull the new version into the same folder and run `python3 scripts/setup.py`. It adds any missing package. Then run `python3 scripts/doctor.py` to check. Your `config.json` and answers stay.
- **Not proven:** a clean account adding this as a custom skill. Meta's help page about skills could not be read on December 29, 2026.
