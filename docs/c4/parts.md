# The parts inside

**What this is:** the parts of the project and what passes between them (C4 level 2).
**Why it exists:** the program has many files, and they fall into a few groups.
**Benefits:** you can find the right group before you open a file.
**How to use it:** start at `flow_runner.py`, the front door.
**One next step:** open [the map of the code](../3-reference/repository-map.md) for the file you want.

```mermaid
flowchart TD
    SK["SKILL.md<br/>what the assistant does"] --> R["flow_runner.py<br/>the front door"]
    SS[("ssot/<br/>questions and settings")] --> R
    SK --> D
    R --> A[("answers file<br/>your words, only added to")]
    subgraph flow["flow/"]
      T["One turn<br/>dialogue_state, reply_obligations,<br/>voice_adapter, playback_confirmation, watchdog"]
      C["Changing course<br/>repair_amend, meta_router"]
      D["Doing what you said<br/>commitment_ledger, micro_sequence, task_types,<br/>playbook, capacity, unschedule"]
      DB["Keeping and checking<br/>registry, store, intervention_log,<br/>conformance, space_mirror"]
    end
    R --> T
    SK --> C
    C --> A
    D --> S[("store.db<br/>search and lists")]
    DB --> S
```
