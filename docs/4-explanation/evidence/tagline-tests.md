# Tagline test results

**What this is:** the two tagline vote rounds run before launch, with the raw replies.
**Why it exists:** the taglines in use were chosen from these results.
**Benefits:** you can check the choice against every reply, and see where the test was weak.
**How to use it:** read the summary, then the raw replies. All readers were simulated AI readers, not people.
**One next step:** use the taglines named in [the decisions](../../arc42/decisions.md); test real readers before changing them.

## Attribution

<!-- fill {{part:credit-adapts}} -->
This project adapts Dan Koe's "How to fix your entire life in 1 day" ([letter](https://letters.thedankoe.com/p/how-to-fix-your-entire-life-in-1), [X post](https://x.com/thedankoe/status/2010751592346030461)), via Ariana Pineda's [breakdown](https://www.instagram.com/share/BAgcXOvWs7).
<!-- /fill -->

## Why the test method is under review

COA-1430, 2026-12-27:

Owner, 2026-12-27, after a tagline test run: "this is poorly designed", then "we need the details written to continuity bible, guardrailed by a research prompt that makes the process more robust."

The method is called **message testing**. The existing standard (`docs/3-reference/CUSTOMER-SIMULATION-FRAMEWORK.md`) covers story runs, not short launch copy.

## Summary posted to the launch ticket

COA-1422, 2026-12-28 00:00Z. "No copy has been changed" was true then; the taglines were set afterwards.

**Tagline votes for the launch copy, 2026-12-27 (simulated readers, not people). No copy has been changed.**

* T1: `Get What You Want: Dan Koe's "fix your life in 1 day," rebuilt to stick.`
* T2: `Fix your life in one day. Get what you want all year.` + credit line

ChatGPT and Gemini, two runs each with the order swapped (16 reader judgments): **T1 got 10 votes, T2 got 6**, and all 4 runs named T1 the winner.

**Watch this:** the New Year resolution reader picked T2 in all 4 runs, and that is the launch audience.

Every run objected that neither line says free, open source, voice-first or ADHD. Untested idea for a second line: "Free, open-source, voice-first. Built for ADHD brains."

Raw replies and the method work: COA-1430.

## First vote round, 2026-12-27

COA-1430:

ChatGPT (temporary, unpersonalized) and Gemini (temporary), each asked twice with the order swapped, four reader types per run.

* Tagline 1: `Get What You Want: Dan Koe's "fix your life in 1 day," rebuilt to stick.`
* Tagline 2: `Fix your life in one day. Get what you want all year.` + credit line

| Measure (16 reader judgments) | Tagline 1 | Tagline 2 |
| -- | -- | -- |
| Reader votes | 10 | 6 |
| Would click | 7 | 5 |
| Average engagement (of 5) | 2.4 | 1.9 |

* All 4 runs named Tagline 1 the overall winner, though Gemini's readers split 2 to 2 both times.
* By group (of 4 votes for Tagline 1): AuDHD adult 3, **New Year resolution maker 0**, read the article 4, developer 3.
* Every run objected that neither tagline says free, open source, voice-first or ADHD.
* **Flaw:** the prompt described the product before asking "what is it", so those answers are not a clean comprehension test.

An earlier local-model panel (llama3.1 8B, same day) also leaned to Tagline 1: 28 against 25 would-click of 36.

## Raw vote replies, 2026-12-27

COA-1430, comment of 2026-12-28 00:00Z, copied word for word:

**Raw vote replies, 2026-12-27 (simulated readers).** Name = site and order: AB means A is Tagline 1; BA means A is Tagline 2.

**chatgpt-AB**

```json
{"readers": [{"reader": 1,"A": {"what_is_it": "Another productivity system based on some influencer's method, supposedly designed for people who struggle with consistency.","eye_roll": "\"fix your life in 1 day\"","engagement": 3,"would_click": true},"B": {"what_is_it": "A New Year's self-improvement program for people who think they can transform themselves through sheer determination.","eye_roll": "\"Fix your life in one day.\"","engagement": 1,"would_click": false},"vote": "A","why": "Rebuilt to stick acknowledges my actual problem; B sounds like another inevitable failure."},{"reader": 2,"A": {"what_is_it": "A repackaged self-help course from someone I don't recognize, aimed at his existing followers.","eye_roll": "\"Dan Koe's\"","engagement": 2,"would_click": false},"B": {"what_is_it": "A New Year's goal-setting program for people who want to make lasting changes this year.","eye_roll": "\"Fix your life in one day.\"","engagement": 4,"would_click": true},"vote": "B","why": "Immediate personal benefit without needing to know who these people are."},{"reader": 3,"A": {"what_is_it": "An adaptation of the Dan Koe exercise for readers who want to maintain momentum after completing it.","eye_roll": "none","engagement": 5,"would_click": true},"B": {"what_is_it": "Another repackaging of the article for self-improvement enthusiasts, possibly with an ongoing accountability component.","eye_roll": "\"Get what you want all year.\"","engagement": 3,"would_click": true},"vote": "A","why": "Rebuilt to stick offers something the original article doesn't explicitly deliver."},{"reader": 4,"A": {"what_is_it": "Possibly a software implementation of a personal development framework for productivity enthusiasts.","eye_roll": "\"Get What You Want\"","engagement": 3,"would_click": true},"B": {"what_is_it": "A motivational landing page or coaching funnel for people making lifestyle changes.","eye_roll": "\"Get what you want all year.\"","engagement": 1,"would_click": false},"vote": "A","why": "Rebuilt suggests someone made something; B reads like marketing for a paid course."}],"winner": "A — 3–1 in this simulated test, not validated audience research. It communicates an adaptation and a retention benefit rather than simply making a bigger promise. However, neither tagline independently communicates what the product actually is.","objection": "A makes an unfamiliar influencer the price of admission while hiding every meaningful product differentiator: voice-first interaction, daily use, ADHD/AuDHD accessibility, free access and open-source software. Rebuilt to stick is its strongest phrase, but it offers no reason to believe this system will stick when others haven't. Without prior context, it could easily be mistaken for another paid productivity course.","rewrite": "One day to find your direction. A daily voice check-in to keep it.\nFree, open-source goal and identity tool for ADHD and AuDHD. Inspired by Dan Koe's framework, via Ariana Pineda."}
```

**chatgpt-BA**

```json
{"readers": [{"reader": 1,"A": {"what_is_it": "Another self-help program for people who supposedly lack the discipline to sort their lives out.","eye_roll": "\"Fix your life in one day.\"","engagement": 1,"would_click": false},"B": {"what_is_it": "An adapted self-improvement method for people who struggle to maintain their goals.","eye_roll": "\"Get What You Want\"","engagement": 3,"would_click": true},"vote": "B","why": "At least acknowledges that sticking with something is the actual problem."},{"reader": 2,"A": {"what_is_it": "A New Year's life-reset program for people who want this year to be different.","eye_roll": "\"Get what you want all year.\"","engagement": 4,"would_click": true},"B": {"what_is_it": "Someone's adaptation of an unfamiliar self-help influencer's method for personal improvement.","eye_roll": "\"Dan Koe's\"","engagement": 2,"would_click": false},"vote": "A","why": "Immediately relevant to January resolutions without requiring knowledge of an internet personality."},{"reader": 3,"A": {"what_is_it": "A repackaged version of Dan Koe's exercise for readers who want longer-lasting results.","eye_roll": "\"Get what you want all year.\"","engagement": 3,"would_click": true},"B": {"what_is_it": "A practical implementation of Koe's article for readers who want to turn its insights into sustained action.","eye_roll": "none","engagement": 5,"would_click": true},"vote": "B","why": "Promises something beyond the article rather than simply recycling its headline."},{"reader": 4,"A": {"what_is_it": "A motivational coaching product for consumers, with no obvious indication that software is involved.","eye_roll": "\"Fix your life in one day.\"","engagement": 1,"would_click": false},"B": {"what_is_it": "Possibly a digital implementation of a self-help framework for productivity enthusiasts.","eye_roll": "\"Get What You Want\"","engagement": 2,"would_click": false},"vote": "B","why": "Rebuilt suggests implementation, but neither tagline gives me a technical reason to investigate."}],"winner": "B — wins three of four simulated votes, primarily because it addresses sustainability rather than promising instant transformation. This is a relative winner, not a launch-ready tagline; the scores are simulated judgments, not measured audience responses.","objection": "B makes an internet personality more recognizable than the product itself. Without knowing Dan Koe, the reader encounters an unfamiliar name, a recycled clickbait promise, and a vague improvement claim. Neither tagline communicates that this is a free, open-source, voice-first daily tool designed for ADHD or AuDHD adults. Both could easily be mistaken for a paid course, newsletter, or Notion template. B also drops Ariana Pineda's attribution.","rewrite": "Reset your direction in one day. Find your way back every day. A free, open-source, voice-first goal and identity tool for ADHD and AuDHD adults."}
```

**gemini-AB**

```json
{"readers":[{"reader":1,"A":{"what_is_it":"Another guru-flavored productivity pitch repackaging a viral post for hustle-bro readers, not an accessible tool for brains that burn out on rigid systems.","eye_roll":"rebuilt to stick","engagement":1,"would_click":false},"B":{"what_is_it":"A grand New Year's self-help promise tied to some creator's framework, aimed at people who still believe one reset day fixes executive dysfunction.","eye_roll":"Fix your life in one day","engagement":1,"would_click":false},"vote":"B","why":"Both trigger abandonment shame; B at least names the year-long gap."},{"reader":2,"A":{"what_is_it":"A niche fan-service app or course for people who already follow an internet writer named Dan Koe.","eye_roll":"Dan Koe's "fix your life in 1 day,"","engagement":1,"would_click":false},"B":{"what_is_it":"A loud January goal-setting pitch with a tiny credit line to strangers whose authority means nothing to me.","eye_roll":"Fix your life in one day","engagement":2,"would_click":false},"vote":"B","why":"Leads with a clear benefit before dropping an unfamiliar name."},{"reader":3,"A":{"what_is_it":"A derivative habit-tracker or Notion-style clone trying to ride the coat-tails of Dan Koe's essay.","eye_roll":"rebuilt to stick","engagement":3,"would_click":true},"B":{"what_is_it":"A tighter summary of Dan Koe's exercise with a secondary attribution that feels like a remix or wrapper.","eye_roll":"Get what you want all year","engagement":2,"would_click":false},"vote":"A","why":"Directly signals an actual product change instead of restating the essay."},{"reader":4,"A":{"what_is_it":"A consumer lifestyle wrapper around a blog post with zero signal of voice, open-source licensing, or technical scope.","eye_roll":"Get What You Want","engagement":1,"would_click":false},"B":{"what_is_it":"Marketing copy for a content-framework app, giving no reason to suspect a real open-source codebase.","eye_roll":"Fix your life in one day","engagement":1,"would_click":false},"vote":"A","why":""Rebuilt to stick" hints at engineering; B reads like pure ad copy."}],"winner":"A","objection":"Neither tagline mentions voice-first, open-source, or ADHD/AuDHD, so A still loses developers and neurodivergent skeptics on sight.","rewrite":"Voice-first daily goals for ADHD brains—open source, no rigid planners."}
```

**gemini-BA**

```json
{"readers":[{"reader":1,"A":{"what_is_it":"Another toxic-positivity New Year's course or productivity guru funnel aimed at neurotypical overachievers.","eye_roll":"Fix your life in one day.","engagement":1,"would_click":false},"B":{"what_is_it":"A recycled influencer blog framework turned into a habit tracker for people who keep failing at routines.","eye_roll":"rebuilt to stick.","engagement":2,"would_click":false},"vote":"B","why":"Less grandiosity than A, though both still smell like guru hype."},{"reader":2,"A":{"what_is_it":"A generic self-help slogan selling a resolution program backed by two random internet names.","eye_roll":"Get what you want all year.","engagement":2,"would_click":false},"B":{"what_is_it":"A cryptic quote-remake from some podcast guy I don't know, probably a newsletter or ebook.","eye_roll":"Dan Koe's "fix your life in 1 day,"","engagement":1,"would_click":false},"vote":"A","why":"At least states the promise plainly without insider name-dropping."},{"reader":3,"A":{"what_is_it":"A derivative repackaging of Dan Koe's essay with a secondary creator's attribution tacked on.","eye_roll":"Built on Dan Koe's framework, via Ariana Pineda","engagement":3,"would_click":true},"B":{"what_is_it":"A direct sequel or companion tool that actually addresses why Koe's one-day reset fades.","eye_roll":"rebuilt to stick.","engagement":4,"would_click":true},"vote":"B","why":"Directly calls out the retention flaw in the original essay."},{"reader":4,"A":{"what_is_it":"A marketing landing page for a lifestyle product, with zero signal that code or a repo exists.","eye_roll":"Fix your life in one day.","engagement":1,"would_click":false},"B":{"what_is_it":"A creator-economy wrapper around a viral post, not an engineering project I'd inspect.","eye_roll":"Dan Koe's","engagement":1,"would_click":false},"vote":"A","why":"Neither mentions open source, though A is slightly shorter to skim past."}],"winner":"B","objection":"It leans on creator name-recognition and still hides that the product is free, open-source, voice-first, and built for ADHD/AuDHD.","rewrite":"Voice-first daily identity goals for ADHD/AuDHD—free, open-source, and built to outlast January 1."}
```
