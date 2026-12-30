# What this changes

**What this is:** the form for one pull request.
**Why it exists:** each step has a box, so nothing depends on memory.
**Benefits:** you see what is done, and we can say yes sooner.
**How to use it:** tick each box and paste what the command printed.
**One next step:** say in one or two sentences what you changed and why, right below.

My change:

## 1. Dry run

- [ ] I ran the skill in `skills/dry-run/SKILL.md`, and each item is CLEAR.

```text
paste the report here
```

## 2. Skill scan

- [ ] I scanned each `SKILL.md` I changed, or I changed none.

```text
paste the score here, or write: no skill changed
```

## 3. Tests

Run the checks on your computer. GitHub runs only the unit tests and the test lab.

- [ ] `bash scripts/check-all.sh` passes.

```text
paste the last five lines here
```

## 4. Cold boot

- [ ] `check-all.sh` says PASS next to `bash scripts/check-cold-boot.sh`.

```text
paste the last five lines here
```

## 5. Test lab

GitHub runs [the lab](../lab/README.md) here and shows the result, so there is nothing to paste.

Would a person notice your change? Then add or change a story in `lab/scenarios/`.
