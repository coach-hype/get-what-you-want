# The aim, and the principles behind it

**What this is:** why Get What You Want exists and what its owner wants it to feel like, much of it in his own words.
**Why it exists:** these choices were made in conversation, and a choice that lives only in a chat gets lost.
**Benefits:** a contributor or an assistant can see the point before changing anything.
**How to use it:** read it once before a change. For exact rules and where each one lives, see [the decisions](../arc42/decisions.md).
**One next step:** open [the decisions](../arc42/decisions.md) for the part you want to change.

Source: the owner's design chat with Claude Duet, December 27 and 28, 2026 (times in UTC). The list was passed into this repository by the assistant session that held it, so the quotes here were not checked again against the chat itself.

## This is not one prompt pasted into a model

Dan Koe's article has a prompt for the daytime alarms. Pasting it into a model is not this project. This project adds a program that holds the questions, the order and the record, so nothing depends on the model's memory or yours. The source and the credit are in [the README](../../README.md), and the technical rules are in [the decisions](../arc42/decisions.md).

## Spoken words and builder notes are kept apart

What this is: each line the assistant reads aloud has a `spoken` field and a `builder_note` field. Why it exists: notes were read aloud, and a fork could break the way of talking without knowing. How to use it: read [the anatomy of this repo](anatomy-of-this-repo.md). One next step: run `python3 scripts/check_spoken_copy.py`.

Oliver's goal, 2026-12-28: protect the product with good architecture up front, so that someone who forks it, even a non-developer, learns what each part is and what they can put there, and does not accidentally break the architecture or the ethos.

## The aim

Oliver, 17:56: "this is like a New Year's resolution machine... a way of connecting your values with your goals", done "in a conversational way that would be ADA assistive... planners are never going to work for me unless they have some sort of assistive capacity."

- The value is in working it out, not only in answering. The aim is for the assistant to name the themes and patterns that keep coming back and say them to the person (17:59). Today the program reports avoided task types; naming wider themes is an aim, not yet built.
- The story told in public: "I tried it. And here's what happened. And here's what I did about the parts that didn't work for me." It changes a life "many one days at a time." (18:06)
- GitLab is the private place where it is built. GitHub is the free public launch at midnight on January 1, with its own agent skill. The public front sells the system and what it rests on, with the video, to people and not only to programmers (18:04).

## Tone of the public pages

Very easy to read and visual, for people who do not program. Held to a high bar, openly following Karpathy-style principles, MIT licensed, with the SkillSpector score shown. Every page opens so that a reader with no memory can use it. Contributors get a toolkit (the dry-run skill, testing on their own model, SkillSpector) to use before a pull request. No ego, and nobody is assumed to know anything (23:32).

The front page ends with the owner's other products, each with its own picture and a link straight to its own site, and says that each is a separate thing. "The framework is something that people can use, and it also is a funnel to my products." (20:23) Until 2026-12-31 four walkthrough pages did this job, and readers could not tell if they were a website, a page or a feature. [What changed](../arc42/decisions.md#the-front-page-reads-like-a-product-oliver-2026-12-31).

## How it runs

- It is meant to be talked to, through a model that can hear and speak at the same time. It is tied to no model. Strong voice hosts such as Claude Duet are recommended (18:01).
- The whole thing cannot be fixed code. The parts that need judgment are one small skill in the Karpathy style (21:37).
- The host model carries as little as possible. The state machine tracks which step is running, so nobody has to ask (22:47).
- If any part depends on a person holding context or remembering to do something, it will not work (20:15).
- Turns that belong to the framework are marked aloud, so people know where they are (20:16).

## Check-ins, and why there are six

The six daily check-ins stay (21:52). The owner saw large changes in his own behaviour and attitude after about two weeks of simply answering them. They are annoying at first, and the copy should say so: "the itching is the healing feeling."

People with ADHD have "a very low tolerance to punishment." (21:57) So negative reinforcement stays rare, like the seatbelt and turn-signal chimes in a car. The six check-ins are the only nagging. Something dropped gets a carrot, the smallest next step, and a look at the kind of task, never more nagging. When a person says they are stuck, the low-energy help is offered in conversation (21:59).

Check-in times follow Dan Koe's article: 11:00, 1:30, 3:15, 5:00, 7:30 and 9:00, afternoon and evening after the first.

## Commitments and time

- Saying "action" is meant to file an action item. Any other promise the assistant notices is asked about first and filed only on a yes (20:18). The written marker is `commitments.action_marker` in the SSOT.
- Calendar items can be parked now; a calendar or another service can be added later (20:20).
- Dan Koe's system has no room for daily errands. Following Dr. Neil Fiore's Unschedule, fixed duties go on the calendar first, then play. At least one hour of play a day and one full day off a week are booked before any work and are never earned (22:20).

## Ideas from others

A public pull request needs a way for the owner to judge the idea, and a new feature is tried with test users before everyone gets it (21:04). Neither has a program behind it yet.
