# Space design (draft)

**What this is:** the design of the companion Space: its pages, words, colors and behavior.
**Why it exists:** a page built from memory drifts, and a written design does not.
**Benefits:** anyone can build the same Space from this folder alone.
**How to use it:** read it next to `docs/3-reference/data-contract.md`, then follow `docs/2-how-to/build-your-space.md`.
**One next step:** open `docs/2-how-to/build-your-space.md` and paste its prompt to your assistant.

Extracted 2026-12-24 (ET) from live Space source
`~/workspace/ts-spaces/fix-your-life-in-1-day/` (live version marker `v20`;
redesigned P1–P6 on Dec 24). No Space edits were made. Companion files in this
folder: `wordCloud.ts` and `analysis.ts` (verbatim source), `data.ts` and
`theme.css` (verbatim, because `analysis.ts` imports `QUESTIONS`/`THEMES` from
`data.ts` and the cloud measures text in the theme's typeface), and
`docs/3-reference/data-contract.md` (schema, actions, canonical keys).

<!-- fill Attribution (keep everywhere): adapted from **Dan Koe**, "{{launch.article_title}}" ({{launch.letter_url}} ; {{launch.x_post_url}}), via **Ariana Pineda's** Instagram breakdown ({{launch.breakdown_url}}). Wording is an adaptation, not Dan Koe verbatim. The Space links all three sources (`SOURCE_REFERENCES` in `data.ts`). -->
Attribution (keep everywhere): adapted from **Dan Koe**, "How to fix your entire life in 1 day" (https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1 ; https://x.com/thedankoe/status/2010751592346030461), via **Ariana Pineda's** Instagram breakdown (https://www.instagram.com/share/BAgcXOvWs7). Wording is an adaptation, not Dan Koe verbatim. The Space links all three sources (`SOURCE_REFERENCES` in `data.ts`).
<!-- /fill -->

## 1. Stack and file map

- TypeScript Space: React 19.2.5 client, server actions via `@hatch/space-sdk`,
  Drizzle ORM 0.45.2 over SQLite (`app.db`), zod 4.4.3 validation,
  @tanstack/react-query 5.100.10, recharts 2.15.3 (Patterns line/bar charts),
  Tailwind CSS 4.1.13 + tailwindcss-safe-area. Package manager bun 1.3.10.
  No d3-cloud package and no CDN: the layout algorithm is implemented in-page
  (see §6).
- `client/src/App.tsx` — 3,178 lines, the whole UI (see component map §3).
- `client/src/data.ts` — 854 lines: `QUESTIONS` (27, exact prompts/hints/rows),
  `SECTIONS`, `CLOUD_CATEGORIES` (14), `COLOR_SYSTEM`, `CONCEPTS` (7 ideas),
  `THEMES` (6, with stem lists), `ARTICLE_ARC`, `IDENTITY_CYCLE`, `STAGES` (9),
  `EXTRA_PROMPTS`, `EVIDENCE` (4 cards), `SOURCE_REFERENCES`, `CHAT_THREAD`.
- `client/src/analysis.ts` — 601 lines, deterministic counting (see §5).
- `client/src/wordCloud.ts` — 205 lines, d3-cloud layout (see §6).
- `client/src/theme.css` — 128 lines, design tokens (see §7).
- `client/src/flowSkill.ts` — 451 lines (127,728 bytes): embedded Get What You
  Want flow skill bundle (`SKILL_MD`, `QUESTIONS_JSON`, `FLOW_RUNNER_PY`,
  `SETUP_HTML`, `FLOW_PHASES`, `downloadSetupHtml`) served from the tech tab.
  Not copied into this extract; it is a generated embed of the skill, whose
  canonical home is the skill folder. Flagged as a gap for bundle completeness.
- `client/src/api.ts` — 20 lines, typed RPC client (see docs/3-reference/data-contract.md).
- `server/src/actions.ts` (152 lines), `server/src/schema.ts` (19 lines),
  `drizzle/` migrations 0001–0003. See docs/3-reference/data-contract.md.
- Assets: `rel8r-me-logo.webp`, `rel8r-cast-cafe.webp`, `milo-anxious.webp`
  (host portrait + Rel8r cast). Not copied; binary brand assets.

## 2. Information architecture (post-Dec-24 ADHD pass)

Tabs (`type Tab = "today" | "patterns" | "concepts" | "evidence" | "tech"`),
default `today`. All technical terms live behind one tab labeled **"the tech
stuff"**; the daily surface keeps one plain sentence plus the attribution line.

- **Phone nav (below `lg`): Today · Patterns · More.** More expands to
  concepts, evidence, history, the tech stuff. Nothing is hidden, just one tap
  deeper. Desktop gets the full left rail (252px): wordmark "what you want.",
  host card, mono-capped nav groups (Today: answer today / your patterns,
  with count badges; You: concepts / evidence / the tech stuff; Archive:
  history, badge = days logged), footer with online dot, last-answer date,
  REL8R logo + <!-- fill {{launch.products.rel8r.where}} -->rel8r.me<!-- /fill -->.
- **Ticker strip** above everything: tagline left ("Your words, kept" on phone;
  "Your life, measured by the words you keep · reviewed daily" wider), today's
  progress right ("N of 27 answered today") — never hidden or truncated.
- **First viewport, one job** (`TodayHero`): long date + a "<host> hosting" mono
  label; serif headline "one ordinary *Tuesday* at a time."; one-line host
  greeting (time-of-day variants, French tappable to English); **Next** line
  naming the exact next unanswered question verbatim (with its time for daytime
  interrupts); progress "N of 27 answered today" + "M answers all time" with a
  progress bar; **ONE solid-pink CTA** ("Answer the next question", or "See
  patterns" when today is complete) whose label matches the Next line; then one
  plain paragraph: questions kept in a file so they never change, attribution,
  27-vs-30 reconciliation, and a "the tech stuff" link-button.
  **Solid pink means go: the CTA and the progress bar are the only solid pink
  on the surface** (`--pink-hot: #c2185b`; `.btn-pink`).
- CTA behavior (`goNext`): opens the phase holding the next question, resets
  date to today, scrolls the field (`q-{today}-{key}`) to center and focuses
  it. If all 27 answered, goes to Patterns.
- **Default phase = next unanswered.** `openSection` starts `null`; the open
  phase resolves to the section of the first unanswered question for the
  selected date (position truth from data, never the clock's guess), falling
  back to `evening` when the day is complete. Changing date resets to `null`.
- **Today form** (`TodayView`): date nav (prev/next day, date input capped at
  today, "Today" reset), phase spine (3 cards: morning/daytime/evening with
  done-of-total and tone-colored mini progress), one open phase at a time with
  its blurb, question cards (`AnswerField`: category-hue top border, tinted
  background when saved, time chip for daytime, hint, textarea rows from data,
  save on blur or explicit button, status line "Saved ✓ / Unsaved / Blank for
  now — blank is data, not failure").
- **Current lens below the form** (off the answer path): latest
  `eve_vision_sentence` ("Building toward"), `eve_anti_sentence` ("Refusing"),
  `eve_enemy` ("The enemy"), `eve_lens_daily` ("Daily lever"), each with its
  date; shown only if at least one exists. Cast figure (Rel8r café art +
  caption) below that.
- **Patterns** (§4–§6): stats dashboard first, then prompt-echo control, word
  clouds by category, steering-loop explainer, emerging themes, chart of
  progress, insights, answers-per-day chart, history (per-day list, edit-day
  jumps to Today, delete-day with confirm).
- **Concepts**: the 7 ideas (Roman numerals I–VII) with plain-language summary,
  "so what" mapping to questions, evidence grade
  (supported/plausible/untested) + note; article arc, identity cycle, 9 stages,
  extra prompts.
- **Evidence**: 4 cards (mental contrasting, implementation intentions,
  self-monitoring, the original article) with claim, numbers, caveat, mapping,
  source link.
- **The tech stuff** (`TechView` + `SkillSection`): skill banner and
  self-contained setup download, what/why/how/next, the three surfaces, file
  names, keys, versions, copy-paste blocks, `FEATURE_SET` technical-term
  definitions (deterministic session state machine, stratified word cloud,
  prompt-priming control, per-prompt stopword removal, question-wording
  contamination, emerging-theme categorization, chart of progress), and a
  copy-ready Muse post (`MUSE_POST`).

## 3. App.tsx component map (3,178 lines)

`App` (state: tab, date, openSection; one `listAnswers({limit:5000})` query;
`normalizeAnswers`; next-question derivation) · `Rail` (phone bar + desktop
rail) · `Rel8rLogo` · `Fr`/`FrenchText` (tappable French→English, dictionary
`FRENCH_TRANSLATIONS`, longest-phrase-first) · `HostNote` · `Rel8rEasterEgg`
(footer logo art) · `TodayHero` · `StatsDashboard` · `CastFigure` · `TechView`
· `SkillSection` · `TodayView` · `QuestionList` · `AnswerField` · `WordCloud`
· `PatternsView` · `ThemeCard` · `Tile` · `History` · `ConceptsView` ·
`EvidenceView`. Constants: `FIELDS` (action field metadata macro),
`TONE_COLOR`/`TONE_LABEL`, `FEATURE_SET`, `MUSE_POST`, `EVIDENCE_BADGE`.

Voice: your host (Parlez-vous French Gay — sass, French lines, nobody shamed,
blank is data). Every French phrase taps to English (dotted gold underline).
Amnesiac protocol: the page self-announces what/why/how/next in plain language;
technical vocabulary is quarantined in the tech tab.

## 4. Patterns / stats definitions

All counts are deterministic over saved answers, prompt-echo control **on**
unless the raw toggle is flipped (§5). **Cumulative, not streak**: nothing
resets; a quiet day takes nothing away. (`analysis.ts` still exports a
`streak()` helper, but the Dec-24 UI does not surface a streak; cumulative
counts replaced it.)

`StatsDashboard` (top of Patterns; relocated off the answer path Dec 24) —
nine KPI tiles:

1. **Cumulative answers** = total normalized answer rows (foot: "+N today").
2. **Answered today** = rows with `entryDate = today`, of 27.
3. **Days logged** = distinct `entryDate` count.
4. **Vision share** = `visionWords / (visionWords + painWords)` %, where word
   counts are counted tokens (§5) in answers whose question tone is `vision`
   vs `pain` (`dayRows`); "—" when denominator is 0.
5. **Toward the life you want** = latest `cumulativeToward` from
   `themeDayRows`: cumulative (vision + agency themed words) / (all themed
   words) %, rounded.
6. **Answers per logged day** = total answers / days logged, 1 decimal.
7. **Most-repeated word** = top of pooled `wordStats` (count, days present).
8. **Counted words** = sum of counted tokens across all answers.
9. **Prompt echoes refused** = `promptEchoStats().total` (§5).

Plus: **answers — last 30 days** bar chart (hand-rolled divs; height ∝ count /
max day; last two logged days highlighted gold-edge, others ink, empty days
hairline stubs; aria-label + per-bar title) and **toward the life you want —
so far** steering summary (same cumulative % as tile 5, in prose).

`PatternsView` sections, in order:

- **StatsDashboard** (above). Empty state when no answers.
- **Prompt-echo control**: explanation, On/Off toggle ("Include prompt words
  (raw)"), audit line: total echoes across N of M answers + top-12 echo words
  with counts. The toggle drives `countOpts` for every Patterns computation.
- **Tiles row**: Days logged; Answers per logged day; Answers all time
  (sub "cumulative, always"); Vision share of words.
- **Word clouds by category** (§6): color-mode toggle (category / theme /
  phase), at-a-glance category cards grouped by phase (answers, days, top-5
  words; tap to open), pooled "all" option, selected category cloud (top 60
  words), per-category echo audit, tap-a-word occurrence list (last 12 answers
  in category containing the word, with prompt + snippet; pooled count shown
  for contrast).
- **Progress, measured the article's way**: steering loop (goal → act → sense
  → compare → act again) + latest cumulative toward %.
- **Emerging themes**: six `ThemeCard`s ranked by rising share
  (`deltaPoints`), each with count, share, days, recent-vs-prior, top-8 exact
  matched words as chips (auditable), tap to read occurrences in context
  (`themeOccurrences`, latest 8).
- **Chart of progress** (recharts `LineChart`): `towardShare` per day (solid
  teal #0f766e) and `cumulativeToward` running total (dashed blue #0369a1),
  y 0–100%. Below: **theme mix, day by day** stacked bars (`BarChart`, one
  stack segment per theme in theme color).
- **Insights**: most-repeated word (+ dominant tone), vision share, fastest
  rising theme, orientation %, counted words/answers/days, rising/fading words
  (`wordShifts`: recent vs prior window of `min(7, floor(days/2))` logged
  days, needs ≥4 logged days; per-answer presence, not raw frequency; top 6
  each), **words that travel together** (`coOccurrences`: same-day pairs among
  top-40 words, ≥2 days, top 8).
- **Answers per day** (recharts stacked `BarChart` from `dayRows`: morning
  #c2410c, daytime #a86a00, evening #5b5bd6; gaps are unlogged days — note
  `dayRows` only emits dates that have answers).
- **History**: per-day answer list, edit (jump to Today on that date),
  delete day (`deleteDay`, confirm step).

## 5. Analysis engine (`analysis.ts`, 601 lines — verbatim in this extract)

Deterministic counting of the user's actual words; no model, no invented
scores. Stored answers are never altered; analysis only decides what counts.

- **Normalization**: `canonicalKey`/`normalizeAnswers` (legacy aliases, section
  repair, canonical-row-wins dedupe, sort) — see docs/3-reference/data-contract.md §4.
- **Tokenize**: strips logging wrappers first (leading "Lyric synthesis, not
  <person> verbatim:" prefix; any `[...]` bracketed marker such as scheduled/
  logged timestamps), lowercases, removes apostrophes, splits on
  `[^a-z0-9]+`, drops tokens <3 chars, pure numbers, and a ~230-word stopword
  list (function words plus journaling fillers: thing/stuff/day/today/feel/
  think/going/gonna/maybe/always/never/umm/yeah/okay…).
- **Prompt-echo control** (the core method): per question, the echo set is the
  stems of every content word in `group + prompt + hint`. A counted token is
  set aside **per answer** if its stem is in that question's echo set. The same
  word counts in any other answer where it is volunteered unprompted ("dead"
  set aside at 9:00 p.m., counted in a morning anti-vision). Default on
  everywhere; `CountOptions.controlPromptEchoes = false` gives raw counts.
  `promptEchoStats` is the audit trail (total, answers affected, top 12 with
  day sets). UI shows exactly what was set aside, raw view one tap away.
- **Stemming** (`stemWord`): conservative stem-equality, no fuzzy prefix
  matching. Whole-family rules first (self/myself/yourself…→`self`;
  safe/safely/safer/safest/safety→`safe`; alive/aliveness; dead/deadly;
  lens/lenses; life/lives; live/lived/living; complain*; belie f/ve family;
  dissatisf*; scar*; lazy/laziness; built→build), then up to 3 rounds of suffix
  stripping (`-ies→y`; `-tion/-sion→t`; `-ness/-ment/-ance/-ence/-able/-ible/
  -less`; `-ing/-ity/-ful/-ous/-ive/-ant/-ent/-est`; `-ed/-ly/-al/-er`;
  `-es`; `-s`; `-e`) with minimum-stem guards and doubled-consonant undo
  (running→run, but falling→fall). Unifies avoiding/avoided/avoidance,
  protection/protected/protecting, embarrassing/embarrassed, complaint/complain.
- **Word stats** (`wordStats`): per word — count, day set, per-tone counts,
  dominant tone; sorted count desc, alphabetical tie-break. Runs pooled or
  over a category's answers (stratified clouds).
- **Day rows** (`dayRows`): per date — answered, morning/daytime/evening
  counts, pain/vision/total counted words.
- **Word shifts** (`wordShifts`): recent vs prior logged-day windows (see §4).
- **Co-occurrences** (`coOccurrences`): same-day word pairs (see §4).
- **Themes** (`themeOfWord`, `themeStats`, `themeDayRows`,
  `themeOccurrences`): six article-orientation themes in `data.ts` `THEMES` —
  identity (Ideas I+III, #5b5bd6), avoidance/hidden goal (II, #a86a00),
  protection/fear (III, #8b46c7), pain & anti-vision (VI morning, #c2410c),
  vision/aliveness/safety (VI + 9 p.m., #0f766e), agency/steering/game
  (V+VII, #0369a1). A word belongs to the **first** theme (in that order) whose
  stem list has a prefix of the word (`word.startsWith(stem)`); stem lists are
  in `data.ts` and the matched words are always shown, so categorization is
  auditable. `themeStats`: count, days, share of themed words %, top-8 words,
  recent/prior counts and share delta in percentage points (window
  `min(7, floor(days/2))`, null under 4 logged days). `themeDayRows`: per-day
  theme counts, `towardShare` = (vision+agency)/themed that day,
  `cumulativeToward` = same ratio cumulative through that day; null when no
  themed words. Caveat stated in UI: a word can mean opposite things in
  different answers ("safe" as vision, "safer" as hiding) — always offer the
  answer in context.
- **Dates**: `isoOf`, `shiftDate`, `shortDate`, `longDate`, `streak` (exported,
  not surfaced post-Dec-24).

## 6. Word cloud (`wordCloud.ts`, 205 lines — verbatim in this extract)

Real d3-cloud algorithm (Jason Davies) implemented in-page — no package, no
CDN, Space stays self-contained. Faithful points and the one simplification:

- Words placed **largest first** (highest frequency; alphabetical only breaks
  exact ties, for determinism). Most frequent word centered; each next word
  spirals outward (Archimedean spiral, radius = 1.9·t px, ellipse factors
  1.4× horizontal / 0.8× vertical) to the first non-colliding spot, so position
  encodes frequency too. Rotation 0 for every word (readability).
- Font size ∝ √count (d3.scaleSqrt, domain [0, maxCount]), floored at
  `MIN_SIZE = 12px`; effective max shrinks for rare corpora
  (`maxSize·√(max/(max+3))`) so a once-written top word doesn't render at
  headline size. `maxSize = clamp(width·0.135, 32, 58)`. Equal counts, equal
  sizes; size monotonic in count. If the widest word can't fit, all sizes scale
  down by one factor, preserving ordering.
- Collision uses bounding boxes (2px gap, 6px padding folded in) instead of
  d3-cloud's per-glyph sprite bitmap: packs slightly less tightly, can never
  overlap. Spiral start angle from seeded PRNG (mulberry32, seed `0x9e3779b9`)
  instead of random: same words + width ⇒ identical layout. Spiral cap
  t < 400; fallback stacks below rather than dropping/overlapping a word.
- Text measured with canvas in the real typeface (Newsreader 600, matching
  `.font-display`); non-browser fallback ≈0.5em average glyph. The React
  `WordCloud` component re-lays-out on container resize (ResizeObserver) and
  once webfonts arrive (`document.fonts.ready`); words are buttons (tap →
  occurrences), DOM order = frequency order for screen readers.
- **Stratified (faceted) clouds**: `wordStats` run per prompt category, not
  pooled, so each cloud is conditional on its question; echo control applies
  inside each category per answer. Top 60 words rendered per cloud. A pooled
  "all categories" cloud exists for the overall picture. Default selected
  category: `avoiding`. Color modes: category hue (deeper = more frequent,
  `hueWord`), theme color, or phase/tone color.

### Cloud categories (14, `CLOUD_CATEGORIES` in `data.ts`)

| id | Label | Phase | Hue | Question keys |
|---|---|---|---|---|
| `pain` | The pain | Morning | 8 red-orange | pain_tolerate, pain_complaints, pain_behavior, pain_truth |
| `anti_future` | Anti-vision future | Morning | 348 crimson | anti_5y, anti_10y, anti_end, anti_person |
| `identity_cost` | Identity & protection (morning) | Morning | 275 violet | anti_identity, anti_embarrassing, anti_protecting |
| `vision_future` | Vision future | Morning | 168 teal-green | vision_tuesday, vision_week |
| `avoiding` | 11:00 a.m. — Avoiding | Daytime | 42 amber | day_1100 |
| `filmed` | 1:30 p.m. — Filmed: what I want | Daytime | 36 gold-orange | day_1330 |
| `toward` | 3:15 p.m. — Hate or want | Daytime | 28 orange | day_1515 |
| `pretending` | 5:00 p.m. — Pretending | Daytime | 20 burnt orange | day_1700 |
| `protection_day` | 7:30 p.m. — Identity protection | Daytime | 275 violet | day_1930 |
| `alive_dead` | 9:00 p.m. — Alive / dead | Daytime | 200 sky blue | day_2100 |
| `stuck_enemy` | Stuck & the enemy | Evening | 252 indigo | eve_stuck, eve_enemy |
| `anti_sentence` | Anti-vision sentence | Evening | 348 crimson | eve_anti_sentence |
| `vision_sentence` | Vision sentence | Evening | 168 teal-green | eve_vision_sentence |
| `lenses` | Lenses & constraints | Evening | 222 blue | eve_lens_year, eve_lens_month, eve_lens_daily, eve_constraints |

The six daytime interrupts each get their own cloud (each asks a different
thing). Every one of the 27 keys belongs to exactly one category. A category's
hue colors its questions in Today (card top border, saved tint, time chip) and
its cloud in Patterns — color is a label, never decoration that changes meaning
between pages; hue is never the only signal (text labels always present).

Color-system rules (`COLOR_SYSTEM`): complementary futures (anti-vision
crimson 348° vs vision teal-green 168°, exactly opposite; evening sentences
reuse them); warm arc for discomfort (hues 8–42°); daylight cooling (amber
11:00 → orange 17:00 → violet 19:30 → blue night); one concept one color
(identity protection violet 275° morning and 19:30). Hue helpers: `hueText`
= `hsl(h 72% 30%)`, `hueTint` = `hsl(h 65% 90%)`, `hueSolid` = `hsl(h 78% 40%)`,
`hueWord(h, strength)` lightness 48→26% as strength 0→1.

## 7. Design tokens (`theme.css`, 128 lines — verbatim in this extract)

Dating-web editorial system (opendesigner.io dating-web template, adapted
2026-12-23): a Sunday-paper column rendered as software. Cream paper in both
appearances (`color-scheme: light` only). Radius 3px, no shadows (hairline
borders instead).

- Type: `--font-display`/`--font-serifline`/`--font-accent` Newsreader (serif;
  headlines, KPI numerals, cloud words); `--font-headline`/`--font-body`
  Nunito Sans (answer text, forms); `--font-mono` IBM Plex Mono (labels,
  ticker, captions, buttons — spaced caps). Scale xs 12px … 5xl 48px with
  matched line-heights. `.mono-label` 10.5px/0.16em uppercase; `.kpi-num`
  Newsreader 600 tabular numerals; `.serif-line` italic Newsreader.
- Paper/ink: `--bg #f1e9d7`, `--surface #f7f1e2`, `--surface-alt #e9dec7`,
  `--text #1e1a14`, `--dim #6d604e`, `--border #cfc0a2`, `--hairline #ddd0b4`,
  `--cream-paper #fffaf0` (inputs), placeholder `#9a8b72`.
- Accent: `--accent`/`--pink-hot`/`--pink-soft`/`--rel8r-pink #c2185b`
  (Rel8r pink deepened to print on paper), `--pink-bubble #d6336c`,
  `--pink-magenta #a4133c` (CTA hover), `--on-accent #fff8ee`. Solid pink only
  on the primary CTA + progress bar (first-viewport rule); the "8" in the
  REL8R wordmark is pink text.
- Gold: `--gold #8a5a12`, `--gold-edge`/`--gold-specular #b57526`,
  `--gold-deep #6d3e0e` (focus rings, French dotted underline, highlights).
  `--green #2e6b34`, `--red #b03a22`.
- Tone pairs: `--pain hsl(8 72% 38%)`/`--pain-bg hsl(8 70% 90%)`;
  `--vision hsl(168 72% 26%)`/`--vision-bg hsl(168 55% 88%)`;
  `--daytime hsl(36 85% 32%)`/`--daytime-bg hsl(42 80% 88%)`;
  `--evening hsl(252 55% 42%)`/`--evening-bg hsl(252 60% 91%)`.
- Components: `.btn-pink` (solid pink, mono caps), `.btn-ink`, `.btn-ghost`,
  `.rail-item`/`.rail-badge`, `.tab-btn`, `.chip-toggle` (pressed = ink fill),
  `.stage-panel`, `.gold-chassis-panel` (3px ink top border), `.cream-note`,
  `.art-frame`, `.answer-card`, `.fr-tap` (tappable French), `.rel8r-logo`.
  Focus-visible 2px gold-deep outline; `prefers-reduced-motion` kills
  transitions; buttons min-height 2.25rem; recharts tooltip restyled to paper.

## 8. Known gaps / honesty notes

- Answer count (110, latest ID 118) is parent-provided, **not verified** in
  this extract: the Space `AGENTS.md` forbids sqlite/scripts against `app.db`,
  and only `artifact.restore` was available to this subagent (no artifact
  inspect/data tool loaded). No live UI screenshot was taken; UI description is
  from source read this turn.
- `flowSkill.ts` (embedded skill bundle) and the three `.webp` brand assets
  were not copied; `App.tsx` itself was specified, not copied (3,178 lines;
  task asked for wordCloud/analysis source + spec). A full rebuild needs
  App.tsx or a reimplementation from §2–§4 + `data.ts`.
- `analysis.ts` is not standalone: it imports `QUESTIONS`, `THEMES`, `ThemeId`,
  `Tone` from `./data` (hence `data.ts` included). `wordCloud.ts` is standalone.
- Personalization is hard-coded for one person (name, host, pet,
  Coach Hype, chat-thread link, French voice). A product bundle needs a
  de-personalization pass; none was done here.
- `streak()` remains exported but unused by the Dec-24 UI; cumulative counts
  are the product rule.
