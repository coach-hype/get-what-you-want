// What this is: the counting done for the optional web page.
// Why it exists: every number shown must come from your own words.
// Benefits: no model and no invented scores.
// How to use it: the Space page imports it.
// One next step: run `python3 flow/space_mirror.py --check`.
//
// Deterministic analysis over saved answers. Every number shown in the UI
// comes from counting the person's actual words — no model, no invented scores.
//
// Prompt-echo control (2026-12-19, a request): a word the question
// itself fed him ("dead"/"alive" at 9:00 p.m., "avoiding" at 11:00,
// "identity protection" at 7:30) must not dominate the word cloud just
// because he repeats it back. So by default every count below sets aside,
// per answer, any word that appears in that question's prompt, hint, or
// group label — including its other forms (avoiding/avoided/avoidance,
// protection/protected/protecting). The same word still counts in any
// other answer where he volunteers it unprompted: "dead" set aside at
// 9:00 p.m. still counts in a morning anti-vision. Stored answers are
// never altered; this only changes what gets counted, and the UI shows
// exactly which echoes were set aside, with a raw view one tap away.
//
// Word clouds by category (2026-12-19, a request): a stratified
// (faceted) word cloud — wordStats run over one prompt category's answers
// at a time (CLOUD_CATEGORIES in data.ts: avoiding, anti-vision future,
// vision future, …) instead of one pooled cloud, so each cloud is
// conditional on its question. Because echo control is per answer, the
// same word is treated differently by category: "dead" is set aside in
// the 9:00 p.m. cloud (fed) but counts in the future clouds (unprompted).

import { QUESTIONS, THEMES, type ThemeId, type Tone } from "./data";

export interface Answer {
  id: number;
  entryDate: string;
  section: "morning" | "daytime" | "evening";
  questionKey: string;
  answer: string;
  updatedAt: string;
}

const QUESTION_TONE = new Map<string, Tone>(QUESTIONS.map((q) => [q.key, q.tone]));
const QUESTION_PROMPT = new Map<string, string>(QUESTIONS.map((q) => [q.key, q.prompt]));
const QUESTION_SECTION = new Map<string, Answer["section"]>(
  QUESTIONS.map((q) => [q.key, q.section]),
);

// Keys answers were logged under before the canonical set was enforced
// (2026-12-18 repair). The migration remaps stored rows; this alias map is
// the read-side safety net so a legacy-keyed row still displays, counts,
// and charts under its real question instead of vanishing from the phase.
const LEGACY_KEY_ALIASES: Record<string, string> = {
  q1_dissatisfaction: "pain_tolerate",
  q2_complaints: "pain_complaints",
  complaints: "pain_complaints",
  q3_behavior_conclusion: "pain_behavior",
  q4_truth: "pain_truth",
  who_living: "anti_person",
  identity_give_up: "anti_identity",
  embarrassing_reason: "anti_embarrassing",
  self_protection: "anti_protecting",
  vision_believe: "vision_week",
  avoiding_1100: "day_1100",
  filmed: "day_1330",
  toward_1515: "day_1515",
  pretending_1700: "day_1700",
  pretending: "day_1700",
  identity_protection: "day_1930",
  alive_dead: "day_2100",
};

export function canonicalKey(key: string): string {
  return LEGACY_KEY_ALIASES[key] ?? key;
}

/**
 * Remap legacy keys/sections to canonical ones for display. Answer text is
 * never touched. If a day somehow holds both a legacy row and a canonical
 * row for the same question, the canonical row wins on screen (both stay
 * stored; nothing is deleted here).
 */
export function normalizeAnswers(answers: Answer[]): Answer[] {
  const byDayQuestion = new Map<string, Answer>();
  for (const a of answers) {
    const key = canonicalKey(a.questionKey);
    const normalized: Answer = {
      ...a,
      questionKey: key,
      section: QUESTION_SECTION.get(key) ?? a.section,
    };
    const slot = `${a.entryDate}|${key}`;
    const existing = byDayQuestion.get(slot);
    if (!existing) {
      byDayQuestion.set(slot, normalized);
    } else if (a.questionKey === key && existing.id !== a.id) {
      // Prefer the row already stored under the canonical key.
      const existingWasCanonical = answers.find((r) => r.id === existing.id)?.questionKey === key;
      if (!existingWasCanonical) byDayQuestion.set(slot, normalized);
    }
  }
  return [...byDayQuestion.values()].sort(
    (x, y) => x.entryDate.localeCompare(y.entryDate) || x.id - y.id,
  );
}

export function toneOf(a: Answer): Tone {
  return QUESTION_TONE.get(a.questionKey) ?? "evening";
}
export function promptOf(key: string): string {
  return QUESTION_PROMPT.get(key) ?? key;
}

const STOPWORDS = new Set(
  (
    "the and for with that this from have has had will would could should " +
    "what when where which who whom whose why how all any both each few more most other some such " +
    "than then there here into about over under again further once only own same too very can just " +
    "not but are was were been being am is it its itself i me my we our you your he him his she her they them their " +
    "a an as at be by do does did doing done if in of on or so to up out off down " +
    "because until while through after before between against during without within along across behind beyond plus except " +
    "get got getting make made making take took want wanted wants need needed needs really actually " +
    "thing things stuff lot bit way ways day days today tomorrow yesterday year years time times " +
    "one two three first second still even also back much many every anything something nothing everything " +
    "feel feels felt feeling like know think going go goes went come came see look looking " +
    "dont cant wont isnt arent wasnt werent havent hasnt hadnt doesnt didnt wouldnt couldnt shouldnt im ive id ill youre youve " +
    "hes shes whos theyre weve youd hed shed aint these those upon among onto " +
    "thats whats heres theres lets gonna wanna gotta kinda sorta dunno maybe probably always never ever often sometimes " +
    "umm uhh hmm erm mhm yep nope say said yeah okay right well instead having now mean little"
  ).split(/\s+/),
);

export function tokenize(text: string): string[] {
  return text
    // Drop logging metadata so the counts measure the person's words, not the
    // wrapper: bracketed markers ("[scheduled 11:00 ET, logged 15:43 ET]")
    // and the synthesis prefix on evening answers ("Summary, not
    // the person's own words: …"). The stored answer text itself is never altered.
    .replace(/^\s*[\w ]{0,30}synthesis, not [\w ]{1,30} verbatim:\s*/i, " ")
    .replace(/\[[^\]]*\]/g, " ")
    .toLowerCase()
    .replace(/[’']/g, "")
    .split(/[^a-z0-9]+/)
    .filter((w) => w.length >= 3 && !STOPWORDS.has(w) && !/^\d+$/.test(w));
}

/* ---------------- Prompt-echo control ----------------
 * Light stemming so a fed word is recognized in its other forms:
 * avoiding/avoided/avoidance, protection/protected/protecting,
 * embarrassing/embarrassed, complaint/complain, belief/believe,
 * safe/safety, yourself/myself. Deliberately conservative — stem
 * equality only, no fuzzy prefix matching, so unrelated words that
 * merely start alike (internal/internet, detail/detain) never collide.
 */
export function stemWord(word: string): string {
  // Whole word families whose forms a suffix stripper can't unify.
  if (/^(myself|yourself|himself|herself|itself|themselves|ourselves|self)$/.test(word)) return "self";
  if (/^saf(e|ely|er|est|ety)$/.test(word)) return "safe";
  if (/^(alive|aliveness)$/.test(word)) return "alive";
  if (/^(dead|deadly)$/.test(word)) return "dead";
  if (/^(lens|lenses)$/.test(word)) return "lens";
  if (/^(life|lives)$/.test(word)) return "life";
  if (/^(live|lived|living)$/.test(word)) return "live";
  if (/^complain/.test(word)) return "complain"; // complain/complaint(s)/complaining
  if (/^belie(f|fs|ve|ves|ved|ving)$/.test(word)) return "believ";
  if (/^dissatisf/.test(word)) return "dissatisf"; // dissatisfaction/dissatisfied
  if (/^scar(ed|y|es|ing)$/.test(word)) return "scar"; // scared/scary
  if (/^(lazy|laziness)$/.test(word)) return "lazy";
  if (word === "built") return "build";

  let w = word;
  if (w.length > 4 && w.endsWith("ies")) w = `${w.slice(0, -3)}y`; // identities → identity
  // Strip derivational/inflectional suffixes, repeatedly (repeatedly →
  // repeated → repeat), keeping at least a 4-letter stem (moment, talent
  // and other short-stem words stay whole).
  for (let i = 0; i < 3; i++) {
    const before = w;
    if (/(tion|sion)$/.test(w) && w.length - 3 >= 4) w = `${w.slice(0, -4)}t`; // protection → protect
    else if (/(ness|ment|ance|ence|able|ible|less)$/.test(w) && w.length - 4 >= 4) w = w.slice(0, -4);
    else if (/(ing|ity|ful|ous|ive|ant|ent|est)$/.test(w) && w.length - 3 >= 4) {
      w = w.slice(0, -3);
      // Undo doubled consonant from -ing/-ed (running → run, stopping → stop),
      // but keep ll/ss/ff (falling → fall, missing → miss).
      if (/([bdgmnprtz])\1$/.test(w)) w = w.slice(0, -1);
    } else if (/(ed|ly|al|er)$/.test(w) && w.length - 2 >= 4) {
      w = w.slice(0, -2);
      if (/([bdgmnprtz])\1$/.test(w)) w = w.slice(0, -1);
    } else if (w.endsWith("es") && w.length - 2 >= 4) w = w.slice(0, -2);
    else if (w.endsWith("s") && !w.endsWith("ss") && w.length - 1 >= 3) w = w.slice(0, -1);
    else if (w.endsWith("e") && w.length - 1 >= 3) w = w.slice(0, -1);
    if (w === before) break;
  }
  return w;
}

const QUESTION_BY_KEY = new Map(QUESTIONS.map((q) => [q.key, q]));

/** Stems of every content word a question feeds: prompt + hint + group label. */
const PROMPT_ECHO_STEMS = new Map<string, Set<string>>(
  QUESTIONS.map((q) => [
    q.key,
    new Set(tokenize(`${q.group} ${q.prompt} ${q.hint ?? ""}`).map(stemWord)),
  ]),
);

export interface CountOptions {
  /** Set aside prompt echoes per answer. Default true; false = raw counts. */
  controlPromptEchoes?: boolean;
}

/** True when this word, in this answer, just repeats what the question fed. */
export function isPromptEcho(answer: Answer, word: string): boolean {
  return PROMPT_ECHO_STEMS.get(answer.questionKey)?.has(stemWord(word)) ?? false;
}

/** The words of an answer that get counted, echoes set aside unless raw. */
export function countedTokens(answer: Answer, opts?: CountOptions): string[] {
  const tokens = tokenize(answer.answer);
  if (opts?.controlPromptEchoes === false) return tokens;
  const echoes = PROMPT_ECHO_STEMS.get(answer.questionKey);
  if (!echoes) return tokens;
  return tokens.filter((w) => !echoes.has(stemWord(w)));
}

export interface PromptEchoStat {
  word: string;
  count: number;
  days: Set<string>;
}

/** Audit trail: exactly which fed words were set aside, and how often. */
export function promptEchoStats(answers: Answer[]): {
  total: number;
  answersAffected: number;
  top: PromptEchoStat[];
} {
  const map = new Map<string, PromptEchoStat>();
  let total = 0;
  let answersAffected = 0;
  for (const a of answers) {
    const echoes = PROMPT_ECHO_STEMS.get(a.questionKey);
    if (!echoes) continue;
    let affected = false;
    for (const w of tokenize(a.answer)) {
      if (!echoes.has(stemWord(w))) continue;
      total += 1;
      affected = true;
      let s = map.get(w);
      if (!s) {
        s = { word: w, count: 0, days: new Set() };
        map.set(w, s);
      }
      s.count += 1;
      s.days.add(a.entryDate);
    }
    if (affected) answersAffected += 1;
  }
  return {
    total,
    answersAffected,
    top: [...map.values()]
      .sort((a, b) => b.count - a.count || a.word.localeCompare(b.word))
      .slice(0, 12),
  };
}

export interface WordStat {
  word: string;
  count: number;
  days: Set<string>;
  tones: Record<Tone, number>;
  dominantTone: Tone;
}

export function wordStats(answers: Answer[], opts?: CountOptions): WordStat[] {
  const map = new Map<string, WordStat>();
  for (const a of answers) {
    const tone = toneOf(a);
    for (const w of countedTokens(a, opts)) {
      let s = map.get(w);
      if (!s) {
        s = {
          word: w,
          count: 0,
          days: new Set(),
          tones: { pain: 0, vision: 0, daytime: 0, evening: 0 },
          dominantTone: tone,
        };
        map.set(w, s);
      }
      s.count += 1;
      s.days.add(a.entryDate);
      s.tones[tone] += 1;
    }
  }
  const stats = [...map.values()];
  for (const s of stats) {
    s.dominantTone = (Object.entries(s.tones) as [Tone, number][]).sort((x, y) => y[1] - x[1])[0]?.[0] ?? "evening";
  }
  return stats.sort((a, b) => b.count - a.count || a.word.localeCompare(b.word));
}

export interface DayRow {
  date: string;
  label: string;
  answered: number;
  morning: number;
  daytime: number;
  evening: number;
  painWords: number;
  visionWords: number;
  totalWords: number;
}

export function dayRows(answers: Answer[], opts?: CountOptions): DayRow[] {
  const byDate = new Map<string, DayRow>();
  for (const a of answers) {
    let row = byDate.get(a.entryDate);
    if (!row) {
      row = {
        date: a.entryDate,
        label: shortDate(a.entryDate),
        answered: 0,
        morning: 0,
        daytime: 0,
        evening: 0,
        painWords: 0,
        visionWords: 0,
        totalWords: 0,
      };
      byDate.set(a.entryDate, row);
    }
    row.answered += 1;
    row[a.section] += 1;
    const words = countedTokens(a, opts).length;
    row.totalWords += words;
    const tone = toneOf(a);
    if (tone === "pain") row.painWords += words;
    if (tone === "vision") row.visionWords += words;
  }
  return [...byDate.values()].sort((a, b) => a.date.localeCompare(b.date));
}

export function shortDate(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}
export function longDate(iso: string): string {
  const d = new Date(`${iso}T00:00:00`);
  return d.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" });
}

export interface WordShift {
  word: string;
  recent: number;
  prior: number;
}

/** Compare the most recent 7 logged days against the 7 logged days before. */
export function wordShifts(answers: Answer[], opts?: CountOptions): { rising: WordShift[]; fading: WordShift[]; windowDays: number } {
  const dates = [...new Set(answers.map((a) => a.entryDate))].sort();
  if (dates.length < 4) return { rising: [], fading: [], windowDays: 0 };
  const half = Math.min(7, Math.floor(dates.length / 2));
  const recentDates = new Set(dates.slice(-half));
  const priorDates = new Set(dates.slice(-half * 2, -half));
  const counts = new Map<string, WordShift>();
  for (const a of answers) {
    const bucket = recentDates.has(a.entryDate) ? "recent" : priorDates.has(a.entryDate) ? "prior" : null;
    if (!bucket) continue;
    for (const w of new Set(countedTokens(a, opts))) {
      let s = counts.get(w);
      if (!s) {
        s = { word: w, recent: 0, prior: 0 };
        counts.set(w, s);
      }
      s[bucket] += 1;
    }
  }
  const all = [...counts.values()];
  const rising = all
    .filter((s) => s.recent > s.prior && s.recent >= 2)
    .sort((a, b) => b.recent - b.prior - (a.recent - a.prior) || b.recent - a.recent)
    .slice(0, 6);
  const fading = all
    .filter((s) => s.prior > s.recent && s.prior >= 2)
    .sort((a, b) => b.prior - b.recent - (a.prior - a.recent) || b.prior - a.prior)
    .slice(0, 6);
  return { rising, fading, windowDays: half };
}

export interface WordPair {
  a: string;
  b: string;
  days: number;
}

/** Word pairs that keep showing up on the same day — the "connections". */
export function coOccurrences(answers: Answer[], topWords: Set<string>, opts?: CountOptions): WordPair[] {
  const byDate = new Map<string, Set<string>>();
  for (const a of answers) {
    let set = byDate.get(a.entryDate);
    if (!set) {
      set = new Set();
      byDate.set(a.entryDate, set);
    }
    for (const w of countedTokens(a, opts)) if (topWords.has(w)) set.add(w);
  }
  const pairCounts = new Map<string, WordPair>();
  for (const set of byDate.values()) {
    const words = [...set].sort();
    for (let i = 0; i < words.length; i++) {
      for (let j = i + 1; j < words.length; j++) {
        const a = words[i] ?? "";
        const b = words[j] ?? "";
        const key = `${a}|${b}`;
        const existing = pairCounts.get(key);
        if (existing) existing.days += 1;
        else pairCounts.set(key, { a, b, days: 1 });
      }
    }
  }
  return [...pairCounts.values()]
    .filter((p) => p.days >= 2)
    .sort((x, y) => y.days - x.days)
    .slice(0, 8);
}

/* ---------------- Article-orientation themes ----------------
 * Deterministic stem matching against THEMES in data.ts. Every count is a
 * count of the person's actual words; the matched words are returned alongside
 * so the categorization is auditable, never a black-box label.
 */

export function themeOfWord(word: string): ThemeId | null {
  for (const theme of THEMES) {
    if (theme.stems.some((stem) => word.startsWith(stem))) return theme.id;
  }
  return null;
}

export interface ThemeStat {
  id: ThemeId;
  count: number;
  days: Set<string>;
  /** Share of all themed words, 0-100. */
  share: number;
  topWords: { word: string; count: number }[];
  /** Recent-half vs prior-half logged days; null until 4 days are logged. */
  recentCount: number;
  priorCount: number;
  /** Change in share of themed words, percentage points; null if no window. */
  deltaPoints: number | null;
  windowDays: number;
}

export function themeStats(answers: Answer[], opts?: CountOptions): { stats: ThemeStat[]; themedTotal: number } {
  const dates = [...new Set(answers.map((a) => a.entryDate))].sort();
  const half = dates.length >= 4 ? Math.min(7, Math.floor(dates.length / 2)) : 0;
  const recentDates = new Set(half ? dates.slice(-half) : []);
  const priorDates = new Set(half ? dates.slice(-half * 2, -half) : []);

  const counts = new Map<ThemeId, number>();
  const days = new Map<ThemeId, Set<string>>();
  const words = new Map<ThemeId, Map<string, number>>();
  const recent = new Map<ThemeId, number>();
  const prior = new Map<ThemeId, number>();
  let themedTotal = 0;
  let recentThemed = 0;
  let priorThemed = 0;

  for (const a of answers) {
    for (const w of countedTokens(a, opts)) {
      const theme = themeOfWord(w);
      if (!theme) continue;
      themedTotal += 1;
      counts.set(theme, (counts.get(theme) ?? 0) + 1);
      let daySet = days.get(theme);
      if (!daySet) {
        daySet = new Set();
        days.set(theme, daySet);
      }
      daySet.add(a.entryDate);
      let wordMap = words.get(theme);
      if (!wordMap) {
        wordMap = new Map();
        words.set(theme, wordMap);
      }
      wordMap.set(w, (wordMap.get(w) ?? 0) + 1);
      if (recentDates.has(a.entryDate)) {
        recent.set(theme, (recent.get(theme) ?? 0) + 1);
        recentThemed += 1;
      } else if (priorDates.has(a.entryDate)) {
        prior.set(theme, (prior.get(theme) ?? 0) + 1);
        priorThemed += 1;
      }
    }
  }

  const stats = THEMES.map((theme) => {
    const count = counts.get(theme.id) ?? 0;
    const recentCount = recent.get(theme.id) ?? 0;
    const priorCount = prior.get(theme.id) ?? 0;
    const deltaPoints =
      half > 0 && recentThemed > 0 && priorThemed > 0
        ? Math.round((recentCount / recentThemed - priorCount / priorThemed) * 100)
        : null;
    return {
      id: theme.id,
      count,
      days: days.get(theme.id) ?? new Set<string>(),
      share: themedTotal > 0 ? Math.round((count / themedTotal) * 100) : 0,
      topWords: [...(words.get(theme.id) ?? new Map<string, number>()).entries()]
        .map(([word, n]) => ({ word, count: n }))
        .sort((x, y) => y.count - x.count || x.word.localeCompare(y.word))
        .slice(0, 8),
      recentCount,
      priorCount,
      deltaPoints,
      windowDays: half,
    };
  });
  return { stats, themedTotal };
}

export interface ThemeDayRow {
  date: string;
  label: string;
  themed: number;
  /** % of the day's themed words in vision + agency; null if none themed. */
  towardShare: number | null;
  /** Same, cumulative through this day. */
  cumulativeToward: number | null;
  [themeId: string]: string | number | null;
}

/** Per-day theme mix plus the orientation line: toward the life I want. */
export function themeDayRows(answers: Answer[], opts?: CountOptions): ThemeDayRow[] {
  const byDate = new Map<string, Map<ThemeId, number>>();
  for (const a of answers) {
    let row = byDate.get(a.entryDate);
    if (!row) {
      row = new Map();
      byDate.set(a.entryDate, row);
    }
    for (const w of countedTokens(a, opts)) {
      const theme = themeOfWord(w);
      if (theme) row.set(theme, (row.get(theme) ?? 0) + 1);
    }
  }
  let cumToward = 0;
  let cumThemed = 0;
  return [...byDate.entries()]
    .sort((x, y) => x[0].localeCompare(y[0]))
    .map(([date, counts]) => {
      const themed = [...counts.values()].reduce((n, c) => n + c, 0);
      const toward = (counts.get("vision") ?? 0) + (counts.get("agency") ?? 0);
      cumToward += toward;
      cumThemed += themed;
      const row: ThemeDayRow = {
        date,
        label: shortDate(date),
        themed,
        towardShare: themed > 0 ? Math.round((toward / themed) * 100) : null,
        cumulativeToward: cumThemed > 0 ? Math.round((cumToward / cumThemed) * 100) : null,
      };
      for (const theme of THEMES) row[theme.id] = counts.get(theme.id) ?? 0;
      return row;
    });
}

/** Answers containing at least one word of a theme, with the matched words. */
export function themeOccurrences(
  answers: Answer[],
  themeId: ThemeId,
  opts?: CountOptions,
): { answer: Answer; matched: string[] }[] {
  const out: { answer: Answer; matched: string[] }[] = [];
  for (const a of answers) {
    const matched = [...new Set(countedTokens(a, opts).filter((w) => themeOfWord(w) === themeId))];
    if (matched.length > 0) out.push({ answer: a, matched });
  }
  return out.slice(-8).reverse();
}

export function streak(dates: string[], todayIso: string): number {
  const set = new Set(dates);
  let count = 0;
  const cursor = new Date(`${todayIso}T00:00:00`);
  // Today not yet answered doesn't break the streak; start from yesterday then.
  if (!set.has(isoOf(cursor))) cursor.setDate(cursor.getDate() - 1);
  while (set.has(isoOf(cursor))) {
    count += 1;
    cursor.setDate(cursor.getDate() - 1);
  }
  return count;
}

export function isoOf(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

export function shiftDate(iso: string, days: number): string {
  const d = new Date(`${iso}T00:00:00`);
  d.setDate(d.getDate() + days);
  return isoOf(d);
}
