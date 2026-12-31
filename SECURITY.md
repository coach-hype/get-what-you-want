# Security

**What this is:** how to tell us about a security problem, and what we count as one.
**Why it exists:** people keep private answers in this program, so a leak matters more than a crash.
**Benefits:** you can report it without showing the hole to everyone.
**How to use it:** follow the steps under "Report a problem".
**One next step:** open the <!-- fill [Security tab]({{launch.repo_url}}/security) -->[Security tab](https://github.com/coach-hype/get-what-you-want/security)<!-- /fill -->.

## Report a problem

1. On the Security tab, press **Report a vulnerability**. Only the maintainer sees it.
2. If that button isn't there, <!-- fill [open an issue]({{launch.repo_url}}/issues/new) -->[open an issue](https://github.com/coach-hype/get-what-you-want/issues/new)<!-- /fill --> that says only "I have a security report." Leave out the details. The maintainer will give you a private way to send them.
3. Say what you did, what happened, and which version you have. The version is `bundle_version` in `ssot/config.example.json`.

Never send your real answers. Made-up ones show the problem just as well.

We aim to reply within 14 days.

## What counts

- Your answers leave your computer, or land in a folder you did not choose.
- An answer is changed or lost while the program says it was saved.
- A file someone gives you makes the program run something it shouldn't.
- A key, a password or private words are in this repository.

## Which version gets fixes

The newest one on the `main` branch.

## What we do about it

- The check-in program makes no network calls. It needs [two packages](requirements.txt), and their versions are fixed.
- To keep your own copy, run `python3 scripts/my_answers.py export --to FILE`; it writes every day's answers, oldest first and word for word, to one new file only you can read.
- A check looks for keys, home folders and emails before anything is made public: `node scripts/check-private.mjs`.
- Each skill is scanned: `python3 scripts/check_skill_safety.py`.
- What we can't protect you from is in [limits and risks](docs/arc42/limits-and-risks.md).
