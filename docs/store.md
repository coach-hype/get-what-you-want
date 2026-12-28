# Local store

**What this is:** one small SQLite file, `store.db`, that sits beside your answers files.

**Why it exists:** the answers files hold one day each. The store lets the assistant look across days.

**Benefits:**

- Finds what you said last week in one command.
- Stays on your machine. Git ignores it.
- Can be rebuilt at any time. Your answers files are always the authority.

**How to use it:**

```bash
python3 store.py init
python3 store.py reindex
python3 store.py recent-answers --days 7
python3 store.py answers-for-question pain_tolerate
python3 store.py search-answers "late rent"
```

Each command prints JSON. Default windows and limits live under `store.queries` in `ssot/config.example.json`.

The runner updates the index after every `--log`. If that update fails, the answer is still saved and the runner names the fix.

The index holds each answer as it was first logged. Corrections stay in the amendment records; read them with `python3 repair_amend.py effective`.

**For builders:** `store.py` is the only code that opens the database. To add a table, add one new step at the end of `MIGRATIONS`, add its row model to `ssot/models.py`, and add a named query. Never edit a step that has shipped, and never use `ON DELETE CASCADE`.

**One next step:** run `python3 store.py reindex`.
