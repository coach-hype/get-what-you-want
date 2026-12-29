# Your own layer on the page

**What this is:** The one place your assistant adds things that are only yours.
**Why it exists:** The brand look stays the same while what helps you grows.
**Benefits:** A page that fits you, with the reason shown.
**How to use it:** The assistant writes `space/personal.json` inside your answers folder.
**One next step:** After onboarding, add what your goals call for, and ask before adding more.

Draw only from your onboarding and goals you said later. Say which goal each extra serves. A French lesson appears only for someone who asked for French.

```json
{
  "greeting": {"text": "Bonjour.", "translation": "Hello.", "lang": "fr"},
  "extras": [{"title": "Today's French", "text": "Je choisis de commencer.", "translation": "I choose to start.", "lang": "fr", "from_goal": "a French lesson every day"}],
  "notice": {"text": "You mention the garden on your calmer days.", "evidence": [{"date": "2026-12-20", "key": "day_1100"}]}
}
```

`notice` needs evidence: the dates and question keys it came from. Without them the page leaves it out.
