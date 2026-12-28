#!/usr/bin/env python3
"""Refuse spoken words that break the rules, or that are typed into code.

What this is: the guardrail for every line the assistant reads aloud.
Why it exists: builder notes get read aloud, and a fork can lose the way of
talking without noticing.
Benefits: each refusal names the rule, the card that says why, and the fix.
How to use: `python3 scripts/check_spoken_copy.py`. Add `--own config.json` to
check your own settings file too. It runs with every commit.
Next step: read docs/4-explanation/anatomy-of-this-repo.md.
"""
import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ssot import loader  # noqa: E402

# Where code hands words to the assistant.
SPOKEN_KEYS = {"say", "message", "response", "question", "spoken_text"}
SPOKEN_NAMES = {"say", "response"}
ACKNOWLEDGE = "make_acknowledgement"


def banned(rule, config):
    """Yield the words or pattern one rule refuses, as (label, regex)."""
    words = list(rule.words)
    if rule.words_from_banned_language:
        words += [p for group in config.playbook.banned_language
                  for p in group.phrases]
    for word in words:
        yield word, rf"(?<!\w){re.escape(word)}(?!\w)"
    if rule.pattern:
        yield None, rule.pattern


def line_problems(name, lines, rules, config):
    """Yield one message for each rule a spoken line breaks."""
    for path, text in lines:
        for rule in rules:
            if path in rule.allowed_lines:
                continue
            for word, regex in banned(rule, config):
                hit = re.search(regex, text, re.IGNORECASE)
                if hit:
                    yield rule, (
                        f"{name}: {path}: spoken words hold "
                        f"{word or hit.group(0)!r}: {text!r}. Fix: reword the "
                        '"spoken" field, or move the note to "builder_note".')


def typed_strings(node):
    """Yield each sentence typed inside an expression."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, str) and re.search(r"[A-Za-z]\S*\s+\S", node.value):
            yield node
    elif isinstance(node, ast.JoinedStr):
        text = "".join(part.value for part in node.values
                       if isinstance(part, ast.Constant))
        if re.search(r"[A-Za-z]{2}", text) and " " in text:
            yield ast.copy_location(ast.Constant(text), node)
    elif isinstance(node, ast.BinOp):
        yield from typed_strings(node.left)
        yield from typed_strings(node.right)
    elif isinstance(node, ast.IfExp):
        yield from typed_strings(node.body)
        yield from typed_strings(node.orelse)
    elif isinstance(node, ast.BoolOp):
        for value in node.values:
            yield from typed_strings(value)
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr == "format":
            yield from typed_strings(node.func.value)
        elif node.func.attr == "join":
            for arg in node.args:
                for item in getattr(arg, "elts", ()):
                    yield from typed_strings(item)
        elif node.func.attr == "get" and len(node.args) == 2:
            yield from typed_strings(node.args[1])


def spoken_places(tree):
    """Yield each expression that ends up in front of the listener."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called = getattr(node.func, "attr", getattr(node.func, "id", None))
            if called == ACKNOWLEDGE and len(node.args) > 1:
                yield node.args[1]
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value in SPOKEN_KEYS:
                    yield value
        elif isinstance(node, ast.Assign):
            if any(getattr(target, "id", None) in SPOKEN_NAMES
                   for target in node.targets):
                yield node.value


def code_problems(source, name, spoken):
    """Yield one message for each spoken line typed into one code file."""
    tree = ast.parse(source)
    found = {}
    for place in spoken_places(tree):
        for node in typed_strings(place):
            found[node.lineno] = node.value
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and node.value in spoken:
            found[node.lineno] = node.value
    for line, text in sorted(found.items()):
        yield (f"{name}:{line}: a spoken line is typed into code: {text!r}. "
               "Fix: put it in ssot/config.example.json and read it through "
               "ssot/loader.py.")


def own_lines(path, shipped):
    """Return the spoken words in a person's own file, in either shape.

    Their file may hold plain strings, so look where the shipped file has lines.
    """
    data = json.loads(Path(path).read_bytes())
    found = []
    for dotted, _ in shipped:
        value = data
        for part in dotted.split("."):
            try:
                value = value[int(part) if isinstance(value, list) else part]
            except (KeyError, IndexError, TypeError, ValueError):
                value = None
                break
        value = loader.spoken_view(value)
        if isinstance(value, str):
            found.append((dotted, value))
    return found


def check(root=ROOT, own=None):
    """Return every problem as one message with its why card and the guide."""
    book = loader.load_language_rules(root)
    config = loader.load_config(root / loader.CONFIG_FILE, root)
    shipped = loader.check_shipped(root)
    if own:
        shipped[str(own)] = own_lines(own, shipped[loader.CONFIG_FILE])
    found = [pair for name, lines in shipped.items()
             for pair in line_problems(name, lines, book.rules, config)]
    code_rule = next(rule for rule in book.rules if rule.id == "no-lines-in-code")
    spoken = {text for lines in shipped.values() for _, text in lines
              if len(text.split()) >= 3}
    for path in [root / "flow_runner.py", *sorted((root / "flow").glob("*.py"))]:
        found += [(code_rule, message) for message in code_problems(
            path.read_text("utf-8"), path.relative_to(root).as_posix(), spoken)]
    return [f"REFUSED [{rule.title}] {message}\n"
            f"  Why: {rule.why_card}\n  Parts of this repo: {book.anatomy_page}"
            for rule, message in found]


def main():
    """Print each problem and exit 1 when there is one."""
    parser = argparse.ArgumentParser(description="Check the spoken words.")
    parser.add_argument("--own", help="your own settings file to check too")
    args = parser.parse_args()
    try:
        problems = check(own=args.own)
    except loader.SsotError as exc:
        guide = "docs/4-explanation/anatomy-of-this-repo.md"
        sys.exit(f"REFUSED: {exc}\n  Parts of this repo: {guide}")
    if problems:
        sys.exit("\n".join(problems))
    print("spoken words: all rules pass")


if __name__ == "__main__":
    main()
