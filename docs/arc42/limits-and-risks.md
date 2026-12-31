# Limits and risks we live with

**What this is:** what this project cannot do or cannot promise, in one list.
**Why it exists:** you should learn a limit from us, before it surprises you.
**Benefits:** you can judge whether the project fits you.
**How to use it:** read the table before you rely on the project. Each row links to the details.
**One next step:** if you find a limit we missed, [tell us](../../CONTRIBUTING.md#just-have-a-thought).

| Limit or risk | What we do about it | Details |
|---|---|---|
| It is not therapy and not for a crisis | Crisis words stop the questions, and the person's own AI answers | [SKILL.md](../../SKILL.md) |
| Your assistant hears your answers, and its maker sets its privacy rules | This program sends nothing anywhere, and you pick the assistant | [README](../../README.md#privacy) |
| Your answers are plain files, not locked ones | They sit in a folder you choose; protect it as you would a diary | [README](../../README.md#privacy) |
| It can lose people on a hard day | We played seven simulated users through a day and ranked where each got stuck. Most of those are not fixed yet | [The findings](../4-explanation/evidence/adhd-dry-run/README.md) |
| It cannot prove you were listening | It proves the message arrived or the sound finished | [Playback](../3-reference/playback-confirmation.md) |
| Nothing here runs on a timer by itself | Your assistant or a schedule must call it | [Timers](../3-reference/watchdogs.md) |
| The end-to-end test follows a script; it is not a live AI model | Real models run the same commands, and the result comes from the program | [Cold boot](../3-reference/cold-boot-and-metrics.md) |
| GitHub runs the test lab and unit tests, not every check | Each contributor runs the rest and pastes the result | [Contributing](../../CONTRIBUTING.md) |
