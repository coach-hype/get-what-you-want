# Cold-boot portability and final metrics (COA-1416)

> **What this is:** the final proof that an empty copy of this bundle runs the whole Get What You Want flow from cold, plus the Space drift gate, byte-exact setup regeneration, and a synthetic-only final metrics report showing zero dead air.
> **Why it exists:** portability and reliability must be proven from a temporary bundle and temporary answers, never asserted from hidden chat context or a live answer directory.
> **Benefits:** one command proves fresh-agent conformance (exact wording, verbatim answers, partial slots, early-log refusal, swallowed-prompt recovery, meta talk, design pause, amendment without rewriting, completion), zero Space key drift, byte-exact setup regeneration, and zero dead air in the final metrics fixture.
> **How to use it:** run `bash scripts/check-cold-boot.sh`. For the metrics report alone, run `python3 scripts/final_metrics.py --report docs/final-metrics-report.json`.
> **Next step:** run `bash scripts/check-cold-boot.sh` from the repo root and confirm it exits 0.

## Attribution

This repository was inspired by **Dan Koe**, "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via **Ariana Pineda's** [Instagram breakdown](https://www.instagram.com/share/BAgcXOvWs7). The question wording is an adaptation, not verbatim.

## What the cold-boot proof does

1. Copies only the empty bundle (no `.git`, no worktrees, no answers, no `config.json`, no `.reply-obligations` state) into a fresh temporary directory.
2. Runs `scripts/cold_boot_conformance.py --bundle-only` inside that temporary bundle with a fake HOME, a temporary answers directory, and a temporary config for `Europe/London`.
3. The fresh-agent scenario checks attribution up front on README, SKILL, and INSTALL; 30 exact questions and 27 slots; verbatim M01; partial M02 staying open; early complete log refused with one `Fix:` and unchanged bytes; verbatim assembled M02; simulated swallowed-prompt recovery from answers-file commit blocks; meta talk retained without filling slots; design talk paused without building; resume; amendment preserving original bytes with mirror effective hash matching effective state; all remaining questions skipped with every emitted question matching `ssot/registry.json` and every accepted input returning a turn envelope; explicit day completion.
4. Runs the Space drift gate (`space_mirror.py --check`, key drift 0), setup `--check-only` and regeneration in the temporary bundle (byte-exact, attribution links present), and `scripts/final_metrics.py` against the temporary bundle.

## Final metrics report

`docs/final-metrics-report.json` is generated from temporary synthetic data only (`live_answer_path_used: false`, `temporary_data_only: true`) and contains counts, states, durations, and hashes, never answer text. Key figures:

- `task_success`: 30 of 30 questions completed, success rate 1.0
- `dead_air`: 94 owed turns, 0 unanswered, 0 silent outputs, 0 SLA misses, `dead_air_count: 0`; p95 commit-to-prompt 0.0s, max 1.0s (one-second timestamp resolution)
- `recovery`: one simulated state loss, 62 commit receipts recovered, 0 pending after reconcile, answers unchanged
- `position_integrity`: 0 duplicate logs, 0 out-of-order writes, 0 violations
- `fixtures`: 1 fixture, `dead_air_count: 0`, `all_zero_dead_air: true`
- `privacy`: report contains no answer text; 0 answers committed

The historical baseline fixture under `baseline/expected/baseline-metrics.json` still reports the pre-remediation dead-air baseline (98 minutes); it is retained as the before-picture, while this final report is the after-proof from current code.

## Known limits

- The proof runs against temporary synthetic data; it does not read real transcripts or live answers by design.
- The fresh-agent scenario is scripted from the bundle's documented CLI contract, not an independently spawned external LLM; a real LLM following the same CLI commands gets the same deterministic outputs.
- Final metric timings use second-resolution UTC receipt/effect timestamps, so sub-second delays round down to 0.0s.
- Mirror access is verified by the local mirror planner and contract; no external Space write is made by the proof.
