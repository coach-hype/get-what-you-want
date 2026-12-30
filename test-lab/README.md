# Test lab: try your words on made-up readers

**What this is:** a small toolkit that asks a panel of simulated readers which version of your words works best, and keeps every result.
**Why it exists:** tests made one at a time get thrown away, and their readers drift, so nothing adds up.
**Benefits:** the same readers, the same questions and a record that only grows. A bad test is refused, not averaged in.
**How to use it:** run the demo below. Then copy `examples/customer-lab` into a private folder and fill in your own readers.
**One next step:** run the first command under "Try it". It calls nothing and costs nothing.

These are simulated readers, not real people. A result here is a hint for a real test, not proof. No script picks the words that ship.

## Try it

You need [Node](https://nodejs.org) 18 or newer. There is nothing to install. Start in this folder:

```bash
cd test-lab
```

See the plan and the cost. It asks nobody:

```bash
node scripts/customer-lab/panel.mjs --lab examples/customer-lab --test examples/customer-lab/tests/demo-notes/hero.json
```

Run the whole demo with a pretend judge. It works on a copy, uses no network and is free:

```bash
cp -R examples/customer-lab my-lab
node scripts/customer-lab/panel.mjs --lab my-lab --test my-lab/tests/demo-notes/hero.json --seal
node scripts/customer-lab/panel.mjs --lab my-lab --test my-lab/tests/demo-notes/hero.json --run --judge "node test-support/fake-jev.mjs"
```

The last line names the report. It is inside `my-lab`. Open it in your browser. Git ignores `my-lab`, so it stays on your computer.

## Bring your own judge

The judge is any command you name with `--judge`, or in `customer-lab.config.json`. The one in that file, `jev`, is a separate program and does not come with this repo. Your command reads one JSON object and prints one:

- **Reads:** `state` (the reader and the words) and `questions` (a list, each with an `id` and a `type`).
- **Prints:** `answers`, by question id, plus `model` and `input_tokens`. A `noul` question gets `{"noul": 0.7}`, from 0 for no to 1 for yes. A `choice` question gets `{"probabilities": {"plain": 0.6, "promise": 0.4}}`.

`test-support/fake-jev.mjs` is a short working example. A real judge may cost money, so read the plan first.

## What a lab holds

| Path in your lab | What it is |
| :--- | :--- |
| `registry/dimensions.json` | every way a reader can differ, each value with its evidence |
| `registry/personas/` | one simulated reader in each file |
| `registry/questions.json` | every question the judge is asked |
| `products/` | the reader groups each test must include |
| `tests/` | your versions of the words, each set with a weak one on purpose |
| `runs/` | the raw answers and the report from each run |
| `ledger/runs.jsonl` | one line for each run |
| `baselines/` | the winner so far for each place on the page |

`schemas/` holds the shape of each file. `customer-lab.config.json` holds every setting.

## The rules it keeps for you

1. **Readers come from the registry.** A test names them. It never makes one up on the spot.
2. **Every group is there.** A test that leaves out a reader group does not run.
3. **Every test has a decoy.** That is a weak version on purpose. If it does not score lowest, the numbers do not count.
4. **Choices are asked in both orders.** So being first in the list is no advantage.
5. **The test is sealed first.** If it changes after that, it does not run.
6. **The record only grows.** Changing an old line fails the check.
7. **Test discount codes get deleted.** A free code left open fails the check.

## Keep yours private

Your real readers, test words, prices and results do not belong in a public repo. Copy the example to a private one. Everything in `examples/customer-lab` is invented.

## Check it

```bash
bash scripts/check-test-lab.sh
```

Run that from the top of the repo. `scripts/check-all.sh` runs it too.

## Where it comes from

The engine is part of [Continuity Bible](https://github.com/enclave402/continuity-bible), by the same author, under the same MIT license. This copy was taken from commit `fffc625` on 2026-12-30. Only the notes that point to a page or a check were changed.
