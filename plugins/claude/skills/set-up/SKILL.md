---
name: set-up
description: "Sets up Get What You Want, a daily check-in by voice or text, on the person's own computer. Use when they ask to install, set up, repair or find Get What You Want. Not for running a check-in once it is set up; the project's own SKILL.md does that."
---

# Set up Get What You Want

> **What this is:** the few steps that put the program in a folder and ask the first question.
> **Why it exists:** a plugin folder is replaced on every update, so the program and the person's settings must live outside it.
> **Benefits:** updates to this plugin never touch settings or answers.
> **How to use it:** follow the steps in order. Do one at a time.
> **One next step:** do step 1.

1. Ask where they want the folder. Offer `get-what-you-want` in their home folder.
2. If that folder is already there, open it and go to step 4. Never overwrite it.
3. Tell them you will download https://github.com/coach-hype/get-what-you-want into that folder. When they say yes, clone it with git.
4. In that folder, read `hosts/claude/SETUP.md`, `INSTALL.md` and `SKILL.md`.
5. Run `python3 scripts/setup.py` with them. Ask its questions one at a time, and use their answers as they said them.
6. Follow `SKILL.md` to ask the first check-in question.

If a step fails, say the one fix it prints. If you can't run programs or keep files, say so and stop.

Credit stays on every copy: inspired by Dan Koe's "How to fix your entire life in 1 day" (https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), via Ariana Pineda (https://www.instagram.com/share/BAgcXOvWs7). It is an adaptation, not Dan Koe's product.
