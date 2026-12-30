# Set up with any assistant

**What this is:** the setup steps that are the same everywhere.
**Why it exists:** the core is plain Python and files, so it belongs to no one company.
**Benefits:** an assistant can do every step for you.
**How to use it:** give your assistant the message below, then answer its questions.
**One next step:** paste the message in step 1.

## 1. Give your assistant this message

```text
Set up Get What You Want for me.
It is here: https://github.com/enclave402/get-what-you-want
Read hosts/SETUP.md, INSTALL.md and SKILL.md first.
Then run python3 scripts/setup.py for me.
Ask me its questions one at a time.
If you can't send me messages on a schedule, say so. I'll say "check in."
When it is ready, ask me the first check-in question.
If you can't run programs or keep files, tell me and stop.
```

## 2. For the assistant: check yourself first

Do these three things. Do not guess from memory. Try each one.

| Try this | If you can't |
|---|---|
| Put this folder somewhere you can reach again, and run `python3 scripts/doctor.py` in it | Stop. Use an assistant that can run programs, such as a coding assistant on the person's own computer |
| Start a new chat and find the folder again | Stop. The answers would be lost |
| Make a scheduled job that sends the person one short message | Go on without a schedule. The person says "check in" when they want a question |

## 3. For the assistant: install

1. Follow steps 1 and 2 of [INSTALL.md](../INSTALL.md). It needs Python 3.11 or newer.
2. Ask the person for four things, one at a time: their name, their time zone, whether the check-in times suit them, and where to keep the answers. Put them in `config.json`.
3. Tell the person: "Your assistant's company can hear or read what you answer. The answers file stays in the folder you chose."
4. Run `python3 scripts/doctor.py`. Do each FIX until there are none.

## 4. For the assistant: remember where it is

If you read a file at the start of every chat, such as `AGENTS.md` or `CLAUDE.md`, add the block to that file:

```bash
python3 scripts/pointer_block.py add PATH_TO_THAT_FILE
```

It keeps every word already there, and `remove` takes the block out. If you have rules or standing instructions in place of a file, run `python3 scripts/pointer_block.py show` and save what it prints.

## 5. For the assistant: the schedule

1. Run `python3 scripts/install_scheduler.py`. Make one job for each entry whose `trigger` is `cron`, with its name, time, time zone and prompt.
2. Save your own list of jobs to a file, then run `python3 scripts/doctor.py --jobs FILE`.
3. Keep one sender. Two assistants would ask twice.

## 6. Try it

Say or type "check in". The assistant asks one question and saves your words.

| By voice | By typing |
|---|---|
| Talk over it, pause, or wander. The question stays open | Send one message or several. The question stays open until you answer it |
| It says "logged" once the answer is saved | It writes "logged" once the answer is saved |

After a day, run `python3 flow_runner.py --date DATE --proof` to see which check-ins ran and arrived.

## Take it out

Remove the scheduled jobs, run `python3 scripts/pointer_block.py remove PATH_TO_THAT_FILE`, then delete this folder. The answers are in the folder you chose, so delete that too if you want them gone.
