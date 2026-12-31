# Made to be easy on your brain

**What this is:** what we did so more people can use this, how we checked it, and what we haven't checked.
**Why it exists:** "accessible" is easy to say. You should be able to see the proof.
**Benefits:** you know what will work for you before you spend any energy.
**How to use it:** read the two lists. If something is in your way, <!-- fill [tell us]({{launch.repo_url}}/issues/new?template=i-got-stuck.md) -->[tell us](https://github.com/coach-hype/get-what-you-want/issues/new?template=i-got-stuck.md)<!-- /fill -->.
**One next step:** pick talking or typing. Both get you the whole thing.

## What we did, and what checks it

| For you | What checks it |
|---|---|
| Nothing on the front page moves | `tests/test_accessibility.py` looks for animation in every picture |
| Each picture has its words written out | The same test reads the front page |
| Words in our pictures have contrast of 4.5 to 1 or more | The same test measures the colors |
| Color is never the only clue | A person looks. Each rainbow box also has words |
| Talk or type, and get the same questions | [The test lab](lab/README.md) plays whole days by typing |
| Skip a question, stop, or come back days late | The test lab plays those days too |
| You can lose the chat and keep your place | The test lab throws the chat away and checks |
| One next step on each page | `scripts/triadic.py` reads the top of the docs |

We aimed at the [WCAG 2.2](https://www.w3.org/TR/WCAG22/) contrast rule at level AA.

## What we haven't checked

- No outside expert has audited this. We don't claim it meets any law.
- Nobody who uses a screen reader every day has tested it with us yet. If that's you, we'd love to hear how it went.
- The voice you talk to belongs to the assistant you pick. We can't change how it hears an accent, a stammer or a quiet voice.
- Windows doesn't work yet.

## You don't have to explain yourself

Setup asks for a name, a time zone, check-in times and a folder. It doesn't ask for a diagnosis, a gender or a reason. "Skip" is a full answer.
