// What this is: the question set and cards for the optional web page.
// Why it exists: the page needs the same keys as the registry.
// Benefits: drift from the registry is checked by program.
// How to use it: the Space page imports it; ssot/registry.json stays the source.
// One next step: run `python3 flow/space_mirror.py --check`.
//
// Question set, concept refresher, and evidence cards.
//
// Questions follow the protocol the person discussed in the thread: morning
// psychological excavation (pain → anti-vision → vision), six timed daytime
// interrupts, and evening synthesis with lenses. Concept summaries are
// paraphrased in plain language; the article itself is linked, not copied.

// The chat thread this Space is parked with (supplied in the 2026-12-16 edit
// brief). Shown as a visible link at the top of the page so the Space and its
// conversation stay paired.
export const CHAT_THREAD = {
  name: "Version You Best",
  id: "7822d2e3-2e85-4fb8-8096-7642a40ed674",
  url: "hatch://chat/7822d2e3-2e85-4fb8-8096-7642a40ed674",
};

// Point of reference for the system we're building — Ariana Pineda's
// Instagram breakdown and the Dan Koe article it references. Referenced,
// not summarized. Same attribution the Get What You Want flow skill
// carries (client/src/flowSkill.ts): adapted from Dan Koe, via Ariana
// Pineda; wording is an adaptation, not Dan Koe verbatim.
export const SOURCE_REFERENCES: { label: string; url: string }[] = [
  {
    label: "Ariana Pineda — Instagram breakdown",
    url: "https://www.instagram.com/share/BAgcXOvWs7",
  },
  {
    label: "Dan Koe article — “How to Fix Your Entire Life in 1 Day” (X)",
    url: "https://x.com/thedankoe/status/2010751592346030461",
  },
  {
    label: "Dan Koe letter — “How to Fix Your Entire Life in 1 Day”",
    url: "https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1",
  },
];

export type Section = "morning" | "daytime" | "evening";
export type Tone = "pain" | "vision" | "daytime" | "evening";

// Canonical question keys. Must match QUESTION_SECTIONS in
// server/src/actions.ts exactly — saveAnswer rejects anything else.
export type QuestionKey =
  | "pain_tolerate"
  | "pain_complaints"
  | "pain_behavior"
  | "pain_truth"
  | "anti_5y"
  | "anti_10y"
  | "anti_end"
  | "anti_person"
  | "anti_identity"
  | "anti_embarrassing"
  | "anti_protecting"
  | "vision_tuesday"
  | "vision_week"
  | "day_1100"
  | "day_1330"
  | "day_1515"
  | "day_1700"
  | "day_1930"
  | "day_2100"
  | "eve_stuck"
  | "eve_enemy"
  | "eve_anti_sentence"
  | "eve_vision_sentence"
  | "eve_lens_year"
  | "eve_lens_month"
  | "eve_lens_daily"
  | "eve_constraints";

export interface Question {
  key: QuestionKey;
  section: Section;
  group: string;
  tone: Tone;
  time?: string;
  prompt: string;
  hint?: string;
  rows?: number;
}

export const QUESTIONS: Question[] = [
  // ---- Morning: psychological excavation ----
  {
    key: "pain_tolerate",
    section: "morning",
    group: "The pain",
    tone: "pain",
    prompt: "What dull, persistent dissatisfaction have you learned to tolerate?",
    hint: "Not the deep suffering — the thing you've just learned to live with. If you don't hate it, you'll tolerate it.",
  },
  {
    key: "pain_complaints",
    section: "morning",
    group: "The pain",
    tone: "pain",
    prompt: "What do you complain about repeatedly but never change? Your 3 most-voiced complaints of the past year.",
    rows: 3,
  },
  {
    key: "pain_behavior",
    section: "morning",
    group: "The pain",
    tone: "pain",
    prompt: "For each complaint: what would someone watching your behavior — not your words — conclude you actually want?",
  },
  {
    key: "pain_truth",
    section: "morning",
    group: "The pain",
    tone: "pain",
    prompt: "What truth about your current life would be unbearable to admit to someone you deeply respect?",
  },
  {
    key: "anti_5y",
    section: "morning",
    group: "The anti-vision",
    tone: "pain",
    prompt: "If nothing changes for 5 years, describe an average Tuesday.",
    hint: "“Tuesday” just means an ordinary day — not a highlight, not a holiday. Where do you wake up? What does your body feel like? First thought? Who's around? 9-to-6? How do you feel at 10 p.m.?",
    rows: 4,
  },
  {
    key: "anti_10y",
    section: "morning",
    group: "The anti-vision",
    tone: "pain",
    prompt: "Now 10 years of nothing changing. What did you miss? Which doors closed? Who gave up on you? What's said about you when you're not in the room?",
    rows: 4,
  },
  {
    key: "anti_end",
    section: "morning",
    group: "The anti-vision",
    tone: "pain",
    prompt: "End of life, the safe version, pattern never broken. What was the cost? What did you never let yourself feel, try, or become?",
    rows: 3,
  },
  {
    key: "anti_person",
    section: "morning",
    group: "The anti-vision",
    tone: "pain",
    prompt: "Who is already living that future — 5, 10, 20 years down the same track? What do you feel imagining you become them?",
  },
  {
    key: "anti_identity",
    section: "morning",
    group: "The anti-vision",
    tone: "pain",
    prompt: "What identity would you have to give up to change? What does it cost you socially to stop being that person?",
  },
  {
    key: "anti_embarrassing",
    section: "morning",
    group: "The anti-vision",
    tone: "pain",
    prompt:
      "What is the most embarrassing reason you have for not changing — the reason that sounds weak, scared, or lazy rather than reasonable?",
    rows: 3,
  },
  {
    key: "anti_protecting",
    section: "morning",
    group: "The anti-vision",
    tone: "pain",
    prompt:
      "If your behavior is self-protection, what is being protected, and what does that protection cost you?",
    rows: 3,
  },
  {
    key: "vision_tuesday",
    section: "morning",
    group: "The vision",
    tone: "vision",
    prompt: "Forget practicality. Snap your fingers — a different life in 3 years. What's an average Tuesday, in the same detail?",
    hint: "Same ordinary-day test, other direction: wake up where, body feels how, who's around, 9-to-6, 10 p.m. feeling.",
    rows: 4,
  },
  {
    key: "vision_week",
    section: "morning",
    group: "The vision",
    tone: "vision",
    prompt:
      "What belief about yourself would make that Tuesday feel natural, in the form “I am the type of person who…”, and what is one thing you would do this week if you already were that person?",
    rows: 3,
  },

  // ---- Daytime: interrupt autopilot (the six timed questions) ----
  {
    key: "day_1100",
    section: "daytime",
    group: "Interrupt autopilot",
    tone: "daytime",
    time: "11:00 a.m.",
    prompt: "What am I avoiding right now by doing what I'm doing?",
    rows: 2,
  },
  {
    key: "day_1330",
    section: "daytime",
    group: "Interrupt autopilot",
    tone: "daytime",
    time: "1:30 p.m.",
    prompt: "If someone filmed the last 2 hours, what would they conclude I want?",
    rows: 2,
  },
  {
    key: "day_1515",
    section: "daytime",
    group: "Interrupt autopilot",
    tone: "daytime",
    time: "3:15 p.m.",
    prompt: "Am I moving toward the life I hate or the life I want?",
    rows: 2,
  },
  {
    key: "day_1700",
    section: "daytime",
    group: "Interrupt autopilot",
    tone: "daytime",
    time: "5:00 p.m.",
    prompt: "What's the most important thing I'm pretending isn't important?",
    rows: 2,
  },
  {
    key: "day_1930",
    section: "daytime",
    group: "Interrupt autopilot",
    tone: "daytime",
    time: "7:30 p.m.",
    prompt: "What did I do today out of identity protection rather than genuine desire?",
    rows: 2,
  },
  {
    key: "day_2100",
    section: "daytime",
    group: "Interrupt autopilot",
    tone: "daytime",
    time: "9:00 p.m.",
    prompt: "When did I feel most alive today? Most dead?",
    rows: 2,
  },

  // ---- Evening: synthesize ----
  {
    key: "eve_stuck",
    section: "evening",
    group: "Synthesize",
    tone: "evening",
    prompt: "After today, what feels most true about why you've been stuck?",
    rows: 3,
  },
  {
    key: "eve_enemy",
    section: "evening",
    group: "Synthesize",
    tone: "evening",
    prompt: "Name the actual enemy — not circumstances, not people. The internal pattern or belief running the show.",
    rows: 2,
  },
  {
    key: "eve_anti_sentence",
    section: "evening",
    group: "Synthesize",
    tone: "pain",
    prompt: "Anti-vision, one sentence: what you refuse to let your life become. It should make you feel something.",
    rows: 2,
  },
  {
    key: "eve_vision_sentence",
    section: "evening",
    group: "Synthesize",
    tone: "vision",
    prompt: "Vision, one sentence: what you're building toward, knowing it will evolve. Your vision MVP.",
    rows: 2,
  },
  {
    key: "eve_lens_year",
    section: "evening",
    group: "The lenses",
    tone: "evening",
    prompt: "1-year lens: what would have to be true in one year to know you broke the pattern?",
    rows: 2,
  },
  {
    key: "eve_lens_month",
    section: "evening",
    group: "The lenses",
    tone: "evening",
    prompt: "1-month lens: what do you need to learn, what skills to acquire, what can you build that moves you toward the 1-year lens?",
    rows: 2,
  },
  {
    key: "eve_lens_daily",
    section: "evening",
    group: "The lenses",
    tone: "vision",
    prompt: "Daily lever: the priority, needle-moving task for tomorrow.",
    hint: "Strongest form is if–then: “If [specific moment], then I will [tiny first action].” Example shape only — your words go here.",
    rows: 2,
  },
  {
    key: "eve_constraints",
    section: "evening",
    group: "The lenses",
    tone: "evening",
    prompt: "Constraints: what are you not willing to sacrifice to achieve the vision?",
    rows: 2,
  },
];

export const SECTIONS: { id: Section; title: string; when: string; blurb: string }[] = [
  {
    id: "morning",
    title: "Morning — psychological excavation",
    when: "≈7:30 a.m., morning walk · 15–30 min",
    blurb:
      "Pain first, then the anti-vision, then the vision — your assistant walks with you and sets the pace. Vérité, but make it kind. Full pass on day one; after that, revisit whichever answers changed. Any single answer counts — blank is data, not failure, chéri.",
  },
  {
    id: "daytime",
    title: "Daytime — interrupt autopilot",
    when: "Six alarms · one line each",
    blurb: "Short, friendly interrupts that break unconscious patterns while the day is still happening. Allez, une ligne — one line each, no essays, no judgment. Host's orders, gorgeous.",
  },
  {
    id: "evening",
    title: "Evening — synthesize",
    when: "Night · reread the day first",
    blurb:
      "Name the enemy, compress anti-vision and vision to one sentence each, then set the lenses: 1 year, 1 month, daily. Then rest — couch, chéri, you've earned it. On ferme la journée, sans se juger.",
  },
];

/* ---------------- Word clouds by category ----------------
 * A stratified (faceted) word cloud: instead of one pooled cloud over every
 * answer, the corpus is split by prompt category, so each cloud is
 * conditional on the question that produced it — what the person talks about
 * when asked about avoiding vs what he talks about when asked about the
 * future. Prompt-echo control applies inside each category, per answer:
 * "dead" is set aside in the 9:00 p.m. cloud because that question fed it,
 * but counts in the future clouds if he brings it there unprompted.
 * Categories are question groups with one shared context; the six daytime
 * interrupts each get their own cloud because each asks a different thing.
 */
export interface CloudCategory {
  id: string;
  label: string;
  phase: "Morning" | "Daytime" | "Evening";
  tone: Tone;
  /** HSL hue (0-360) for this category — the same hue colors its questions
   * in Today and its word cloud in Patterns, so a glance tells you which
   * question a cloud answers. See COLOR_SYSTEM below. */
  hue: number;
  hueName: string;
  questionKeys: QuestionKey[];
  /** What this cloud is about, in plain language. */
  context: string;
}

export const CLOUD_CATEGORIES: CloudCategory[] = [
  {
    id: "pain",
    label: "The pain",
    phase: "Morning",
    tone: "pain",
    hue: 8,
    hueName: "red-orange",
    questionKeys: ["pain_tolerate", "pain_complaints", "pain_behavior", "pain_truth"],
    context: "What you're tolerating, complaining about, and not admitting — now.",
  },
  {
    id: "anti_future",
    label: "Anti-vision future",
    phase: "Morning",
    tone: "pain",
    hue: 348,
    hueName: "crimson",
    questionKeys: ["anti_5y", "anti_10y", "anti_end", "anti_person"],
    context: "The future if nothing changes: 5 years, 10 years, end of life, and who is already living it.",
  },
  {
    id: "identity_cost",
    label: "Identity & protection (morning)",
    phase: "Morning",
    tone: "pain",
    hue: 275,
    hueName: "violet",
    questionKeys: ["anti_identity", "anti_embarrassing", "anti_protecting"],
    context: "What you'd have to give up, the embarrassing reason, and what self-protection costs.",
  },
  {
    id: "vision_future",
    label: "Vision future",
    phase: "Morning",
    tone: "vision",
    hue: 168,
    hueName: "teal-green",
    questionKeys: ["vision_tuesday", "vision_week"],
    context: "The future you want: an ordinary Tuesday in 3 years, and who you'd have to believe you are.",
  },
  {
    id: "avoiding",
    label: "11:00 a.m. — Avoiding",
    phase: "Daytime",
    tone: "daytime",
    hue: 42,
    hueName: "amber",
    questionKeys: ["day_1100"],
    context: "What you're avoiding right now by doing what you're doing.",
  },
  {
    id: "filmed",
    label: "1:30 p.m. — Filmed: what I want",
    phase: "Daytime",
    tone: "daytime",
    hue: 36,
    hueName: "gold-orange",
    questionKeys: ["day_1330"],
    context: "What someone filming the last 2 hours would conclude you actually want.",
  },
  {
    id: "toward",
    label: "3:15 p.m. — Hate or want",
    phase: "Daytime",
    tone: "daytime",
    hue: 28,
    hueName: "orange",
    questionKeys: ["day_1515"],
    context: "Whether you're moving toward the life you hate or the life you want.",
  },
  {
    id: "pretending",
    label: "5:00 p.m. — Pretending",
    phase: "Daytime",
    tone: "daytime",
    hue: 20,
    hueName: "burnt orange",
    questionKeys: ["day_1700"],
    context: "The most important thing you're pretending isn't important.",
  },
  {
    id: "protection_day",
    label: "7:30 p.m. — Identity protection",
    phase: "Daytime",
    tone: "daytime",
    hue: 275,
    hueName: "violet",
    questionKeys: ["day_1930"],
    context: "What you did today out of identity protection rather than genuine desire.",
  },
  {
    id: "alive_dead",
    label: "9:00 p.m. — Alive / dead",
    phase: "Daytime",
    tone: "daytime",
    hue: 200,
    hueName: "sky blue",
    questionKeys: ["day_2100"],
    context: "When you felt most alive today, and most dead. “Alive” and “dead” themselves are set aside here — the question fed them.",
  },
  {
    id: "stuck_enemy",
    label: "Stuck & the enemy",
    phase: "Evening",
    tone: "evening",
    hue: 252,
    hueName: "indigo",
    questionKeys: ["eve_stuck", "eve_enemy"],
    context: "Why you've been stuck, and the internal pattern running the show.",
  },
  {
    id: "anti_sentence",
    label: "Anti-vision sentence",
    phase: "Evening",
    tone: "pain",
    hue: 348,
    hueName: "crimson",
    questionKeys: ["eve_anti_sentence"],
    context: "One sentence: what you refuse to let your life become.",
  },
  {
    id: "vision_sentence",
    label: "Vision sentence",
    phase: "Evening",
    tone: "vision",
    hue: 168,
    hueName: "teal-green",
    questionKeys: ["eve_vision_sentence"],
    context: "One sentence: what you're building toward.",
  },
  {
    id: "lenses",
    label: "Lenses & constraints",
    phase: "Evening",
    tone: "evening",
    hue: 222,
    hueName: "blue",
    questionKeys: ["eve_lens_year", "eve_lens_month", "eve_lens_daily", "eve_constraints"],
    context: "The game board: 1-year lens, 1-month lens, daily lever, and what you won't sacrifice.",
  },
];


/* ---------------- Color system (scientific color theory) ----------------
 * One hue per prompt category, on the HSL color wheel, used identically
 * where the question is asked (Today) and where its answers are counted
 * (Patterns clouds) — color is a label you can read at a glance, never
 * decoration that changes meaning between pages.
 *
 * The rules, from color theory:
 * 1. Complementary pair (opponent hues, 180 degrees apart): anti-vision
 *    crimson 348 vs vision teal-green 168. The two futures are opposites,
 *    so their hues are opposites; the eye separates them instantly.
 *    The evening anti-vision / vision sentences reuse the same two hues —
 *    same meaning, same color, everywhere.
 * 2. Analogous family (neighboring hues): pain 8, anti-vision 348,
 *    pretending 20, hate-or-want 28, filmed 36, avoiding 42 — the warm
 *    arc. Related discomforts sit next to each other on the wheel.
 * 3. Daylight progression: daytime interrupts cool as the day does —
 *    amber 42 at 11:00 down through orange 20 at 5:00, then violet
 *    275 at 7:30 p.m. (identity protection, rule 4) and sky blue 200 at 9:00, matching falling color
 *    temperature toward evening (indigo 252, blue 222).
 * 4. Identity/protection is always the same violet 275, morning and 7:30 p.m. —
 *    one concept, one hue family, morning and night.
 * Lightness, not hue, carries emphasis: every hue is lit for the
 * black Rel8r stage (bright text, deep tint, neon solid), so the color
 * code reads at a glance against the brand ground. Hue is never the
 * only signal — every colored element also carries its text label.
 */
export const COLOR_SYSTEM: { rule: string; plain: string }[] = [
  {
    rule: "Complementary futures",
    plain: "Anti-vision is crimson (hue 348°), vision is teal-green (168°) — exactly opposite on the color wheel, because they are opposite futures. The evening one-sentence versions reuse the same two colors.",
  },
  {
    rule: "Warm arc for discomfort",
    plain: "Pain, pretending, hate-or-want, filmed, and avoiding sit side by side on the warm side of the wheel (hues 8°–42°) — neighboring colors for related feelings.",
  },
  {
    rule: "Daylight cooling",
    plain: "Daytime questions cool as the day cools: amber at 11:00, orange by 5:00, violet at 7:30 p.m., blue at night — the same direction daylight's color temperature falls.",
  },
  {
    rule: "One concept, one color",
    plain: "Identity protection is the same violet (275°) morning and 7:30 p.m. A category's questions and its word cloud always share one hue, so a glance at a cloud tells you which question it answers.",
  },
];

/** Text-strength color for a category hue, printed on cream paper. */
export const hueText = (hue: number): string => `hsl(${hue} 72% 30%)`;
/** Pale tint of a category hue for panel backgrounds on paper. */
export const hueTint = (hue: number): string => `hsl(${hue} 65% 90%)`;
/** Solid fill (badges, bars, dots) on paper. */
export const hueSolid = (hue: number): string => `hsl(${hue} 78% 40%)`;
/** Cloud word color: same hue, deeper for more frequent words. */
export const hueWord = (hue: number, strength: number): string => {
  const lightness = Math.round(48 - strength * 22);
  return `hsl(${hue} 75% ${lightness}%)`;
};

/** The cloud category a question belongs to (its color home). */
export const categoryOfQuestion = (key: QuestionKey): CloudCategory | undefined =>
  CLOUD_CATEGORIES.find((c) => c.questionKeys.includes(key));

export interface Concept {
  n: string;
  title: string;
  plain: string;
  soWhat: string;
  evidence: "supported" | "plausible" | "untested";
  evidenceNote: string;
}

export const CONCEPTS: Concept[] = [
  {
    n: "I",
    title: "You're not where you want to be because you're not yet the person who'd be there",
    plain:
      "Goals fail at the identity level before the action level. Changing what you do is second-order; changing who you are being is first-order. Resolutions that only swap behaviors, while the self-image stays put, tend to snap back.",
    soWhat: "Morning question it powers: “What would you have to believe about yourself for that life to feel natural?”",
    evidence: "plausible",
    evidenceNote:
      "Identity-based motivation has real research behind it, but “change identity first” as a strict ordering is a framework claim, not a tested law.",
  },
  {
    n: "II",
    title: "You don't want to be there — your behavior serves hidden goals",
    plain:
      "All action is goal-directed, including the self-destructive kind. Procrastination, avoidance, and self-sabotage are usually succeeding at some other goal: safety, comfort, not being judged. You don't get what you say you want; you get what your behavior is actually aimed at.",
    soWhat: "Morning question it powers: “What would someone watching your behavior conclude you actually want?”",
    evidence: "plausible",
    evidenceNote:
      "Competing goals and avoidance motivation are well documented; reading a specific hidden goal off behavior is interpretation, so treat answers as hypotheses.",
  },
  {
    n: "III",
    title: "You're afraid to be there — beliefs built in childhood run the cage",
    plain:
      "Early beliefs about what's safe, lovable, or allowed become an identity you protect. A lot of “laziness” is identity protection: changing would mean giving up who you've been and risking the social cost of being seen differently.",
    soWhat: "Questions it powers: “What identity would you have to give up?” and the 7:30 p.m. identity-protection check.",
    evidence: "plausible",
    evidenceNote:
      "Self-protective avoidance and fear of change are established constructs; the childhood-origin story for any one person's pattern is not verifiable from a journal.",
  },
  {
    n: "IV",
    title: "The life you want lives at a specific level of mind",
    plain:
      "Minds develop through stages — impulsive, self-protective, conformist, self-aware, and beyond (drawing on Maslow, Loevinger/Cook-Greuter, Spiral Dynamics). Each stage sees a different reality through its goal-lens, so some problems can't be solved from the stage that created them.",
    soWhat: "Use it as a lens, not a label: which stage's fears are making today's decisions?",
    evidence: "untested",
    evidenceNote:
      "Stage models of ego development have mixed empirical support and the neat 9-stage ladder here is a synthesis, not a validated scale. Interesting map; don't grade yourself with it.",
  },
  {
    n: "V",
    title: "Intelligence is the ability to get what you want out of life",
    plain:
      "A redefinition: intelligence as practical goal-getting — reject the known path, dive into the unknown, set higher goals, embrace the chaos, study general principles, become a deep generalist. The protocol is built to force that loop on purpose: dissonance → uncertainty → discovery.",
    soWhat: "The discomfort in the morning questions is the dissonance phase working, not a sign you're doing it wrong.",
    evidence: "untested",
    evidenceNote:
      "This is a provocative redefinition, not how intelligence is measured. It overlaps with grit, adaptability, and emotional regulation, which do have literatures.",
  },
  {
    n: "VI",
    title: "The protocol: one day of excavation, interrupts, and synthesis",
    plain:
      "Morning: name the pain, build a vivid anti-vision (ordinary Tuesdays at 5 years, 10 years, end of life), then a vision MVP. Daytime: six timed questions interrupt autopilot. Evening: name the enemy, compress both futures to one sentence, set 1-year / 1-month / daily lenses. “Tuesday” means an ordinary day — your real life, not the performance.",
    soWhat: "This is the part you're running daily, and the part this page tracks.",
    evidence: "supported",
    evidenceNote:
      "The package as a whole has never been trialed, but its ingredients have: mental contrasting (vision vs obstacle) and self-monitoring both show small-to-medium effects. See Evidence.",
  },
  {
    n: "VII",
    title: "Turn your life into a video game",
    plain:
      "Organize everything into six components: anti-vision (what's at stake), vision (how you win), 1-year goal (the mission), 1-month project (the boss fight), daily levers (the quests), constraints (the rules you won't break). A game you can actually play beats a goal you just admire.",
    soWhat: "Your evening lenses are the game board; the daily lever is tomorrow's quest.",
    evidence: "plausible",
    evidenceNote:
      "Gamification research shows small positive effects on engagement in some domains; this specific six-part framing is untested.",
  },
];

/* ---------------- Emerging themes, categorized the article's way ----------------
 *
 * Six themes taken from the article's own orientation, not generic sentiment:
 * identity first (I), hidden goals (II), fear/protection (III), the pain and
 * anti-vision vs the vision (VI), and agency/steering/the game (V + VII).
 * A word counts toward a theme when it starts with one of the theme's stems.
 * The stem lists are shown in the UI through the matched words themselves, so
 * every count can be audited back to the person's exact words. A word can mean
 * opposite things in different answers ("safe" as vision, "safer" as hiding);
 * the theme view therefore always offers the answer in context.
 */
export type ThemeId = "identity" | "avoidance" | "protection" | "pain" | "vision" | "agency";

export interface Theme {
  id: ThemeId;
  label: string;
  idea: string;
  plain: string;
  color: string;
  stems: string[];
}

export const THEMES: Theme[] = [
  {
    id: "identity",
    label: "Identity — who I'm being",
    idea: "Ideas I + III",
    plain: "The person underneath the behavior: who you are, who you're becoming, what you believe about yourself.",
    color: "#5b5bd6",
    stems: ["identity", "person", "becom", "myself", "believ", "character", "manhood", "masculinity", "recluse", "hermit", "self"],
  },
  {
    id: "avoidance",
    label: "Hidden goal & avoidance",
    idea: "Idea II",
    plain: "What your behavior is actually aimed at when it isn't aimed at what you say you want.",
    color: "#a86a00",
    stems: ["avoid", "pretend", "distract", "procrastinat", "delay", "hid", "escape", "numb", "scroll", "default", "excuse"],
  },
  {
    id: "protection",
    label: "Fear & protection",
    idea: "Idea III",
    plain: "What change threatens: comfort, approval, being seen. The cage, and what it costs to leave it.",
    color: "#8b46c7",
    stems: ["protect", "afraid", "fear", "scared", "embarrass", "worr", "comfort", "judg", "shame", "proud", "pattern", "approval"],
  },
  {
    id: "pain",
    label: "Pain & anti-vision",
    idea: "Idea VI, morning",
    plain: "The life you refuse: the tolerated dissatisfaction and the Tuesday you never want to live.",
    color: "#c2410c",
    stems: [
      "poor", "money", "lonely", "alone", "stuck", "exhaust", "misery", "wast", "neglect",
      "anxious", "anxiety", "panic", "dead", "hate", "dissatisf", "complain", "tolerat",
      "trapped", "shackle", "baggage", "trauma", "bills", "debt", "starv",
    ],
  },
  {
    id: "vision",
    label: "Vision, aliveness & safety",
    idea: "Idea VI, morning + 9:00 p.m.",
    plain: "The life you want, in ordinary-Tuesday detail: free, cared for, safe, alive rather than dead.",
    color: "#0f766e",
    stems: [
      "free", "alive", "joy", "happy", "happiness", "health", "care", "safe", "secur",
      "rested", "beaut", "peace", "calm", "love", "social", "wealth", "profit", "thriv",
      "gratitude", "meditat", "hydrat", "young", "fit",
    ],
  },
  {
    id: "agency",
    label: "Agency, steering & the game",
    idea: "Ideas V + VII",
    plain: "Acting, sensing, comparing, acting again: building, learning, asking, the lenses and daily levers.",
    color: "#0369a1",
    stems: [
      "build", "creat", "work", "learn", "practi", "manag", "help", "system", "organiz",
      "action", "start", "finish", "launch", "tend", "advocat", "ask", "goal", "vision",
      "mission", "project", "constraint", "lever", "teach", "speak", "coach",
    ],
  },
];

/* ---------------- What else the article says ----------------
 * Paraphrased in plain language from the letter linked at the top of the page
 * (re-read 2026-12-19). The seven ideas above are the spine; these are the
 * parts around the protocol that the questions alone don't show.
 */

export const ARTICLE_ARC: { step: string; plain: string }[] = [
  {
    step: "Resolutions fail at the foundation",
    plain:
      "Most people change actions (second-order) without changing who they are (first-order), so the old self pulls the new behavior back. His test: you must have the lifestyle that creates the outcome long before you reach the outcome — the bodybuilder has to grind to eat badly, not to eat well.",
  },
  {
    step: "Behavior reveals the real goal",
    plain:
      "All behavior is goal-oriented, mostly unconsciously. Procrastination can be succeeding at avoiding judgment; staying in a dead-end job can be succeeding at safety and predictability. Real change means changing the goal — the lens you see through — not setting a shinier surface goal on top of the hidden one.",
  },
  {
    step: "Identity is a cycle, and it defends itself",
    plain:
      "Goal → perceive through that goal → notice only what serves it → act → get feedback → repeat until automatic → “I am the type of person who…” → defend that identity → the identity sets the next goals. He says the cycle has to break between the last two steps, and that it starts in childhood, where conforming was survival.",
  },
  {
    step: "Minds develop in stages",
    plain:
      "Drawing on Maslow, Cook-Greuter's ego development, and Spiral Dynamics, he lists nine stages (below). The practical point isn't the label — it's that the same move, dissonance → uncertainty → discovery, is how any stage gives way to the next.",
  },
  {
    step: "Intelligence is steering",
    plain:
      "Success, in his formula, is agency + opportunity + intelligence, where intelligence (following Naval Ravikant and cybernetics) is getting what you want out of life: have a goal, act, sense where you are, compare to the goal, act again on the feedback. The chart on the Patterns tab is that sense-and-compare step, made visible.",
  },
  {
    step: "Then the one-day protocol, then the game",
    plain:
      "Morning excavation, daytime interrupts, evening synthesis — then organize it all into the six game components so the pull of the game replaces willpower. He closes with flow: attention invested in realistic goals, skills matched to the challenge.",
  },
];

export const IDENTITY_CYCLE: string[] = [
  "You want a goal",
  "You perceive reality through the lens of that goal",
  "You notice only the information that serves it",
  "You act, and get feedback you're progressing",
  "You repeat it until it's automatic",
  "It becomes who you think you are — “I am the type of person who…”",
  "You defend that identity to stay consistent",
  "The identity shapes new goals, and the cycle restarts",
];

export const STAGES: { name: string; plain: string }[] = [
  { name: "1. Impulsive", plain: "No gap between impulse and action; black-and-white thinking." },
  { name: "2. Self-protective", plain: "The world is dangerous; you learn to look out for yourself and hide what gets punished." },
  { name: "3. Conformist", plain: "You are your group; its rules feel like reality itself." },
  { name: "4. Self-aware", plain: "You notice an inner life that doesn't match the exterior, but don't know what to do with it yet." },
  { name: "5. Conscientious", plain: "You build your own principles and hold yourself to them." },
  { name: "6. Individualist", plain: "You see your principles were shaped by context and hold them more loosely." },
  { name: "7. Strategist", plain: "You work with systems while aware of your own part in them, blind spots included." },
  { name: "8. Construct-aware", plain: "You see all frameworks, identity included, as useful fictions — the map, not the territory." },
  { name: "9. Unitive", plain: "Work, rest, and play feel like the same thing; no one left who needs to become something." },
];

export const EXTRA_PROMPTS: string[] = [
  "What would change if I stopped needing people to see me as the identity I named in the morning?",
  "Where in my life am I trading aliveness for safety?",
  "What's the smallest version of the person I want to become that I could be tomorrow?",
];

export interface EvidenceCard {
  title: string;
  claim: string;
  numbers: string;
  caveat: string;
  mapsTo: string;
  url: string;
  source: string;
}

export const EVIDENCE: EvidenceCard[] = [
  {
    title: "Vision vs anti-vision = mental contrasting",
    claim:
      "Picturing the desired future and then deliberately contrasting it with the obstacle in you (the WOOP/MCII method) improves goal attainment more than positive fantasy alone.",
    numbers: "Meta-analysis: 21 studies, 15,907 participants, small-to-medium effect (g = 0.336).",
    caveat: "Publication bias may shrink the true effect; spoken, guided delivery beat worksheets.",
    mapsTo: "Your morning pairing: vision Tuesday held up against the anti-vision Tuesdays and the identity you'd have to give up.",
    url: "https://pmc.ncbi.nlm.nih.gov/articles/PMC8149892/",
    source: "Wang, Wang & Gai (2021), Frontiers in Psychology",
  },
  {
    title: "Daily lever = implementation intention (if–then plan)",
    claim:
      "Plans in true if–then form — “If situation Y, then I will do X” — help people follow through better than goal intentions alone, especially when rehearsed and when motivation is already high.",
    numbers: "642 independent tests; effects d = 0.27–0.66 depending on outcome.",
    caveat: "The famous older figure (d = 0.65) was optimistic; the 642-test update is the honest range.",
    mapsTo: "Write the daily lever as an if–then tied to a real moment in your day, not a vague intention.",
    url: "https://psycnet.apa.org/record/2024-71260-001",
    source: "Sheeran, Listrom & Gollwitzer (2025), European Review of Social Psychology",
  },
  {
    title: "Answering daily = self-monitoring",
    claim:
      "Simply recording your own behavior is itself an active behavior-change technique, and it works better combined with feedback against a goal — which is what the word cloud and trend chart are for.",
    numbers: "122 evaluations, N = 44,747; pooled effect 0.31; self-monitoring explained the most variation of any single technique.",
    caveat: "Evidence base is healthy-eating and physical-activity interventions; transfer to life-direction journaling is reasonable but not proven.",
    mapsTo: "Every saved answer feeds the charts, so the tracking and the feedback loop are the same act.",
    url: "https://pubmed.ncbi.nlm.nih.gov/19916637/?dopt=Abstract",
    source: "Michie et al. (2009), Health Psychology",
  },
  {
    title: "The original article",
    claim:
      "Dan Koe's “How to Fix Your Entire Life in 1 Day” — seven ideas plus the one-day protocol this page is built around. Summaries here are paraphrases; read the original for his exact wording.",
    numbers: "≈15-minute read; the protocol itself is designed to take a full day, effects longer.",
    caveat: "It's a newsletter essay, not a study. The ideas are a framework; the evidence cards above cover which ingredients have receipts.",
    mapsTo: "Concept refresher tab walks the seven ideas in plain language.",
    url: "https://x.com/thedankoe/status/2010751592346030461",
    source: "Dan Koe's article on X — also as a letter at letters.thedankoe.com, and the Instagram post that referenced it is linked at the top of this page",
  },
];
