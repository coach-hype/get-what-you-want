// What this is: the word-cloud layout for the optional web page.
// Why it exists: the page must stay self-contained.
// Benefits: no outside service sees your words.
// How to use it: the Space page imports it.
// One next step: run `python3 flow/space_mirror.py --check`.
//
// Word-cloud layout: the d3-cloud algorithm (Jason Davies,
// https://github.com/jasondavies/d3-cloud), implemented in-page so the
// Space stays self-contained — no CDN, no extra package.
//
// How d3-cloud works, and what this keeps faithfully:
//   1. Words are placed largest first (here: highest frequency first).
//      The most frequent word goes in the centre.
//   2. Each next word starts at the centre and walks outward along an
//      Archimedean spiral until it finds a spot that collides with
//      nothing already placed. So position encodes frequency too:
//      centre = most frequent, edges = least frequent. Nothing is
//      ordered alphabetically; alphabetical order only breaks exact
//      frequency ties so the layout is deterministic.
//   3. Font size is a monotonic function of frequency: proportional to
//      the square root of the count (d3.scaleSqrt with domain
//      [0, maxCount]), floored at MIN_SIZE so the tail stays readable.
//      Square root keeps size ratios honest — a word written 4× is
//      twice as tall as one written 1×, not four times — and a ×2 word
//      is only ~1.4× a ×1 word, never a headline next to a footnote.
//      Equal counts get equal sizes; a higher count never gets a
//      smaller size.
//
// The one deliberate simplification vs. d3-cloud: collision uses each
// word's bounding box instead of d3-cloud's per-glyph sprite bitmap.
// Boxes pack slightly less tightly but can never overlap, which is the
// property that matters here. Rotation is 0 for every word (a standard
// d3-cloud configuration) so every word stays readable.
//
// Determinism: d3-cloud starts each spiral at a random angle. Here the
// angle comes from a seeded PRNG (mulberry32, fixed seed), so the same
// words at the same width always produce the identical cloud.

export interface CloudWordInput {
  word: string;
  count: number;
}

export interface PlacedCloudWord {
  word: string;
  count: number;
  /** Font size in px; monotonic in count. */
  fontSize: number;
  /** Top-left corner of the word's box, px from the cloud's top-left. */
  x: number;
  y: number;
  /** Measured box size in px (includes the button's padding). */
  width: number;
  height: number;
}

export interface CloudLayout {
  placed: PlacedCloudWord[];
  /** Total height the cloud needs at this width, px. */
  height: number;
}

const MIN_SIZE = 12;
/** Horizontal/vertical breathing room kept between word boxes, px. */
const GAP = 2;
/** Button padding folded into each measured box. */
const PAD_X = 6;
const PAD_Y = 6;

/** mulberry32: tiny deterministic PRNG, fixed seed per layout. */
function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Square-root font-size scale (d3.scaleSqrt, domain [0, maxCount]):
 * size ∝ √count, floored at MIN_SIZE. The effective maximum also
 * shrinks when even the top word is rare (√(max/(max+3))), so a
 * category whose most-written word appears once doesn't render
 * twenty equal words at headline size.
 */
export function cloudFontSize(count: number, maxCount: number, maxSize: number): number {
  const effectiveMax = maxSize * Math.sqrt(maxCount / (maxCount + 3));
  return Math.max(MIN_SIZE, effectiveMax * Math.sqrt(count / maxCount));
}

let measureCtx: CanvasRenderingContext2D | null = null;

/** Measure a word at a font size with the cloud's actual typeface. */
function measureWord(word: string, fontSize: number): number {
  if (typeof document !== "undefined") {
    if (!measureCtx) measureCtx = document.createElement("canvas").getContext("2d");
    if (measureCtx) {
      // Matches .font-display (Newsreader 600) in theme.css.
      measureCtx.font = `600 ${fontSize}px Newsreader, "Iowan Old Style", Palatino, Georgia, serif`;
      return measureCtx.measureText(word).width;
    }
  }
  // Non-browser fallback (tests): average glyph advance ≈ 0.5em.
  return word.length * fontSize * 0.5;
}

/**
 * Lay out `words` (any order; sorted by frequency here) in a box
 * `width` px wide. Height grows to fit the spiral. Largest word is
 * centred; the rest spiral outward in frequency order.
 */
export function layoutWordCloud(words: CloudWordInput[], width: number): CloudLayout {
  if (words.length === 0 || width <= 0) return { placed: [], height: 0 };

  // Frequency descending; alphabetical only to break exact ties.
  const sorted = [...words].sort((a, b) => b.count - a.count || a.word.localeCompare(b.word));
  const maxCount = sorted[0]?.count ?? 1;
  const maxSize = Math.max(32, Math.min(58, width * 0.135));

  interface Sized extends CloudWordInput {
    fontSize: number;
    w: number;
    h: number;
  }
  const sized: Sized[] = sorted.map((s) => {
    const fontSize = cloudFontSize(s.count, maxCount, maxSize);
    return {
      ...s,
      fontSize,
      w: measureWord(s.word, fontSize) + PAD_X,
      h: fontSize * 1.08 + PAD_Y,
    };
  });

  // If the widest word cannot fit the box (long word, narrow phone),
  // scale every size down by the same factor so the size ordering —
  // the frequency encoding — is preserved exactly.
  const widest = Math.max(...sized.map((s) => s.w));
  if (widest > width - 4) {
    const k = (width - 4) / widest;
    for (const s of sized) {
      s.fontSize *= k;
      s.w = measureWord(s.word, s.fontSize) + PAD_X;
      s.h = s.fontSize * 1.08 + PAD_Y;
    }
  }

  const rand = mulberry32(0x9e3779b9);
  const placed: PlacedCloudWord[] = [];
  const cx = width / 2;

  const collides = (x: number, y: number, w: number, h: number): boolean => {
    for (const p of placed) {
      if (
        x < p.x + p.width + GAP &&
        x + w + GAP > p.x &&
        y < p.y + p.height + GAP &&
        y + h + GAP > p.y
      ) {
        return true;
      }
    }
    return false;
  };

  for (const s of sized) {
    // Archimedean spiral from the centre, as in d3-cloud: radius grows
    // linearly with angle. The ellipse factors (wider than tall) match
    // d3-cloud's aspect handling so the cloud fills the box's width
    // before it grows tall. Start angle is seeded-random per word.
    const startAngle = rand() * Math.PI * 2;
    let spot: { x: number; y: number } | null = null;
    // t in radians; radius = 1.9 * t px. The cap is far beyond what
    // 60 words need; it only guards against a pathological box.
    for (let t = 0; t < 400; t += 0.1) {
      const angle = startAngle + t;
      const r = 1.9 * t;
      const x = cx + r * Math.cos(angle) * 1.4 - s.w / 2;
      const y = r * Math.sin(angle) * 0.8 - s.h / 2;
      if (x < 2 || x + s.w > width - 2) continue;
      if (!collides(x, y, s.w, s.h)) {
        spot = { x, y };
        break;
      }
    }
    if (!spot) {
      // Spiral exhausted (should not happen): stack below everything
      // rather than dropping the word or overlapping it.
      const below = placed.reduce((m, p) => Math.max(m, p.y + p.height), 0);
      spot = { x: Math.max(2, cx - s.w / 2), y: below + GAP };
    }
    placed.push({
      word: s.word,
      count: s.count,
      fontSize: s.fontSize,
      x: spot.x,
      y: spot.y,
      width: s.w,
      height: s.h,
    });
  }

  // Shift so the topmost word sits at the top padding.
  const minY = Math.min(...placed.map((p) => p.y));
  for (const p of placed) p.y += 6 - minY;
  const height = Math.max(...placed.map((p) => p.y + p.height)) + 6;
  return { placed, height };
}
