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
  {{launch.products.rel8r.url}} picks a list item by its name, so a new order
  changes nothing.

  A page written by hand has no template. Mark only the words that hold a
  value, and the rest of the page stays yours:
    <!-- fill letter-link --><!-- /fill -->
  The line that starts with letter-link in templates/words.txt is written
  between the two marks. A name or link typed anywhere else is refused, unless
  the page is in RECORDS below.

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
WORDS = "templates/words.txt"
MARK = re.compile(r"(<!-- fill ([a-z0-9-]+) -->\n?)(.*?)(\n?<!-- /fill -->)", re.S)
LINK = re.compile(r"https?://[^\s<>)\"'`]+")
# Pages that say what was true on their date. A changed value must not rewrite them.
RECORDS = {
    "CHANGELOG.md": "what each version was like when it came out",
    "docs/arc42/decisions.md": "each decision in the words of its day",
    "docs/4-explanation/evidence/tagline-tests.md": "the taglines as they were tested",
}


def shown(value, how):
    """Write one value the way its field asks for it."""
    if how == "|numbered":
        return "\n".join(f"{n}. {entry}" for n, entry in enumerate(value, 1))
    return escape(str(value), False).replace('"', "&quot;") if how == "|attr" else str(value)


def slug(name):
    """Return the name a field uses for a list item: Muse Bot is muse_bot."""
    return re.sub(r"[^a-z0-9]+", "_", name.lower())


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
        elif isinstance(value, (list, tuple)):
            value = {slug(item.name): item for item in value}[part]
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


def templates(root):
    """Yield (template, target) for every page made whole from a template."""
    folder = root / "templates"
    for template in sorted(folder.rglob("*.tmpl")):
        yield template, root / template.relative_to(folder).with_suffix("")


def by_hand(root):
    """Return every Markdown page that has no template."""
    listed = subprocess.run(["git", "ls-files", "--cached", "--others",
                             "--exclude-standard", "*.md"], cwd=root,
                            capture_output=True, text=True)
    found = ([root / name for name in listed.stdout.splitlines()]
             if listed.returncode == 0 else
             (page for page in root.rglob("*.md") if ".venv" not in page.parts))
    made = {target for _, target in templates(root)}
    return sorted(page for page in set(found) - made if page.is_file())


def shared_words(root):
    """Return each entry of templates/words.txt by its name."""
    lines = (root / WORDS).read_text("utf-8").splitlines()
    return dict(line.split(": ", 1) for line in lines if line and not line.startswith("#"))


def pages(root, config):
    """Yield (target, text) for every page that shows an SSOT value."""
    for template, target in templates(root):
        yield target, render(template.read_text("utf-8"), config)
    words = {name: render(text, config) for name, text in shared_words(root).items()}
    for page in by_hand(root):
        text = page.read_text("utf-8")
        if text.count("<!-- fill ") != len(MARK.findall(text)):
            raise AttributeError(f"{page.relative_to(root)} has a fill mark that "
                                 "is not <!-- fill NAME -->...<!-- /fill -->")
        if MARK.search(text):
            yield page, MARK.sub(lambda match: match[1] + words[match[2]] + match[4], text)


def owned_values(launch):
    """Return the links and names that only ssot/ may spell out."""
    links, names = {}, {}
    def walk(value, path):
        if isinstance(value, str):
            if value.startswith("https://"):
                links.setdefault(value, path)
        elif isinstance(value, dict):
            for key, item in value.items():
                walk(item, f"{path}.{key}")
        elif isinstance(value, (list, tuple)):
            for number, item in enumerate(value):
                walk(item, f"{path}.{slug(item['name'])}"
                     if isinstance(item, dict) and "name" in item else f"{path}.{number}")
    walk(launch.model_dump(), "launch")
    for field in ("article_title", "tagline", "tagline_new_year", "second_line",
                  "technical_statement", "plain_statement", "license_holder"):
        names[getattr(launch, field)] = f"launch.{field}"
    for product in launch.products:
        if product.where in product.url:
            names[product.where] = f"launch.products.{slug(product.name)}.where"
    names[launch.companion.name] = "launch.companion.name"
    return links, names


def home(link):
    """Return the part of a link that still names its target if the rest is old."""
    host, _, path = link.removeprefix("https://").strip("/").partition("/")
    return path.rsplit("/", 1)[-1] or host


def retyped(root, config):
    """Return one line for each SSOT value typed by hand, right or out of date."""
    links, names = owned_values(config.launch)
    homes = {home(link): path for link, path in links.items()
             if path.count(".") == 1 or path.startswith("launch.products.")}
    sources = [(path, path.read_text("utf-8")) for path, _ in templates(root)]
    sources += [(root / WORDS, (root / WORDS).read_text("utf-8"))]
    sources += [(page, MARK.sub(" ", page.read_text("utf-8")))
                for page in by_hand(root)
                if page.relative_to(root).as_posix() not in RECORDS]
    found = []
    for path, text in sources:
        hits = set()
        for link in LINK.findall(text):
            parts = re.split(r"[/?#]", link.split("://", 1)[1].rstrip(".,;:"))
            parts[-1] = parts[-1].removesuffix(".git")
            hits |= {(link, homes[part]) for part in parts if part in homes}
            hits |= {(link, links[link])} if link in links else set()
        plain = " ".join(LINK.sub(" ", text).split())
        hits |= {(name, field) for name, field in names.items()
                 if re.search(rf"(?<![\w@-]){re.escape(name)}(?![\w-])", plain)}
        found += [f"{path.relative_to(root)}: {value} ({{{{{field}}}}})"
                  for value, field in sorted(hits)]
    return found


def main(argv=None) -> int:
    """Write or check every page."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        config = loader.load_config(root / loader.CONFIG_FILE, root)
        found = list(pages(root, config))
        typed = retyped(root, config)
    except (AttributeError, IndexError, KeyError, OSError, loader.SsotError) as exc:
        print(f"REFUSED: a page names a value or words that do not exist ({exc}). "
              "Why: public pages show only SSOT values. "
              "Fix: correct that name in templates/ or on the page.", file=sys.stderr)
        return 1
    if typed:
        print("REFUSED: typed by hand:\n  " + "\n  ".join(typed) + "\n"
              "Why: a copy goes stale when the value in ssot/ changes. "
              "Fix: put each one between fill marks, as python3 "
              "scripts/render_public.py --help shows", file=sys.stderr)
        return 1
    changed = [target for target, text in found
               if not target.exists() or target.read_text("utf-8") != text]
    names = [str(target.relative_to(root)) for target in changed]
    if args.check and changed:
        print(f"REFUSED: out of date: {', '.join(names)}. "
              "Why: these pages are filled from templates/ and ssot/. "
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
