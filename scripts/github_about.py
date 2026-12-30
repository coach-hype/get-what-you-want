#!/usr/bin/env python3
"""Keep the line GitHub shows beside the repo name the same as the front page.

What this is: one command that reads the line from ssot/ and sets it on GitHub.
Why it exists: that line lives in GitHub's settings, where no test can see it go stale.
Benefits: the words are typed once, and a difference is reported.
How to use it (needs the gh program, signed in as someone who can change the repo):
  python3 scripts/github_about.py --check   # change nothing; exit 1 if it differs
  python3 scripts/github_about.py           # set it
Next step: run it after a change to the tagline.
"""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ssot import loader  # noqa: E402


def gh(*args):
    """Run one gh command and return what it printed."""
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout.strip()


def main(argv=None) -> int:
    """Compare the line, and set it unless --check was given."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args(argv).check
    launch = loader.load_config(ROOT / loader.CONFIG_FILE, ROOT).launch
    try:
        shown = gh("repo", "view", launch.repo_slug, "--json", "description", "--jq", ".description")
        if shown == launch.about:
            print("GitHub shows the same line as the front page.")
            return 0
        if check:
            print("REFUSED: GitHub shows an old line. Why: the tagline changed after it was set. "
                  "Fix: python3 scripts/github_about.py", file=sys.stderr)
            return 1
        gh("repo", "edit", launch.repo_slug, "--description", launch.about)
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"REFUSED: gh did not answer ({getattr(exc, 'stderr', exc)}). Why: GitHub holds this "
              "line. Fix: gh auth login", file=sys.stderr)
        return 1
    print("Set. GitHub now shows the front page's line.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
