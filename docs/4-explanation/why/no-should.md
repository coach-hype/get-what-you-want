# Why the assistant never says "should"

**What this is:** the reason behind the banned words in spoken lines.
**Why it exists:** a fork could add "you should" without knowing what it does to the listener.
**Benefits:** you learn the rule at the moment you trip it.
**How to use it:** read the plain version, then the research below it.
**One next step:** reword your line, then run `python3 scripts/check_spoken_copy.py`.

## The plain version

We never tell a person what they should do, or what they should have done.

Some people feel a command as a threat. One name for this is PDA, pathological demand avoidance. A "should" can make them push back or freeze. There is also a difference in what the words mean. "I choose to start" is the talk of a person making something. "I have to" is the talk of a person being pushed. That is the language of the producer, from Neil Fiore.

Say a choice instead: "I choose to...", "When you're ready...". The full list of banned words is `playbook.banned_language` in the settings file.

## The owner's words

Oliver, on a call, 2026-12-28:

"we don't ever say to the user like you should have done this or you should do this. And there's a deeper principle under it why we don't use these normative statements that has to do with PDA, pathological demand avoidance, and also has some semantic significance that's qualitative, like using the language of the producer, right? That's from Neil Fiore."

Neil Fiore wrote *The Now Habit*.

## The research, word for word

From [Unschedule and guilt-free play](../evidence/unschedule-and-guilt-free-play.md):

> * **Declarative Language Framing**: Coercive prompts ("you must", "you should") trigger Pathological Demand Avoidance (PDA) threat responses. The Unschedule enforces declarative, agency-affirming language (e.g., *"I choose to start one small step for 30 quality minutes, with plenty of time for play"*).

From [Task types and avoidance](../evidence/task-type-avoidance.md):

> The curiosity question must adhere strictly to the **Producer Self-Talk Lexicon**. It must never use moralizing, evaluative, or coercive words (*should, must, why didn't you, fail, late, overdue*).

From [Task types and avoidance, the rule](../evidence/task-type-avoidance.md):

> * **Rule:** Strictly ban coercive, moralizing words (*should, must, overdue, late, failed*) in favor of declarative choice language (*"I choose to start"*, *"system on standby"*).

From [Task types and avoidance, the reason](../evidence/task-type-avoidance.md):

> * **Why it Ranks #4:** Imperative commands trigger autonomic threat responses in Pathological Demand Avoidance (PDA) and RSD profiles, causing instant defiance or freeze.

From [Database and retrieval](../evidence/database-and-retrieval.md):

> Imperative commands (*should, must, have to, overdue, failed*) act as cognitive distortions that generate intense emotional distress. In individuals with Pathological Demand Avoidance (PDA) or Rejection Sensitive Dysphoria (RSD), coercive framing activates autonomic threat responses, triggering immediate defiance or functional freeze.

From [Micro-sequencing](../evidence/micro-sequencing.md):

> 3. **Declarative Voice Framing:** Never say *"You need to clean the kitchen"*. Say: *"Your only job right now is to touch one dish"*. This preserves user autonomy and bypasses Pathological Demand Avoidance (PDA).

## More

What each part of the project is: [anatomy of this repo](../anatomy-of-this-repo.md).
