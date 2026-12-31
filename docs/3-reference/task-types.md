# Task types

**What this is:** tag each commitment with one kind of task after the person's yes, notice which kind keeps feeling heavy, and ask one curious question at a morning or evening check-in.

**Why it exists:** some kinds of task drop again and again. A matched kind of help works better than a generic push, and a curious question protects the person from shame.

**Benefits:**

- One task type suggestion rides on an existing assent turn, and no tag is saved without a yes.
- One curious question at most every seven days, with an easy skip.
- A matched playbook intervention and one spoken offer when the person replies.
- No drop count is ever shown. A clean slate resets the active window and shows no number.

**How to use it:**

```bash
python3 flow/task_types.py suggest --text "file the tax form"
python3 flow/task_types.py tag --item-id ID --type TYPE --method keyword --confirmed yes
python3 flow/task_types.py drop --item-id ID --reason stalled
python3 flow/task_types.py pattern --date DATE --question-key KEY
python3 flow/task_types.py answer --text-file FILE
python3 flow/task_types.py answer --skip
python3 flow/task_types.py clean-slate
```

Every command prints JSON with `ok`, `command`, its data, and `next_step`. Put `--answers-dir DIR` before the command to point at another answers folder.

`suggest` matches the configured keywords as whole words. One matching type with one keyword gets `one_match_confidence`, two or more keywords get `1.0`, and a tie for the most matches gets `tie_confidence`. At or above `confidence_cutoff` it returns the type and a tag question; below it returns `type: null` and the one-word choice prompt.

`tag` refuses without `--confirmed yes`, an unknown item, or an unknown type. Tagging the same item again replaces the old tag. `drop` is called by code when a ledger item first stalls or a micro-action offer gets a no; a tagged item gets one silent drop row, and an untagged item changes nothing.

`pattern` asks about at most one type. It stays quiet outside the configured morning and evening phases, within the question cadence, or when no type reaches the drop threshold inside the window after the last clean slate. The type with the most drops wins, then SSOT order. When it returns a `say`, ask it once. Pass the reply to `answer`, or use `--skip`.

`answer` saves the reply or the skip against the latest asked question. A crisis phrase returns only the crisis protocol. On a reply it returns the matched playbook intervention and one spoken offer from it.

`clean-slate` sets the active window start to now and adds one to the stored reset count, saying "Clean slate." with no number. The season reset in `flow/unschedule.py` calls it too.

Task types, keywords, cut-offs, windows, cadence, wording, and the type-to-intervention mapping live under `task_types` in the SSOT config and are read through `ssot/loader.py`. Tags, drops, questions, and the clean-slate state live in the local store through `flow/store.py`.

**One next step:** run `python3 flow/task_types.py suggest --text "file the tax form"`.

## Attribution

<!-- fill {{part:credit-keep}} -->
Inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation. Keep this credit on every copy.
<!-- /fill -->