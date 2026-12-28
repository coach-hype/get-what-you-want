# Make your first skill

**What this is:** a lesson. You will copy a blank skill, fill it in, and try it.
**Why it exists:** a skill is only a folder with one text file in it, and that is easiest to believe once you have made one.
**Benefits:** you end with a small skill that is yours.
**How to use it:** follow the steps in order. No programming is needed.
**One next step:** do step 1.

A skill is a page of instructions that an AI assistant opens when a job calls for it.

## 1. Copy the blank one

```bash
cp -R skills/template skills/thank-you-note
```

## 2. Give it a name and a "when"

Open `skills/thank-you-note/SKILL.md`. Change the two lines at the top:

```text
name: thank-you-note
description: "Writes a short thank-you note from two facts. Use when someone wants to thank a person for a gift or a favor. Not for business email."
```

The name matches the folder. The description says what it does, when to use it, and when not to. The assistant sees only these two lines until it opens the skill, so they do the most work.

## 3. Write the steps

Replace the steps with these:

```text
1. Ask who it is for and what they did.
2. Write three sentences: what they did, what it changed, and thanks.
3. Show it. Change what the person asks you to change.
```

Then replace the example with a real note you would be glad to get.

## 4. Try it

Tell your assistant: "Read skills/thank-you-note/SKILL.md and help me thank my neighbor for feeding my cat."

If it does something odd, make a step clearer before you make the page longer.

## What you just learned

One folder, one short file, a clear "when", and an example. [The dry-run skill](../../skills/dry-run/SKILL.md) works the same way. To remove the practice skill, delete its folder.
