# Use triADiC Governance in your project

**What this is:** how to give your own project the docs layout used here.
**Why it exists:** a docs folder turns into a junk drawer unless each page has one right place.
**Benefits:** three files to copy, and nothing to install.
**How to use it:** run the commands from this folder, with your project's path in place of `../my-project`.
**One next step:** do step 1.

1. Copy the rule, its picture and the script:

   ```bash
   mkdir -p ../my-project/docs ../my-project/scripts
   cp docs/TRIADIC.md docs/triadic.svg ../my-project/docs/
   cp scripts/triadic.py ../my-project/scripts/
   ```

2. In your copy of `TRIADIC.md`, swap the "One example of each" links for pages of your own, and delete the last two sections.
3. Move each page to the folder [the three questions](../TRIADIC.md) give you. Make a folder when its first page arrives.
4. Run the script in your project:

   ```bash
   cd ../my-project && python3 scripts/triadic.py
   ```

It writes `docs/README.md` and prints `all good`, or it names each page to fix. It leaves a `docs/README.md` that you wrote by hand alone, and tells you so.
