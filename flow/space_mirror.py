#!/usr/bin/env python3
"""Space mirror contract and read-only answer mirror planner.

What this is: the machine-checked contract between ssot/registry.json (the
canonical question registry) and the optional Space mirror
(space-src/data.ts, space-src/analysis.ts, and docs/3-reference/data-contract.md).

Why it exists: the answers file plus the runner's hash receipt is the sole
source of truth. The Space is an optional mirror that may lag and is never
authoritative. Its vocabulary must not drift from the registry: every page
field uses an exact registry key, except the one documented Space-only field
(eve_constraints), while night-before questions stay chat-only. Pre-canonical
Space keys stay readable through a read-only legacy alias map; aliases never
become canonical keys and never rewrite stored answers.

The mirror also never advances flow position: this module only reads an
answers file, computes the effective answer hash exactly as flow_runner's
`answer_sha256` receipt does (sha256 of the stripped, final answer text), and
emits payloads for the Space `saveAnswer` action. It never writes the answers
file, never appends headers, and never invokes flow_runner.

How to use:
  python3 flow/space_mirror.py --check
  python3 flow/space_mirror.py --contract
  python3 flow/space_mirror.py --answers-file PATH [--date YYYY-MM-DD]
Portable: Python 3 + requirements.txt.
One next step: run `python3 flow/space_mirror.py --check`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # the repository root
for _folder in (BASE_DIR / "flow", BASE_DIR):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import registry as registry_mod  # noqa: E402
import repair_amend as repair_mod  # noqa: E402

CONTRACT_VERSION = "1.0.0"
SPACE_SRC_DIR = BASE_DIR / "space-src"

# Registry phase -> Space page section. night_before is chat-only by the
# 27-vs-30 reconciliation in docs/3-reference/data-contract.md: 27 = 30 - 4 + 1.
SPACE_PHASE_TO_SECTION = {
    "morning_excavation": "morning",
    "daytime": "daytime",
    "evening_synthesis": "evening",
}
# The one documented Space-only evening field, kept because the Space form has
# it and the chat evening seven does not (docs/3-reference/data-contract.md section 3).
SPACE_ONLY_KEYS = ("eve_constraints",)
SPACE_ONLY_SECTIONS = {"eve_constraints": "evening"}

# Read-only aliases from pre-canonical keys (docs/3-reference/data-contract.md section 4).
# They normalize reads for display/mirroring; stored text and rows are never
# altered, and aliases are never part of the canonical vocabulary.
LEGACY_KEY_ALIASES = {
    "q1_dissatisfaction": "pain_tolerate",
    "q2_complaints": "pain_complaints",
    "complaints": "pain_complaints",
    "q3_behavior_conclusion": "pain_behavior",
    "q4_truth": "pain_truth",
    "who_living": "anti_person",
    "identity_give_up": "anti_identity",
    "embarrassing_reason": "anti_embarrassing",
    "self_protection": "anti_protecting",
    "vision_believe": "vision_week",
    "avoiding_1100": "day_1100",
    "filmed": "day_1330",
    "toward_1515": "day_1515",
    "pretending_1700": "day_1700",
    "pretending": "day_1700",
    "identity_protection": "day_1930",
    "alive_dead": "day_2100",
}

EFFECTIVE_ANSWER_HASH = {
    "algorithm": "sha256",
    "input": "answer.strip().encode('utf-8')",
    "matches_runner_receipt_field": "answer_sha256",
}

LOG_HEADER_RE = re.compile(r"^### (\S+) (\S+) — (.+)$")
HEADER_RE = re.compile(r"^#{3,4} .*$", re.M)
DATE_RE = re.compile(r"^# Answers (\d{4}-\d{2}-\d{2})\s*$", re.M)
FILENAME_DATE_RE = re.compile(r"answers-(\d{4}-\d{2}-\d{2})\.md$")
UNION_RE = re.compile(r"export type QuestionKey =\s*((?:\s*\|\s*\"[^\"]+\")+)")
QUESTIONS_BLOCK_RE = re.compile(r"export const QUESTIONS: Question\[\] = \[(.*?)\n\];", re.S)
ALIAS_BLOCK_RE = re.compile(
    r"const LEGACY_KEY_ALIASES: Record<string, string> = \{(.*?)\};", re.S
)
ALIAS_PAIR_RE = re.compile(r'(\w+):\s*"([^"]+)"')
CLOUD_KEYS_RE = re.compile(r"questionKeys: \[([^\]]+)\]")


def effective_answer_sha256(answer):
    """Hash the final effective answer text exactly like flow_runner does."""
    return hashlib.sha256((answer or "").strip().encode("utf-8")).hexdigest()


def canonical_key(key):
    """Read-side alias normalization; never mutates stored input."""
    return LEGACY_KEY_ALIASES.get(key, key)


def _registry_entries(registry):
    entries = []
    for phase in registry["phases"]:
        pid = phase["phase"]
        for q in phase["questions"]:
            entries.append({
                "key": q["key"],
                "id": q["id"],
                "phase": pid,
                "section": SPACE_PHASE_TO_SECTION.get(pid),
            })
    return entries


def build_contract(base_dir=None):
    """Build the mirror contract from ssot/registry.json (the key authority)."""
    base = Path(base_dir) if base_dir else BASE_DIR
    registry = registry_mod.load_registry(base)
    entries = _registry_entries(registry)
    canonical_keys = [e["key"] for e in entries]
    page_keys = [e["key"] for e in entries if e["section"]]
    chat_only_keys = [e["key"] for e in entries if not e["section"]]
    space_keys = page_keys + list(SPACE_ONLY_KEYS)
    key_sections = {e["key"]: e["section"] for e in entries if e["section"]}
    key_sections.update(SPACE_ONLY_SECTIONS)
    return {
        "contract": "get-what-you-want-space-mirror",
        "contract_version": CONTRACT_VERSION,
        "source_registry": registry_mod.REGISTRY_FILENAME,
        "registry_version": registry.get("registry_version"),
        "questions_version": registry.get("version"),
        "authoritative": False,
        "may_lag": True,
        "advances_flow_position": False,
        "writes_answers_file": False,
        "legacy_aliases_read_only": True,
        "effective_answer_hash": dict(EFFECTIVE_ANSWER_HASH),
        "canonical_keys": canonical_keys,
        "space_keys": space_keys,
        "chat_only_keys": chat_only_keys,
        "space_only_keys": list(SPACE_ONLY_KEYS),
        "key_sections": key_sections,
        "legacy_aliases": dict(LEGACY_KEY_ALIASES),
    }


def _read_space_vocabulary(space_src_dir):
    src = Path(space_src_dir)
    data_ts = (src / "data.ts").read_text(encoding="utf-8")
    analysis_ts = (src / "analysis.ts").read_text(encoding="utf-8")
    union_match = UNION_RE.search(data_ts)
    union_keys = re.findall(r'"([^"]+)"', union_match.group(1)) if union_match else []
    questions_match = QUESTIONS_BLOCK_RE.search(data_ts)
    question_keys = (
        re.findall(r'key: "([^"]+)"', questions_match.group(1))
        if questions_match else []
    )
    cloud_keys = [
        k.strip().strip('"')
        for block in CLOUD_KEYS_RE.findall(data_ts)
        for k in block.split(",")
        if k.strip()
    ]
    alias_match = ALIAS_BLOCK_RE.search(analysis_ts)
    aliases = (
        dict(ALIAS_PAIR_RE.findall(alias_match.group(1)))
        if alias_match else {}
    )
    return {
        "question_union": union_keys,
        "questions": question_keys,
        "cloud_categories": cloud_keys,
        "legacy_aliases": aliases,
    }


def check_contract(base_dir=None, space_src_dir=None):
    """Compare registry-derived contract with the Space vocabulary (drift)."""
    base = Path(base_dir) if base_dir else BASE_DIR
    src = Path(space_src_dir) if space_src_dir else (
        SPACE_SRC_DIR if base == BASE_DIR else base / "space-src"
    )
    contract = build_contract(base)
    vocabulary = _read_space_vocabulary(src)

    expected_space = contract["space_keys"]
    source_lists = {
        "question_union": vocabulary["question_union"],
        "questions": vocabulary["questions"],
        "cloud_categories": vocabulary["cloud_categories"],
    }
    vocabulary_drift = {}
    for name, keys in source_lists.items():
        missing = [k for k in expected_space if k not in keys]
        unexpected = [k for k in dict.fromkeys(keys) if k not in expected_space]
        duplicates = sorted({k for k in keys if keys.count(k) > 1})
        order_ok = keys == expected_space
        vocabulary_drift[name] = {
            "missing": missing,
            "unexpected": unexpected,
            "duplicates": duplicates,
            "order_matches": order_ok,
            "count": len(keys),
        }

    contract_aliases = contract["legacy_aliases"]
    space_aliases = vocabulary["legacy_aliases"]
    alias_missing = sorted(set(contract_aliases) - set(space_aliases))
    alias_extra = sorted(set(space_aliases) - set(contract_aliases))
    alias_mismatch = sorted(
        k for k in contract_aliases
        if k in space_aliases and space_aliases[k] != contract_aliases[k]
    )
    canonical = set(contract["canonical_keys"])
    invalid_alias_targets = sorted(
        k for k, target in contract_aliases.items()
        if target not in canonical or target not in contract["space_keys"]
    )
    alias_collides = sorted(k for k in contract_aliases if k in canonical)

    # Registry-to-contract key drift: every registry page-phase key must be in
    # contract space_keys and every non-space-only contract key must come from
    # the registry.
    registry_page_keys = [k for k in contract["canonical_keys"] if k in contract["key_sections"]]
    space_without_only = [k for k in contract["space_keys"] if k not in contract["space_only_keys"]]
    registry_to_contract = {
        "missing_from_contract": [k for k in registry_page_keys if k not in space_without_only],
        "unexpected_in_contract": [k for k in space_without_only if k not in registry_page_keys],
        "chat_only_keys": list(contract["chat_only_keys"]),
        "space_only_keys": list(contract["space_only_keys"]),
    }

    drift_parts = {
        "registry_to_contract": (
            len(registry_to_contract["missing_from_contract"])
            + len(registry_to_contract["unexpected_in_contract"])
        ),
        "space_vocabulary": 0,
        "legacy_aliases": (
            len(alias_missing) + len(alias_extra) + len(alias_mismatch)
            + len(invalid_alias_targets) + len(alias_collides)
        ),
    }
    vocab_total = 0
    for report in vocabulary_drift.values():
        vocab_total += (
            len(report["missing"]) + len(report["unexpected"])
            + len(report["duplicates"])
            + (0 if report["order_matches"] else 1)
        )
    drift_parts["space_vocabulary"] = vocab_total
    key_drift = sum(drift_parts.values())
    ok = key_drift == 0
    return {
        "ok": ok,
        "key_drift": key_drift,
        "registry_questions": len(contract["canonical_keys"]),
        "space_fields": len(contract["space_keys"]),
        "chat_only_keys": list(contract["chat_only_keys"]),
        "space_only_keys": list(contract["space_only_keys"]),
        "effective_answer_hash": contract["effective_answer_hash"],
        "authoritative": False,
        "may_lag": True,
        "advances_flow_position": False,
        "drift": {
            "registry_to_contract": registry_to_contract,
            "space_vocabulary": vocabulary_drift,
            "legacy_aliases": {
                "missing_in_space": alias_missing,
                "unexpected_in_space": alias_extra,
                "mismatched_targets": alias_mismatch,
                "invalid_targets": invalid_alias_targets,
                "alias_collides_with_canonical": alias_collides,
                "read_only": True,
            },
            "totals": drift_parts,
        },
    }


def build_mirror_plan(text, date, contract):
    """Read answers text and return Space saveAnswer payloads + skips.

    Effective answers replay original logged text plus append-only amendment
    records; the mirrored answer and hash are always the effective answer.
    """
    date = date or ""
    headers = list(HEADER_RE.finditer(text))
    records = {}
    skipped = []
    registry_keys = set(contract["canonical_keys"])
    space_keys = set(contract["space_keys"])
    chat_only = set(contract["chat_only_keys"])
    key_sections = contract["key_sections"]
    effective = {}
    for canonical in contract["canonical_keys"]:
        try:
            item = repair_mod._effective_for_key(text, canonical)
        except repair_mod.RepairError:
            item = None
        if item is not None:
            effective[canonical] = item
    for idx, match in enumerate(headers):
        header = match.group(0)
        logged = LOG_HEADER_RE.match(header)
        if not logged:
            continue
        qid, raw_key, rest = logged.group(1), logged.group(2), logged.group(3)
        if "skipped" in rest.lower().split():
            skipped.append({"id": qid, "key": raw_key, "reason": "skipped"})
            continue
        body_start = match.end()
        if text[body_start:body_start + 1] == "\n":
            body_start += 1
        next_start = headers[idx + 1].start() if idx + 1 < len(headers) else len(text)
        answer = text[body_start:next_start].strip()
        if not answer:
            skipped.append({"id": qid, "key": raw_key, "reason": "empty_answer"})
            continue
        key = canonical_key(raw_key)
        if key in chat_only:
            skipped.append({"id": qid, "key": raw_key, "reason": "chat_only_no_space_field"})
            continue
        if key not in space_keys or key not in registry_keys and key not in contract["space_only_keys"]:
            skipped.append({"id": qid, "key": raw_key, "reason": "unknown_key"})
            continue
        section = key_sections.get(key)
        if not section:
            skipped.append({"id": qid, "key": raw_key, "reason": "no_space_section"})
            continue
        effective_item = effective.get(key)
        if effective_item is not None:
            answer = effective_item["text"]
        digest = effective_answer_sha256(answer)
        slot_key = (date, key)
        existing = records.get(slot_key)
        is_canonical_row = raw_key == key
        if existing is not None:
            existing_is_canonical = existing["sourceKey"] == key
            # Canonical-row-wins dedupe: a stored canonical row beats a
            # legacy alias row for the same day/question regardless of order.
            if existing_is_canonical and not is_canonical_row:
                skipped.append({
                    "id": qid, "key": raw_key,
                    "reason": "superseded_by_canonical_row",
                })
                continue
            if is_canonical_row and not existing_is_canonical:
                records.pop(slot_key)
        records[slot_key] = {
            "entryDate": date,
            "section": section,
            "questionKey": key,
            "sourceKey": raw_key,
            "legacyAliasApplied": raw_key != key,
            "answer": answer,
            "effective_answer_sha256": digest,
            "answer_sha256": digest,
            "original_answer_sha256": (
                effective_item["original_sha256"] if effective_item is not None
                else digest
            ),
            "amendment_ids": (
                list(effective_item["amendments"]) if effective_item is not None
                else []
            ),
        }
    effective_state_hash = repair_mod.aggregate_effective_sha256(
        list(effective.values())
    )
    amended_keys = sorted(
        key for key, item in effective.items() if item.get("amendments")
    )
    items = list(records.values())
    hash_match = all(
        effective.get(item["questionKey"], {}).get("effective_sha256")
        in (None, item["effective_answer_sha256"])
        for item in items
    )
    return {
        "date": date,
        "authoritative": False,
        "may_lag": True,
        "advances_flow_position": False,
        "writes_answers_file": False,
        "effective_answer_hash": dict(contract["effective_answer_hash"]),
        "effective_answer_state_sha256": effective_state_hash,
        "amended_keys": amended_keys,
        "mirror_effective_hash_matches_state": hash_match,
        "items": items,
        "skipped": skipped,
    }


def _date_for_file(path, text):
    match = FILENAME_DATE_RE.search(Path(path).name)
    if match:
        return match.group(1)
    match = DATE_RE.search(text)
    return match.group(1) if match else ""


def plan_answers_file(path, contract=None, date=None):
    """Read an answers file and return mirror payloads; writes nothing."""
    contract = contract or build_contract(BASE_DIR)
    source = Path(path)
    text = source.read_text(encoding="utf-8")
    plan = build_mirror_plan(text, date or _date_for_file(source, text), contract)
    plan["source_file"] = str(source)
    return plan


def mirror_answers_file(path, save_answer=None, contract=None, date=None):
    """Mirror one answers file through an optional saveAnswer adapter.

    Read-only with respect to the answers file and flow position: the source
    file is never written, and adapter failures are recorded as lagging, not
    raised into the logging path. With no adapter this is a dry run.
    """
    plan = plan_answers_file(path, contract=contract, date=date)
    receipt = {
        "source_file": plan["source_file"],
        "date": plan["date"],
        "authoritative": False,
        "may_lag": True,
        "advances_flow_position": False,
        "writes_answers_file": False,
        "dry_run": save_answer is None,
        "effective_answer_hash": plan["effective_answer_hash"],
        "effective_answer_state_sha256": plan["effective_answer_state_sha256"],
        "amended_keys": plan["amended_keys"],
        "mirror_effective_hash_matches_state": plan[
            "mirror_effective_hash_matches_state"
        ],
        "planned": len(plan["items"]),
        "mirrored": [],
        "lagging": [],
        "skipped": plan["skipped"],
    }
    if save_answer is None:
        receipt["items"] = plan["items"]
        return receipt
    for item in plan["items"]:
        payload = {
            "entryDate": item["entryDate"],
            "section": item["section"],
            "questionKey": item["questionKey"],
            "answer": item["answer"],
        }
        try:
            response = save_answer(payload)
        except Exception as e:  # mirror may lag; never breaks logging
            receipt["lagging"].append({
                "entryDate": item["entryDate"],
                "questionKey": item["questionKey"],
                "effective_answer_sha256": item["effective_answer_sha256"],
                "error": str(e),
            })
            continue
        if isinstance(response, dict) and response.get("ok") is False:
            receipt["lagging"].append({
                "entryDate": item["entryDate"],
                "questionKey": item["questionKey"],
                "effective_answer_sha256": item["effective_answer_sha256"],
                "error": "space saveAnswer returned ok:false",
            })
            continue
        receipt["mirrored"].append({
            "entryDate": item["entryDate"],
            "section": item["section"],
            "questionKey": item["questionKey"],
            "effective_answer_sha256": item["effective_answer_sha256"],
            "answer_sha256": item["answer_sha256"],
            "response": response,
        })
    return receipt


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="verify zero key drift between registry and Space contract")
    ap.add_argument("--contract", action="store_true",
                    help="print the registry-derived mirror contract")
    ap.add_argument("--answers-file", help="answers file to plan (read-only)")
    ap.add_argument("--date", help="override date for --answers-file")
    args = ap.parse_args(argv)
    if args.check:
        report = check_contract(BASE_DIR)
        print(json.dumps(report, indent=2))
        return 0 if report["ok"] else 1
    if args.contract:
        print(json.dumps(build_contract(BASE_DIR), indent=2))
        return 0
    if args.answers_file:
        plan = plan_answers_file(args.answers_file, date=args.date)
        print(json.dumps(plan, indent=2))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
