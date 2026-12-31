# Help make this better

**What this is:** the steps to take before you send a change, in order, with each command written out.
**Why it exists:** you should never have to guess what we want or keep it in your head.
**Benefits:** you find the snags first, on your own computer, and your change is quick to accept.
**How to use it:** go down the list. Copy each command. Paste each result into your pull request.
**One next step:** run the dry-run skill in step 1 on the change you have in mind.

## Attribution

This project adapts Dan Koe's "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda's [breakdown](https://www.instagram.com/share/BAgcXOvWs7). Keep that credit on every copy.

## Just have a thought?

You do not need to write code. [Open an issue](https://github.com/coach-hype/get-what-you-want/issues/new/choose) and say what happened and what you hoped for. Stuck in setup? Use the [I got stuck](https://github.com/coach-hype/get-what-you-want/issues/new?template=i-got-stuck.md) form. One sentence is enough. "This part confused me" is a great report.

## Before you open a pull request

First, get set up:

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
```

### 1. Do a dry run with your own AI model

Give your model the file [skills/dry-run/SKILL.md](skills/dry-run/SKILL.md). Tell it your repo, your branch, and what you plan to change. It reads and reports. It changes nothing. Fix your plan until each item says CLEAR.

### 2. Scan any skill you touched

Skip this step if you did not change a `SKILL.md`. The scanner needs [uv](https://docs.astral.sh/uv/).

```bash
uvx --python 3.13 --from skillspector==2.14.0 skillspector scan SKILL.md --no-llm
```

Use the path of the skill you changed. The score we want is 0. If it is higher, fix the skill, not the scanner.

### 3. Run the checks

This runs all of them at once on your own computer. Run it locally before you open a pull request; do not wait for GitHub checks. It needs [Node](https://nodejs.org) and [uv](https://docs.astral.sh/uv/).

```bash
bash scripts/check-all.sh
```

To run one part alone, use a command below.

```bash
python3 -m unittest discover -s tests -v
```

```bash
bash scripts/check-cold-boot.sh
```

```bash
bash scripts/check-lint.sh
```

Each ends with a clear pass or a clear reason. If one fails, its last lines say what to fix.

### 4. Paste the results

Open your pull request. The form has one box for each step above. Paste what each command printed. That is all we need to start.

## A few house rules

- Every word, number and list has one home, in `ssot/`. Code reads it from there. See [ssot/README.md](ssot/README.md).
- Words read aloud go in `spoken`; notes go in `builder_note`. See [anatomy of this repo](docs/4-explanation/anatomy-of-this-repo.md).
- Never add real answers, names, keys or home folder paths. Use made-up ones.
- Let the rules check themselves: `bash scripts/install_hook.sh`, once. Then a commit that breaks the docs layout, the five opening lines or the one-home rule is refused, and it names the fix.
- New behavior comes with a test that fails without it.
- A new doc goes where [the three questions](docs/TRIADIC.md) say. Then run `python3 scripts/triadic.py`.
- Change only what your pull request is about.
- Each doc opens with the same five lines as this one. A test checks them.
