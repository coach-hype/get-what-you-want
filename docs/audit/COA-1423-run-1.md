# COA-1423 run 1: Add the Pydantic pin

**What this is:** the handoff note for step 1 of 11 of the SSOT spine.

**Why it exists:** the next worker starts from this note, not from memory.

**Benefits:** what changed and how it was proved are both on file.

**How to use it:** read the two lines below, then do the next step.

- What changed: `requirements.txt` pins `pydantic==2.14.4`. `INSTALL.md`, `README.md` and `setup.html` give the install command. It uses a `.venv` because Homebrew's Python refuses direct installs.
- Proof: `python3 -c "import pydantic; print(pydantic.VERSION)"` printed 2.14.4.

**One next step:** move the data files into `ssot/`.
