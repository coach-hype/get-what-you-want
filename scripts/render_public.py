"""NAME
  render_public: write the public pages from templates and the SSOT.

PURPOSE
  What this is: a small generator for LICENSE, README.md and other public files.
  Why it exists: a link, a score or a statement lives once in ssot/. Public
  pages show it, so they are filled in from there.
  Benefits: no stale copies, and a check that names any page that drifted.

USAGE
  python3 scripts/render_public.py            write every page
  python3 scripts/render_public.py --check    write nothing; exit 1 on a difference
  python3 scripts/render_public.py --root DIR use another copy of the repository

  templates/NAME.tmpl becomes NAME. A field such as {{launch.license_year}}
  is replaced by that SSOT value. {{ssot.lowest_python}} is the minimum
  Python version from ssot.LOWEST_PYTHON. {{path|numbered}} makes a numbered list,
  and {{path|attr}} is safe inside alt="...".
  {{for:launch.day_pictures}} ... {{end}} repeats the block for each item,
  with {{file}}, {{alt}} and {{caption}} replaced from that item.
  {{run:examples/demo.py}} runs that script and shows what it printed, so a
  demo on a page is always real output.
  {{start:Muse Bot}} is the message a person pastes into that assistant.
  {{ask:day_1100}} is that question's words from ssot/registry.json.
  {{scan.whole.score}} is a value from visual/scan.json, the safety scan.

RECOMMENDED NEXT STEP
  Run: python3 scripts/render_public.py --check
"""
import argparse
import json
import re
import subprocess
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ssot import LOWEST_PYTHON, loader  # noqa: E402

FIELD = re.compile(r"\{\{([a-z0-9_.]+)(\|numbered|\|attr)?\}\}")
FOR = re.compile(r"\{\{for:([a-z0-9_.]+)\}\}(.*?)\{\{end\}\}", re.S)
SCAN = "visual/scan.json"
START = re.compile(r"\{\{start:([A-Za-z ]+)\}\}")
ASK = re.compile(r"\{\{ask:([a-z0-9_]+)\}\}")
RUN = re.compile(r"\{\{run:(examples/[a-z0-9_/-]+\.py)\}\}")


def shown(value, how):
    """Write one value the way its field asks for it."""
    if how == "|numbered":
        return "\n".join(f"{n}. {entry}" for n, entry in enumerate(value, 1))
    return escape(str(value), False).replace('"', "&quot;") if how == "|attr" else str(value)


def value_at(config, path):
    """Return the SSOT value at a dotted path such as launch.products.0.url."""
    if path == "ssot.lowest_python":
        return ".".join(str(part) for part in LOWEST_PYTHON)
    value = config
    if path.startswith("scan."):
        value, path = json.loads((ROOT / SCAN).read_text("utf-8")), path[len("scan."):]
    for part in path.split("."):
        if part.isdigit():
            value = value[int(part)]
        elif isinstance(value, dict):
            value = value[part]
        else:
            value = getattr(value, part)
    return value


def output_of(match):
    """Run one of this repository's examples and return what it printed."""
    done = subprocess.run([sys.executable, str(ROOT / match[1])],
                          capture_output=True, text=True, check=True)
    return done.stdout.rstrip()


def question_of(match):
    """Return the words of one question, so a page never quotes a stale one."""
    for phase in loader.load_registry(ROOT).phases:
        for question in phase.questions:
            if question.key == match[1]:
                return question.question
    raise AttributeError(f"the registry has no question {match[1]!r}")


def item_at(item, path):
    """Return a field from one loop item, or None when it is not there."""
    value = item
    for part in path.split("."):
        if isinstance(value, dict):
            if part not in value:
                return None
            value = value[part]
        else:
            value = getattr(value, part, None)
        if value is None:
            return None
    return value


def render(text, config):
    """Fill in every field of one template."""
    def fill(match):
        return shown(value_at(config, match[1]), match[2])
    def repeat(match):
        items = value_at(config, match[1])
        blocks = []
        for item in items:
            def item_fill(field):
                value = item_at(item, field[1])
                if value is None:
                    return fill(field)
                return shown(value, field[2])
            blocks.append(FIELD.sub(item_fill, match[2]))
        return "".join(blocks)
    def start_message(match):
        host = next((item for item in config.launch.start.hosts if item.name == match[1]), None)
        if host is None:
            raise AttributeError(f"launch.start.hosts has no {match[1]!r}")
        return config.launch.start.text_for(host, config.launch.repo_url)
    filled = FOR.sub(repeat, text)
    filled = ASK.sub(question_of, FIELD.sub(fill, filled))
    return RUN.sub(output_of, START.sub(start_message, filled))


def pages(root):
    """Yield (target, text) for every template under a repository root."""
    config = loader.load_config(root / loader.CONFIG_FILE, root)
    folder = root / "templates"
    for template in sorted(folder.rglob("*.tmpl")):
        target = root / template.relative_to(folder).with_suffix("")
        yield target, render(template.read_text("utf-8"), config)


def main(argv=None) -> int:
    """Write or check every page."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        found = list(pages(root))
    except (AttributeError, IndexError, KeyError, loader.SsotError) as exc:
        print(f"REFUSED: a template names a value the SSOT does not have ({exc}). "
              "Why: public pages show only SSOT values. "
              "Fix: correct the field name in templates/.", file=sys.stderr)
        return 1
    changed = [target for target, text in found
               if not target.exists() or target.read_text("utf-8") != text]
    names = [str(target.relative_to(root)) for target in changed]
    if args.check and changed:
        print(f"REFUSED: out of date: {', '.join(names)}. "
              "Why: these pages are made from templates/ and ssot/. "
              "Fix: python3 scripts/render_public.py", file=sys.stderr)
        return 1
    if not args.check:
        for target, text in found:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, "utf-8")
    print(json.dumps({"ok": True, "command": "check" if args.check else "write",
                      "pages": len(found), "changed": names,
                      "next_step": "Commit the pages with their templates."}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
