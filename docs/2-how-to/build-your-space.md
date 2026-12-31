# Build your Space — Get What You Want

**What this is:** a full guide for your assistant to build your own copy of the companion Space.
**Why it exists:** the rest of this folder holds the parts, and this page puts them together.
**Benefits:** you get your own Space with your own values, and nothing from an earlier chat is needed.
**How to use it:** give your assistant this folder and the prompt in section 1. It builds the Space, then checks it with section 9.
**One next step:** copy `ssot/config.example.json` to `config.json`, fill in your values, then paste section 1.

<!-- fill **Attribution — keep on every surface, including the built Space:** adapted from Dan Koe, "{{launch.article_title}}" ({{launch.letter_url}} · {{launch.x_post_url}}), via Ariana Pineda's Instagram breakdown ({{launch.breakdown_url}}). Question wording is an adaptation, not Dan Koe verbatim. -->
**Attribution — keep on every surface, including the built Space:** adapted from Dan Koe, "How to fix your entire life in 1 day" (https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1 · https://x.com/thedankoe/status/2010751592346030461), via Ariana Pineda's Instagram breakdown (https://www.instagram.com/share/BAgcXOvWs7). Question wording is an adaptation, not Dan Koe verbatim.
<!-- /fill -->

## 1. The prompt to paste to your Muse

```text
Build my Get What You Want Space from the bundle in ~/workspace/custom-skills/get-what-you-want-flow/ (adjust path if I gave you another). Read docs/2-how-to/build-your-space.md, docs/3-reference/space-spec.md, docs/3-reference/data-contract.md, SKILL.md, questions.json, config.json, and space-src/ in full before building. Build a Space (slug from config.json) implementing: Today / Patterns / Concepts / Evidence / "the tech stuff" tabs; first viewport with date, host greeting, exact next unanswered question, progress bar, and exactly one solid-pink button; phone nav Today · Patterns · More; all technical terms only behind "the tech stuff"; answer form with phases morning/daytime/evening, save on blur, blank-is-data copy; Patterns with stats, prompt-echo control, frequency word clouds using space-src/wordCloud.ts (d3-cloud algorithm, size by square root of frequency, largest centred); data actions listanswers/saveanswer/deleteday per docs/3-reference/data-contract.md; attribution to Dan Koe and Ariana Pineda visible on the surface and in the tech tab. Use my config.json values (name, timezone, schedule, host persona, slug) — never the example's. Generate or placeholder the host image; do not require any brand asset from the bundle. Embed SKILL.md, questions.json, flow_runner.py, setup.html byte-exact in the tech tab with a download. When done, run the §9 verification checklist in docs/2-how-to/build-your-space.md and report each item pass/fail with evidence; flag anything you could not build exactly instead of approximating silently.
```

## 2. What you are building (the missing App.tsx, described)

One single-page app, five tabs: `today | patterns | concepts | evidence | tech`, default `today`.

- **Phone nav:** Today · Patterns · More. More expands to Concepts, Evidence, History, "the tech stuff". Nothing hidden, one tap deeper.
- **Desktop:** left rail (~252px): wordmark, host card, nav groups with count badges, footer with last-answer date.
- **Ticker strip** on top: short tagline left, "N of 27 answered today" right, never truncated.
- **First viewport, one job:** long date; host label; one-line host greeting; **Next** line naming the exact next unanswered question verbatim (with time for daytime interrupts); progress "N of 27 answered today" + "M answers all time" + progress bar; **exactly one solid-pink button** ("Answer the next question", or "See patterns" when complete) whose label matches the Next line; one plain paragraph: questions kept in a file so they never change, attribution line, 27-vs-30 reconciliation (27 on the page; the 4 night-before questions live in chat; page evening has one extra), link to "the tech stuff".
- **Pink rule:** solid pink (`--pink-hot: #c2185b`) means go — only the primary button and progress bar fill. Badges, underlines, headline words use ink/gold/soft tint. Per-section colour identity for wayfinding, always paired with icon + text label.
- **Button behaviour:** opens the phase holding the next question, resets date to today, scrolls that field to centre, focuses it. All answered → Patterns.
- **Default phase = next unanswered question's phase**, derived from saved answers, never from the clock. Fall back to evening when the day is complete.
- **Today form:** date navigation (prev/next, date input capped at today, "Today" reset); three phase cards (morning/daytime/evening) with done-of-total and mini progress; one phase open at a time; question cards with category-colour top border, tinted background when saved, time chip for daytime questions, hint text, textarea, save on blur or explicit button, status line "Saved ✓ / Unsaved / Blank for now — blank is data, not failure". Zero-shame copy throughout; no streaks, no red failure states, no blink/pulse/countdown; honour prefers-reduced-motion.
- **Below the form (off the answer path):** "current lens" — latest vision sentence, anti-vision sentence, enemy pattern, daily lever, each dated, only if present. Optional cast/host figure with caption.
- **Patterns:** stats dashboard (answered today, cumulative total — never a streak — days logged, per-phase counts), prompt-echo control (words from the question wording itself excluded/flagged so clouds measure the person, not the prompt), word clouds by category (§5), emerging themes, progress chart, answers-per-day chart, history list (per-day, edit jumps to Today, delete-day with confirm).
- **Concepts:** the ideas behind the flow in plain language, each mapped to the questions it drives, with evidence grade (supported/plausible/untested). Content source: data.ts CONCEPTS in space-src/.
- **Evidence:** cards for mental contrasting, implementation intentions, self-monitoring, and the original article — claim, numbers, caveat, source link.
- **The tech stuff:** everything technical lives here and nowhere else — skill banner, setup.html download, what/why/how/next, file names/paths, CLI flags, slots, hash receipts, state-machine language, question keys, version labels, copy-paste blocks of the four embedded files, technical-term definitions. Content inside the tab is unchanged from the bundle; tab it, don't rewrite it.

Full component map, section order, and copy contracts: docs/3-reference/space-spec.md §2–§3. Follow it; where this file and docs/3-reference/space-spec.md differ, docs/3-reference/space-spec.md wins on detail, this file wins on what a new builder must not miss.

## 3. Host persona and images (no brand assets required)

The original uses a host character with a portrait, a cast illustration, and a logo — binary files not in this bundle, and you do not need them.

- Pick any host persona from config.json (`person.host`): a name, one-line greeting variants by time of day, warm zero-shame voice.
- Image: generate one friendly portrait for the host, or use a simple placeholder (initials in a coloured circle). One functional image per viewport maximum. Alt text required.
- Logo/wordmark: plain text wordmark is fine.
- Optional playfulness (original: tappable French words translating to English) — include only if it fits your person; it is decoration, never on the answer path's critical route.
- Never ship the example person's name, pet, timezone, paths, or anecdotes. Your config values everywhere.

## 4. Data and actions

Implement docs/3-reference/data-contract.md exactly: answers table (id, entry date, section, question key, answer text, timestamps), actions `listanswers` (limit param), `saveanswer` (upsert by date+key), `deleteday` (with confirm in UI). Canonical question keys come from questions.json / data.ts — 27 page fields including `eve_constraints`; night-before NB1–NB4 are chat-only and have no page field. Answers are private, verbatim, never published; the shareable thing is the empty system. The answers file from the runner remains the sole source of truth for the flow; the Space is a mirror that may lag and never blocks logging.

## 5. Word cloud (frequency, real algorithm)

Use space-src/wordCloud.ts verbatim — it is the d3-cloud layout algorithm (Jason Davies) implemented in-page, no CDN. Contract: tokenize saved answers → remove stopwords (including contractions and speech fillers) and metadata markers → count frequency → font size proportional to square root of frequency → place largest first, most frequent centred, Archimedean spiral outward with bounding-box collision detection, seeded so layout is stable across renders. No alphabetical ordering except deterministic tie-breaks. Tapping a word shows its count. Analysis helpers (prompt-echo, themes, categories): space-src/analysis.ts + data.ts, verbatim.

## 6. Design tokens

space-src/theme.css verbatim: calm cream background, one pink accent, large readable type, per-section hues, 140–160ms transitions, no keyframe animation, prefers-reduced-motion honoured, mobile overflow 0px. Accent colour 3–5% of screen.

## 7. Configuration

config.json (from ssot/config.example.json): person name, host persona, timezone, schedule times (six daytime interrupts, night-before, evening-after), skill/answers paths, Space slug. flow_runner.py, flow/registry.py, and the scripts read config.json when present (else ssot/config.example.json): timezone, timezone_label, schedule times, and paths drive the runner and generated schedule. Question content and slots live in ssot/registry.json with schedule content removed; counts derive from the registry. Legacy answer files remain readable through dual-read timestamp parsing.

## 8. Embedded files in the tech tab

Embed SKILL.md, questions.json, flow_runner.py, setup.html byte-exact (hashes in INSTALL.md / setup.html manifest) and offer setup.html as a download. Regenerate with `python3 scripts/mirror_setup.py` after any change; `--check-only` must print ok true. A stale embed is a failed build.

## 9. Verification checklist (report every item)

1. First viewport phone + desktop: date, greeting, exact next question, progress, exactly one solid-pink button; no technical terms visible.
2. "the tech stuff" tab contains all technical terms, embedded files byte-exact (hashes match), download works.
3. Phone nav Today · Patterns · More; progress visible, not truncated.
4. Default open phase = next unanswered question's phase.
5. Saving an answer persists; reload shows it; blank shows "blank is data, not failure"; no streak anywhere; cumulative total shown.
6. Word cloud: top word = most frequent word in saved answers (show counts), sizes monotonic in frequency, no overlaps, largest centred.
7. Attribution to Dan Koe and Ariana Pineda visible on surface and in tech tab.
8. No example-person values anywhere (name, timezone, paths, slug) unless they are also yours.
9. Mobile overflow 0px, no console errors, reduced-motion honoured.
10. Existing answers preserved across rebuilds (count before = count after).

Anything failing: say so in the report, name the item, do not approximate silently.

## 10. Honest limits of this description

This rebuilds the system and design faithfully; it will not be pixel-identical to the original App.tsx (3,178 lines, specified not copied), and host art will differ because it is yours. Concepts/Evidence copy comes from data.ts in the bundle. If your Muse platform has no Space/app builder, build the same structure as a single self-contained HTML page with local storage implementing §4 actions as functions — the design and data contracts are identical.
