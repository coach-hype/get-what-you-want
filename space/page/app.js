/* What this is: the page. It shows the record and hands typed answers back; it never edits the record.
   Two homes: your own computer (space/serve.py) or a private Claude page (its database). Same screen. */
(function () {
  "use strict";
  const PHASES = [["morning_excavation", "Morning dig"], ["daytime", "Six check-ins"],
    ["night_before", "Night plan"], ["evening_synthesis", "Evening"]];
  const STOP = new Set(("a about after again all also am an and any are as at be because been before being but by can " +
    "could did do does doing dont down during each even every for from get got had has have having he her here hers " +
    "him his how i id if im in into is it its ive just know like make me more most much my myself no nor not now of " +
    "off on once one only or other our out over own really same she should so some still such than that the their " +
    "them then there these they thing things think this those through to today tomorrow too under up us very want " +
    "was way we well were what when where which while who why will with would you your").split(" "));

  /* The seven pictures, each where visual/LICENSE-ART.md says it goes. */
  const ART = {
    welcome: ["L01-s03", "A sword and a crown resting on stone"],
    morning_excavation: ["L06-s01", "A garden at sunrise with paths meeting at a pillar"],
    daytime: ["L18-s01", "A hand on a ship's tiller beside an open compass"],
    night_before: ["L20-s01", "An open planner on a table at dusk"],
    evening_synthesis: ["L17-s02", "An empty throne inside a pyramid of light"],
    list: ["L19-s01", "A crown, shield, scroll, compass and lantern set out on a floor"],
    patterns: ["L04-s01", "A great house with every room lit, above dark cellars"],
  };

  const LANES = [["do-now", "Do now"], ["calendar", "Calendar"], ["decide", "Decide"], ["park", "Park"]];
  /* Test mode (?test=1, or a preview file) reads sample data and saves nothing. */
  const TEST = Boolean(window.GWYW_PREVIEW) || new URLSearchParams(location.search).has("test");

  /* A preview file carries its pictures inside it; in the repo they are in visual/. */
  const asset = (path) => (window.GWYW_FILES || {})[path] || (TEST ? "../../visual/" : "") + path;

  let data = null, view = "today", tab = "today", raw = false, word = "", host = null, started = false, helping = false;
  const drafts = {};
  const main = document.getElementById("main");
  const status = document.getElementById("status");

  /* Text only ever enters the page through textContent. */
  function el(tag, attrs, ...kids) {
    const svg = ["svg", "rect", "circle", "path", "title"].includes(tag);
    const node = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "onclick") node.addEventListener("click", v);
      else if (v !== false && v != null) node.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid != null && kid !== false) node.append(kid.nodeType ? kid : String(kid));
    return node;
  }

  /* A host that did not copy the pictures shows the page without them. */
  function art(spot) {
    const [name, alt] = ART[spot];
    const img = el("img", { class: "art", src: asset(`art/${name}.webp`), alt, width: 1200, height: 800, decoding: "async" });
    img.addEventListener("error", () => img.remove());
    return img;
  }

  /* ---- where the data lives ---- */
  async function testHost() {
    const sample = window.GWYW_PREVIEW || await (await fetch("sample.json")).json();
    return {
      async load() { return JSON.parse(JSON.stringify(sample)); },
      async send(entry) {
        const saved = Object.assign({ status: "waiting" }, entry);
        sample.inbox.push(saved);
        return saved;
      },
    };
  }
  async function localHost() {
    return {
      async load() { const r = await fetch("data.json"); if (!r.ok) throw new Error("no data"); return r.json(); },
      async send(entry) {
        const r = await fetch("answer", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(entry) });
        const out = await r.json();
        if (!r.ok) throw new Error(out.error);
        return out;
      },
      async resume() { await fetch("resume", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }); },
    };
  }
  async function claudeHost() {
    const db = await window.claude.use("db");
    if (!db) throw new Error("This view cannot reach your space. Sign in to Claude and open it again.");
    return {
      async load() {
        const meta = await db.doc("space/meta").get();
        if (!meta.exists) throw new Error("Nothing here yet. Ask your assistant to fill your space.");
        const days = await db.collection("days").get();
        const inbox = await db.collection("inbox").get();
        return Object.assign({}, meta.data(), {
          days: days.docs.map((d) => d.data()).sort((a, b) => a.date.localeCompare(b.date)),
          inbox: inbox.docs.map((d) => d.data()).filter((e) => e.status !== "filed"),
        });
      },
      async send(entry) {
        const saved = Object.assign({ at: new Date().toISOString(), status: "waiting" }, entry);
        await db.doc("inbox/" + entry.id).set(saved);
        return saved;
      },
    };
  }

  /* ---- reading the day ---- */
  const dayFor = (date) => data.days.find((d) => d.date === date) || { date, answers: {}, partials: {} };
  const waitingFor = (date, key) => data.inbox.filter((e) => e.date === date && e.key === key);
  function isDone(day, q) {
    return q.key in day.answers || waitingFor(day.date, q.key).some((e) => !e.slot && e.status === "waiting");
  }
  function slotsHeld(day, q, slot) {
    const filed = ((day.partials || {})[q.key] || {})[slot.name] || [];
    const waiting = waitingFor(day.date, q.key).filter((e) => e.slot === slot.name && e.status === "waiting");
    return filed.concat(waiting.map((e) => e.text));
  }
  function slotsFull(day, q) { return q.slots.length && q.slots.every((s) => slotsHeld(day, q, s).length >= s.min); }
  function nextQuestion(day) {
    return data.questions.find((q) => !isDone(day, q) && !slotsFull(day, q));
  }

  /* ---- help first ---- */
  const plain = (text) => text.replace(/[\u2018-\u201b]/g, "'").toLowerCase().replace(/\s+/g, " ");
  const needsHelp = (text) => data.crisis.phrases.some((p) => plain(text).includes(plain(p)));
  function helpCard() {
    return el("section", { class: "card next", id: "help", tabindex: "-1" },
      data.crisis.say.split("\n\n").map((part) => el("p", { class: "answer" }, part)),
      data.crisis.contacts.map((c) => el("a", { class: "contact", href: c.href }, c.label)),
      el("button", { onclick: async () => {
        helping = false;
        data.held = false;
        if (host.resume) await host.resume();
        render();
      } }, "Go on with my questions"));
  }

  /* ---- pieces ---- */
  function pillar(day) {
    const stones = data.days.filter((d) => Object.values(d.answers).some((a) => !a.skipped)).length;
    const lamps = data.questions.filter((q) => q.phase === "daytime");
    const shown = Math.min(stones, 30);
    const height = 90 + shown * 6;
    const svg = el("svg", { class: "pillar", width: 240, height, viewBox: `0 0 240 ${height}`, role: "img",
      "aria-label": `${stones} days on your pillar. ${lamps.filter((q) => isDone(day, q)).length} of ${lamps.length} lamps lit.` });
    svg.append(el("path", { d: "M95 34 L95 10 L108 22 L120 6 L132 22 L145 10 L145 34 Z", fill: "var(--gold)" }),
      el("rect", { x: 92, y: 40, width: 56, height: 6, fill: "var(--gold)" }));
    svg.prepend(el("rect", { x: 98, y: 46, width: 44, height: height - 46, fill: "var(--raised)", stroke: "var(--line)" }));
    for (let i = 0; i < shown; i++) svg.append(el("rect", { x: 100, y: height - 14 - i * 6, width: 40, height: 5, fill: "var(--gold)" }));
    lamps.forEach((q, i) => svg.append(el("circle", { cx: i < 3 ? 22 + i * 26 : 166 + (i - 3) * 26, cy: height - 20, r: 8,
      fill: isDone(day, q) && !(day.answers[q.key] || {}).skipped ? "var(--gold-hi)" : "none", stroke: "var(--gold)" })));
    return el("figure", { style: "margin:0;text-align:center" }, svg,
      el("figcaption", { class: "muted" }, stones ? `${stones} ${stones === 1 ? "stone" : "stones"} laid. A stone is never taken away.` : "Your first answer lays the first stone."));
  }

  function loop(day) {
    const next = nextQuestion(day);
    return el("div", { class: "loop" }, PHASES.map(([id, label]) => {
      const done = data.questions.filter((q) => q.phase === id).every((q) => isDone(day, q));
      const here = next && next.phase === id;
      return el("span", { class: done ? "done" : here ? "here" : "", "aria-current": here ? "step" : null }, label + (done ? " ✓" : ""));
    }));
  }

  function answerForm(day, q) {
    const slot = q.slots.find((s) => slotsHeld(day, q, s).length < s.min);
    const id = day.date + "/" + q.key + "/" + (slot ? slot.name + slotsHeld(day, q, slot).length : "");
    const box = el("textarea", { id: "answer", "aria-label": slot ? slot.label : q.text });
    box.value = drafts[id] || "";
    box.addEventListener("input", () => { drafts[id] = box.value; });
    const send = el("button", { class: "primary", onclick: async () => {
      const text = box.value.trim();
      if (!text) { status.textContent = "Write a few words first."; box.focus(); return; }
      send.disabled = true;
      /* Shown before anything is sent, so no network or refusal can hide it. */
      const help = needsHelp(text);
      if (help) { helping = true; render(); document.getElementById("help").focus(); }
      try {
        const saved = await host.send({ id: crypto.randomUUID(), date: day.date, key: q.key, slot: slot ? slot.name : null, text });
        if (saved.status === "refused" && !help) { status.textContent = saved.reason; send.disabled = false; return; }
        delete drafts[id];
        status.textContent = help ? "" : TEST ? "Test page: your words show here and nothing is saved."
          : saved.status === "filed" ? "Saved to your record." : "Saved here. Your assistant files it at its next turn.";
        data = await host.load();
        if (saved.status === "waiting" && !data.inbox.some((e) => e.id === saved.id)) data.inbox.push(saved);
        render();
        if (help) document.getElementById("help").focus();
      } catch (err) {
        status.textContent = "Not saved: " + err.message + " Your words are still in the box.";
        send.disabled = false;
      }
    } }, "Save my words");
    return el("div", {}, slot ? el("p", { class: "label" }, slot.label) : null, box, send);
  }

  /* One small start first: the box opens after "I choose to start". */
  function starter(day, q) {
    if (started) return [el("p", { class: "muted" }, "Type it here, or say to your assistant: “Run my check-in.” One small step is enough."), answerForm(day, q)];
    return el("button", { id: "start", class: "primary", "aria-expanded": "false", onclick: () => {
      started = true;
      render();
      document.getElementById("answer")?.focus();
    } }, "I choose to start");
  }

  function progress(day) {
    const done = data.questions.filter((q) => isDone(day, q) || slotsFull(day, q)).length;
    return [el("p", { class: "muted" }, `${done} of ${data.questions.length} answered`), loop(day)];
  }

  function list() {
    const open = data.followups.filter((f) => !["done", "closed"].includes(f.status));
    return [art("list"), el("h1", {}, "Your list"), el("p", { class: "muted" }, "Start with one. Guilt-free play counts too."),
      LANES.map(([lane, name]) => {
        const items = open.filter((f) => (f.lane || "do-now") === lane);
        return [el("h2", { class: "label" }, name), items.length
          ? items.map((f) => el("div", { class: "card item" }, f.text, f.note ? el("p", { class: "muted" }, f.note) : null))
          : el("p", { class: "muted" }, "Nothing here.")];
      })];
  }

  function answerCard(day, q) {
    const filed = day.answers[q.key];
    const waiting = waitingFor(day.date, q.key);
    if (!filed && !waiting.length) return null;
    return el("div", { class: "card" }, el("p", { class: "muted", style: "margin:0" }, q.text),
      filed ? el("p", { class: "answer" }, filed.skipped ? "Blank today. Blank is data." : filed.text)
        : waiting.map((e) => el("p", { class: "answer" }, e.text,
          el("span", { class: "muted" }, e.status === "refused" ? ` (not filed: ${e.reason})` : " (waiting to be filed)"))));
  }

  function words(days) {
    const asked = new Set(data.questions.flatMap((q) => tokens(q.text)));
    const count = new Map();
    for (const d of days) for (const a of Object.values(d.answers)) for (const w of tokens(a.text)) {
      if (!STOP.has(w) && w.length > 2 && (raw || !asked.has(w))) count.set(w, (count.get(w) || 0) + 1);
    }
    return [...count.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 40);
  }
  function tokens(text) { return (text || "").toLowerCase().replace(/[’']/g, "").match(/\p{L}+/gu) || []; }

  function cloud() {
    const list = words(data.days);
    if (!list.length) return el("p", { class: "muted" }, "Your words show here after your first answers.");
    const top = list[0][1];
    const hits = word ? data.days.flatMap((d) => Object.values(d.answers).filter((a) => tokens(a.text).includes(word)).map((a) => [d.date, a.text])) : [];
    return el("div", {},
      el("div", { class: "cloud" }, list.map(([w, n]) => el("button", { style: `font-size:${(0.9 + 1.4 * n / top).toFixed(2)}rem`,
        "aria-label": `${w}, ${n} times`, "aria-pressed": String(w === word), onclick: () => { word = w === word ? "" : w; render(); } }, w))),
      el("button", { onclick: () => { raw = !raw; word = ""; render(); } }, raw ? "Hide words from the questions" : "Count every word"),
      hits.map(([date, text]) => el("div", { class: "card fresh" }, el("p", { class: "label" }, date), el("p", { class: "answer" }, text))));
  }

  /* The person's own layer: written by their assistant from their onboarding and later goals. */
  function personalBits() {
    const p = data.personal || {};
    return (p.extras || []).map((x) => el("div", { class: "card" }, el("p", { class: "label" }, x.title),
      el("p", { class: "answer", lang: x.lang || null }, x.text),
      x.translation ? el("p", { class: "muted" }, x.translation) : null,
      x.from_goal ? el("p", { class: "muted" }, "Here because of your goal: " + x.from_goal) : null));
  }

  /* ---- tabs ---- */
  function today() {
    const dates = data.days.map((d) => d.date);
    const at = Math.max(0, dates.indexOf(view));
    const day = dayFor(view);
    const isToday = view === data.today;
    const due = data.questions.find((q) => q.key === data.due_key && !isDone(day, q));
    const next = isToday ? due || nextQuestion(day) : null;
    const greeting = (data.personal || {}).greeting;
    const go = (i) => { view = dates[i]; render(); };
    const notice = (data.personal || {}).notice;
    const started = data.days.some((d) => Object.keys(d.answers).length);
    return [
      el("div", { class: "dates" },
        el("button", { "aria-label": "Earlier day", disabled: at === 0, onclick: () => go(at - 1) }, "‹"),
        el("h1", {}, isToday ? "Today" : view),
        el("button", { "aria-label": "Later day", disabled: at >= dates.length - 1, onclick: () => go(at + 1) }, "›")),
      greeting && isToday ? el("p", { lang: greeting.lang || null }, greeting.text, greeting.translation ? el("span", { class: "muted" }, " " + greeting.translation) : null) : null,
      !isToday ? null : art(!started ? "welcome" : next ? next.phase : "evening_synthesis"),
      !isToday ? null : helping || data.held ? helpCard() : next ? el("section", { class: "card next fresh" },
        el("p", { class: "label" }, "Next · " + (PHASES.find(([id]) => id === next.phase) || [0, next.phase_label])[1]), el("h2", {}, next.text), progress(day), starter(day, next))
        : el("section", { class: "card next" }, el("h2", {}, "Everything for today is in. Time for guilt-free play."), progress(day)),
      isToday ? null : progress(day),
      el("p", { class: "muted" }, "Dig in the morning, check in six times, plan tonight, look back this evening."),
      data.questions.map((q) => answerCard(day, q)),
      pillar(day),
      isToday ? personalBits() : null,
      el("h2", {}, "Your words"), art("patterns"), cloud(),
      notice ? [el("h2", {}, "One thing noticed"), el("div", { class: "card" }, el("p", { class: "answer" }, notice.text),
        el("details", {}, el("summary", {}, "Where this came from"), notice.evidence.map((e) => {
          const a = dayFor(e.date).answers[e.key];
          return el("p", { class: "answer" }, `${e.date}: ${a ? a.text : "answer not found"}`);
        })))] : null,
      data.thread.url && /^https:\/\//.test(data.thread.url) ? el("p", {}, el("a", { href: data.thread.url }, "Open the " + data.thread.name + " thread"))
        : el("p", { class: "muted" }, "Talk it through in your “" + data.thread.name + "” thread."),
    ];
  }

  function journey() {
    const days = [...data.days].reverse().filter((d) => Object.keys(d.answers).length);
    if (!days.length) return [el("h1", {}, "My journey"), el("p", {}, "It starts with one answer.")];
    return [el("h1", {}, "My journey"), days.map((d) => {
      const n = Object.values(d.answers).filter((a) => !a.skipped).length;
      return el("details", { class: "card" }, el("summary", {}, `${d.date} · ${n} ${n === 1 ? "answer" : "answers"}`),
        data.questions.map((q) => answerCard(d, q)));
    })];
  }

  function why() {
    const card = (spot, title, text) => el("div", { class: "card" }, art(spot), el("h3", {}, title), el("p", {}, text));
    return [el("h1", {}, "Why it works"), art("welcome"),
      el("p", {}, "The questions adapt Dan Koe's one-day reset: change who you are being, and the actions follow."),
      card("morning_excavation", "Morning dig", "You name what you have been putting up with, where it leads, and what you want instead."),
      card("daytime", "Six check-ins", "Short interrupts while the day is still happening, so you can catch a habit as it runs."),
      card("night_before", "Night plan", "Tomorrow is decided while you are calm: what is fixed, what matters, what to start with."),
      card("evening_synthesis", "Evening", "You turn the day into one lens to look through next."),
      el("p", {}, "King and queen language comes from Jungian ideas (Moore and Gillette, The King Within). It is a way of seeing, not tested science. The play-first planning rules come from Neil Fiore, The Now Habit."),
      ...(data.evidence || []).map((c) => el("div", { class: "card" },
        el("h3", {}, c.title), el("p", {}, c.claim),
        el("p", { class: "muted" }, c.numbers), el("p", { class: "muted" }, c.caveat),
        el("p", { class: "muted" }, c.mapsTo), el("p", {}, el("a", { href: c.url }, c.source))))];
  }

  function hood() {
    const card = (title, text) => el("div", { class: "card" }, el("h3", {}, title), el("p", {}, text));
    return [el("h1", {}, "Under the hood"),
      card("One record", "Your answers live in one text file per day. This page shows them and never edits them."),
      card("Typed answers", "What you type here is saved word for word, then filed by the program that runs the questions. Until then it says waiting."),
      card("Nothing relies on memory", "The program holds the questions, their order and your place. Your assistant only speaks and listens."),
      card("Privacy", "Answers are yours. Sharing this project shares the empty system, never your words."),
      data.repo_url ? el("p", {}, el("a", { href: data.repo_url }, "Read the code")) : null];
  }

  function applyCredit(credit) {
    for (const link of document.querySelectorAll("[data-credit]")) {
      const url = credit && credit[link.dataset.credit];
      if (url) link.setAttribute("href", url);
    }
  }

  function render() {
    const focused = document.activeElement && document.activeElement.id === "answer";
    main.replaceChildren(...[{ today, list, journey, why, hood }[tab]()].flat(Infinity).filter(Boolean));
    if (focused) document.getElementById("answer")?.focus();
  }

  for (const button of document.querySelectorAll("nav button")) {
    button.addEventListener("click", () => {
      tab = button.dataset.tab;
      for (const b of document.querySelectorAll("nav button")) b.setAttribute("aria-selected", String(b === button));
      status.textContent = "";
      if (data) render();
    });
  }

  (async function start() {
    try {
      document.getElementById("mark").src = asset("mark.svg");
      document.getElementById("sample").hidden = !TEST;
      host = await (TEST ? testHost() : window.claude ? claudeHost() : localHost());
      data = await host.load();
      applyCredit(data.credit);
      view = data.today;
      render();
    } catch (err) {
      main.replaceChildren(el("p", {}, "Your space could not load. " + err.message),
        el("button", { onclick: () => location.reload() }, "Try again"));
    }
  })();
})();
