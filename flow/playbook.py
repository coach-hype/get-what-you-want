#!/usr/bin/env python3
"""NAME
  flow/playbook.py: one low-dopamine state block at a time, read from the SSOT.

PURPOSE
  What this is: the command that hands the host model one playbook state block
  and its fitting interventions, or the crisis protocol when it wins.
  Why it exists: a live voice model cannot hold the whole playbook, and code,
  not the model, decides which block to show.
  Benefits: the right help for one state, a crisis reply that always wins,
  and wording that never pushes because a banned-word check scans the SSOT.

USAGE
  python3 flow/playbook.py block --state STATE_ID [--mode MODE] [--text-file FILE]
  python3 flow/playbook.py check
  Every command prints JSON. Values come from ssot/config.example.json through
  ssot/loader.py.

RECOMMENDED NEXT STEP
  Run: python3 flow/playbook.py check
"""
import argparse
import json
import re
import sys
from pathlib import Path
from typing import get_args

HERE = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (HERE / "flow", HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import reply_obligations as ro  # noqa: E402
import store  # noqa: E402
from ssot import loader  # noqa: E402
from ssot.models import CapacityMode  # noqa: E402

CURLY_QUOTES = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
})
LOW_CAPACITY_MODES = ("LIGHT", "MINIMUM")


class PlaybookError(store.StoreError):
    """Fail-closed playbook error naming what failed, why, and the one fix."""


def _plain(text):
    """Lower-case text with straight quotes and one space between words."""
    return " ".join(text.translate(CURLY_QUOTES).lower().split())


def has_crisis_phrase(text):
    """True when any crisis phrase appears in the text, ignoring quotes and case."""
    if not text:
        return False
    plain = _plain(text)
    return any(_plain(phrase) in plain
               for phrase in loader.load_config().playbook.crisis_phrases)


def _reference_value(value, key):
    """Read one field from a model or a plain dict."""
    if isinstance(value, dict):
        return value[key]
    return getattr(value, key)


def _resolve(config, dotted):
    """Follow a dotted path through models and dicts."""
    value = config
    for part in dotted.split("."):
        value = _reference_value(value, part)
    return value


def _walk(path, value):
    """Yield (path, text) for every string inside lists and dicts."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _walk(f"{path}.{key}", item)
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            yield from _walk(f"{path}[{index}]", item)


def _with_offer_filter(intervention, book):
    """Return one intervention as a plain dict with screen-only offers handled."""
    data = intervention.model_dump(mode="json")
    offers = []
    first_dropped = None
    for offer in intervention.example_spoken_offers:
        if any(phrase in offer for phrase in book.screen_only_phrases):
            if first_dropped is None:
                first_dropped = len(offers)
            continue
        offers.append(offer)
    if first_dropped is not None and intervention.id in book.spoken_equivalents:
        offers.insert(first_dropped, book.spoken_equivalents[intervention.id])
    data["example_spoken_offers"] = offers
    return data


def block(state_id, *, mode=None, answers_dir=None, text=None):
    """Return the crisis protocol or one state's block with fitting interventions."""
    config = loader.load_config()
    book = config.playbook
    if text and has_crisis_phrase(text):
        return {
            "ok": True,
            "command": "block",
            "kind": "crisis",
            "say": book.crisis_protocol,
            "next_step": "Give this reply now and stop coaching until the person is safe.",
        }
    states = {state.state_id: state for state in book.states}
    if state_id not in states:
        valid = ", ".join(state.state_id for state in book.states)
        raise PlaybookError(
            f"unknown state id {state_id!r}.",
            "blocks come from the playbook's states.",
            f"use one of: {valid}.",
        )
    if mode is None:
        if answers_dir is not None:
            import capacity
            mode = capacity.current(answers_dir)
        else:
            mode = config.capacity.default_mode
    allowed_modes = get_args(CapacityMode)
    if mode not in allowed_modes:
        raise PlaybookError(
            f"unknown capacity mode {mode!r}.",
            "a mode chooses which interventions come first.",
            f"use one of: {', '.join(allowed_modes)}.",
        )
    by_id = {item.id: item for item in book.interventions}
    chosen = []
    if mode in LOW_CAPACITY_MODES:
        for intervention_id in book.low_capacity_first:
            if intervention_id not in chosen:
                chosen.append(intervention_id)
        for item in book.interventions:
            if state_id in item.fitting_states and item.id not in chosen:
                chosen.append(item.id)
    else:
        chosen = [item.id for item in book.interventions
                  if state_id in item.fitting_states]
    interventions = [_with_offer_filter(by_id[intervention_id], book)
                     for intervention_id in chosen]
    is_overwhelm = state_id == book.offering.overwhelm_state
    out = {
        "ok": True,
        "command": "block",
        "kind": "state",
        "state": states[state_id].model_dump(mode="json"),
        "offer_count": (book.offering.overwhelm_count if is_overwhelm
                        else book.offering.default_count),
    }
    if is_overwhelm:
        out["rule_of_three"] = list(book.offering.rule_of_three)
    out["decline_reply"] = book.decline_reply
    out["follow_up_line"] = book.follow_up_line
    out["interventions"] = interventions
    out["next_step"] = "Offer one fitting intervention and wait for the person's yes."
    return out


def spoken_strings(config):
    """Yield (path, text) for framework-authored spoken strings in the SSOT."""
    book = config.playbook
    for dotted in book.framework_spoken_paths:
        yield from _walk(dotted, _resolve(config, dotted))
    for intervention in book.interventions:
        if intervention.source == "authored":
            for index, offer in enumerate(intervention.example_spoken_offers):
                yield (f"playbook.interventions.{intervention.id}."
                       f"example_spoken_offers[{index}]", offer)


def _banned_matches(text, groups):
    """Yield (phrase, replacements) for each banned phrase in text."""
    for group in groups:
        for phrase in group.phrases:
            pattern = rf"(?<!\w){re.escape(phrase)}(?!\w)"
            if re.search(pattern, text, re.IGNORECASE):
                yield phrase, group.replacements


def banned_words(text):
    """Yield (phrase, replacements) for each banned phrase found in text."""
    yield from _banned_matches(text, loader.load_config().playbook.banned_language)


def check(config=None):
    """Return the banned-word violations found in framework spoken strings."""
    config = config or loader.load_config()
    violations = []
    for path, text in spoken_strings(config):
        for phrase, replacements in _banned_matches(
                text, config.playbook.banned_language):
            violations.append({
                "path": path,
                "phrase": phrase,
                "replacements": list(replacements),
            })
    return violations


def main(argv=None) -> int:
    """Run one command and print its JSON."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers-dir", help="answers folder (default: configured)")
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("block", help="print one state block or the crisis reply")
    show.add_argument("--state", required=True)
    show.add_argument("--mode")
    show.add_argument("--text-file")
    commands.add_parser("check", help="scan spoken strings for banned words")
    args = parser.parse_args(argv)
    try:
        folder = ro.resolve_answers_dir(args.answers_dir)
        if args.command == "block":
            text = None
            if args.text_file:
                text = Path(args.text_file).read_text("utf-8")
            out = block(args.state, mode=args.mode, answers_dir=folder,
                        text=text)
        else:
            violations = check()
            out = {
                "ok": not violations,
                "command": "check",
                "violations": violations,
                "next_step": ("No banned words were found in the spoken strings."
                              if not violations else
                              "Replace each banned phrase with one of its listed replacements."),
            }
            if violations:
                print(json.dumps(out, indent=2, ensure_ascii=False))
                names = "; ".join(
                    f"{item['path']}: {item['phrase']!r} (use "
                    f"{', '.join(item['replacements'])})"
                    for item in violations)
                print(f"REFUSED: banned words found: {names}. Why: the playbook "
                      "never pushes with these words. Fix: replace each phrase "
                      "with one of its listed replacements.", file=sys.stderr)
                return 1
    except PlaybookError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except loader.SsotError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except ro.ObligationError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"REFUSED: cannot read the text file ({exc}). Why: the check needs "
              "the person's words. Fix: pass a readable --text-file.", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
