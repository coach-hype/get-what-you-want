# Local store

**What this is:** a small local database that sits beside your answers files.
**Why it exists:** answers live in one file per day, so looking across days was slow.
**Benefits:** your assistant can find what you said last week in one step, and the answers files stay the truth.
**How to use it:** ask with `flow/store.py`. It fills itself in after each logged answer.
**One next step:** run `python3 flow/store.py recent-answers` and read the result.

- Finds what you said last week in one command.
- Stays on your machine. Git ignores it.
- Can be rebuilt at any time. Your answers files are always the authority.


```bash
python3 flow/store.py init
python3 flow/store.py reindex
python3 flow/store.py recent-answers --days 7
python3 flow/store.py answers-for-question pain_tolerate
python3 flow/store.py search-answers "late rent"
```

Each command prints JSON. Default windows and limits live under `store.queries` in `ssot/config.example.json`.

The runner updates the index after every `--log`. If that update fails, the answer is still saved and the runner names the fix.

The index holds each answer as it was first logged. Corrections stay in the amendment records; read them with `python3 flow/repair_amend.py effective`.

**For builders:** `flow/store.py` is the only code that opens the database. To add a table, add one new step at the end of `MIGRATIONS`, add its row model to `ssot/models.py`, and add a named query. Never edit a step that has shipped, and never use `ON DELETE CASCADE`.

**One next step:** run `python3 flow/store.py reindex`.
