"""Acceptance tests for COA-1407 Space mirror contract alignment.

All temporary answers live in fresh synthetic temp directories. Tests prove:
  - key drift between ssot/registry.json and the Space mirror contract is zero;
  - the contract reads keys from the registry (mutating a copy causes drift);
  - legacy aliases stay read-only and canonical rows win;
  - the mirror uses the effective answer hash from flow_runner receipts;
  - mirroring never writes the answers file or advances flow position.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _folder in (ROOT / "flow", ROOT):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

import space_mirror  # noqa: E402
from ssot import loader  # noqa: E402


def write_config(tmp, answers_dir):
    config = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE)))
    config["timezone"] = "Europe/London"
    config["timezone_label"] = "GMT"
    config["paths"]["answers_dir"] = str(answers_dir)
    path = Path(tmp) / loader.LOCAL_CONFIG_NAME
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return path


def runner_env(tmp, answers_dir, config_path):
    env = dict(os.environ)
    env["HOME"] = str(Path(tmp) / "fake-home")
    env["GET_WHAT_YOU_WANT_ANSWERS_DIR"] = str(answers_dir)
    env["GET_WHAT_YOU_WANT_CONFIG"] = str(config_path)
    return env


def run_runner(env, *args):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "flow_runner.py"), *args],
        env=env, capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


class SpaceContractDriftTests(unittest.TestCase):
    def test_registry_to_space_contract_key_drift_is_zero(self):
        report = space_mirror.check_contract(ROOT)
        self.assertTrue(report["ok"], report["drift"])
        self.assertEqual(report["key_drift"], 0)
        self.assertEqual(report["registry_questions"], 30)
        self.assertEqual(report["space_fields"], 27)
        self.assertEqual(
            report["chat_only_keys"],
            ["nb_fixed", "nb_nonnegotiables",  # ssot-ok: registry keys
             "nb_blocks", "nb_rest_first"],
        )
        self.assertEqual(report["space_only_keys"], ["eve_constraints"])
        self.assertFalse(report["authoritative"])
        self.assertTrue(report["may_lag"])
        self.assertFalse(report["advances_flow_position"])
        self.assertEqual(report["drift"]["totals"], {
            "registry_to_contract": 0,
            "space_vocabulary": 0,
            "legacy_aliases": 0,
        })

    def test_contract_keys_are_read_from_registry_not_hardcoded(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            registry = loader.spoken_view(json.loads(loader.read_ssot_bytes(loader.REGISTRY_FILE)))
            registry["phases"][0]["questions"][0]["key"] = "pain_tolerate_drifted"
            copy = loader.ssot_paths(tmp)[loader.REGISTRY_FILE]
            copy.parent.mkdir()
            copy.write_text(json.dumps(registry, indent=2), encoding="utf-8")
            report = space_mirror.check_contract(tmp, ROOT / "space-src")
            self.assertFalse(report["ok"])
            self.assertGreater(report["key_drift"], 0)
            va = report["drift"]["space_vocabulary"]["question_union"]
            self.assertIn("pain_tolerate_drifted", va["missing"])
            self.assertIn("pain_tolerate", va["unexpected"])

    def test_legacy_aliases_are_read_only_and_target_canonical_keys(self):
        contract = space_mirror.build_contract(ROOT)
        self.assertEqual(
            contract["legacy_aliases"],
            space_mirror._read_space_vocabulary(ROOT / "space-src")["legacy_aliases"],
        )
        self.assertTrue(contract["legacy_aliases_read_only"])
        canonical = set(contract["canonical_keys"])
        for alias, target in contract["legacy_aliases"].items():
            self.assertNotIn(alias, canonical)
            self.assertIn(target, canonical)
            self.assertIn(target, contract["space_keys"])
        self.assertTrue(contract["effective_answer_hash"]["matches_runner_receipt_field"],
                        "answer_sha256")

    def test_legacy_alias_mirrors_without_mutating_stored_text(self):
        text = (
            "# Answers 2026-12-27\n\n"
            "### OLD complaints — scheduled first thing GMT, actual 07:50 GMT\n"
            "  synthetic legacy complaint answer  \n"
        )
        contract = space_mirror.build_contract(ROOT)
        plan = space_mirror.build_mirror_plan(text, "2026-12-27", contract)
        self.assertEqual(len(plan["items"]), 1)
        item = plan["items"][0]
        self.assertEqual(item["questionKey"], "pain_complaints")
        self.assertEqual(item["sourceKey"], "complaints")
        self.assertTrue(item["legacyAliasApplied"])
        self.assertEqual(item["answer"], "synthetic legacy complaint answer")
        self.assertEqual(
            item["effective_answer_sha256"],
            space_mirror.effective_answer_sha256("synthetic legacy complaint answer"),
        )

    def test_canonical_row_wins_over_legacy_row_regardless_of_order(self):
        contract = space_mirror.build_contract(ROOT)
        canonical_first = (
            "# Answers 2026-12-27\n\n"
            "### M02 pain_complaints — scheduled first thing GMT, actual 08:00 GMT\n"
            "synthetic canonical answer\n\n"
            "### OLD complaints — scheduled first thing GMT, actual 07:55 GMT\n"
            "synthetic legacy answer\n"
        )
        legacy_first = (
            "# Answers 2026-12-27\n\n"
            "### OLD complaints — scheduled first thing GMT, actual 07:55 GMT\n"
            "synthetic legacy answer\n\n"
            "### M02 pain_complaints — scheduled first thing GMT, actual 08:00 GMT\n"
            "synthetic canonical answer\n"
        )
        for text in (canonical_first, legacy_first):
            plan = space_mirror.build_mirror_plan(text, "2026-12-27", contract)
            self.assertEqual(len(plan["items"]), 1)
            self.assertEqual(plan["items"][0]["sourceKey"], "pain_complaints")
            self.assertEqual(plan["items"][0]["answer"], "synthetic canonical answer")


class EffectiveAnswerHashTests(unittest.TestCase):
    def test_mirror_uses_runner_effective_answer_hash_for_single_answer(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            answers_dir = tmp / "answers"
            answers_dir.mkdir()
            config_path = write_config(tmp, answers_dir)
            env = runner_env(tmp, answers_dir, config_path)
            answer_file = tmp / "answer.txt"
            answer_file.write_text("  synthetic single answer  \n\n", encoding="utf-8")
            receipt = run_runner(
                env, "--date", "2026-12-27", "--log", "pain_tolerate",
                "--actual-at", "07:40", "--answer-file", str(answer_file),
            )
            expected = space_mirror.effective_answer_sha256("synthetic single answer")
            self.assertEqual(receipt["answer_sha256"], expected)
            plan = space_mirror.plan_answers_file(
                answers_dir / "answers-2026-12-27.md"
            )
            self.assertEqual(len(plan["items"]), 1)
            item = plan["items"][0]
            self.assertEqual(item["answer"], "synthetic single answer")
            self.assertEqual(item["effective_answer_sha256"], receipt["answer_sha256"])
            self.assertFalse(plan["authoritative"])
            self.assertTrue(plan["may_lag"])
            self.assertFalse(plan["advances_flow_position"])
            self.assertFalse(plan["writes_answers_file"])

    def test_mirror_uses_runner_effective_answer_hash_for_assembled_slots(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            answers_dir = tmp / "answers"
            answers_dir.mkdir()
            config_path = write_config(tmp, answers_dir)
            env = runner_env(tmp, answers_dir, config_path)
            first = tmp / "first.txt"
            first.write_text("synthetic morning answer", encoding="utf-8")
            run_runner(
                env, "--date", "2026-12-27", "--log", "pain_tolerate",
                "--actual-at", "07:40", "--answer-file", str(first),
            )
            fragments = [
                ("complaints", "synthetic complaint alpha"),
                ("complaints", "synthetic complaint beta"),
                ("complaints", "synthetic complaint gamma"),
                ("unchanged", "synthetic unchanged detail"),
            ]
            for idx, (slot, text) in enumerate(fragments):
                frag_file = tmp / f"frag-{idx}.txt"
                frag_file.write_text(text, encoding="utf-8")
                run_runner(
                    env, "--date", "2026-12-27", "--partial", "pain_complaints",
                    "--slot", slot, "--actual-at", f"08:0{idx}",
                    "--answer-file", str(frag_file),
                )
            receipt = run_runner(
                env, "--date", "2026-12-27", "--log", "pain_complaints",
                "--actual-at", "08:10",
            )
            assembled = (
                "[complaints]\nsynthetic complaint alpha\n"
                "synthetic complaint beta\nsynthetic complaint gamma\n\n"
                "[unchanged]\nsynthetic unchanged detail"
            )
            expected = space_mirror.effective_answer_sha256(assembled)
            self.assertEqual(receipt["answer_sha256"], expected)
            plan = space_mirror.plan_answers_file(
                answers_dir / "answers-2026-12-27.md"
            )
            by_key = {item["questionKey"]: item for item in plan["items"]}
            self.assertEqual(
                by_key["pain_complaints"]["effective_answer_sha256"],
                receipt["answer_sha256"],
            )
            self.assertEqual(by_key["pain_complaints"]["answer"], assembled)
            # Partial fragments and nudge markers are never mirrored as answers.
            self.assertEqual(sorted(by_key), ["pain_complaints", "pain_tolerate"])


class MirrorNeverAdvancesFlowTests(unittest.TestCase):
    def test_mirror_is_read_only_and_never_advances_position(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            answers_dir = tmp / "answers"
            answers_dir.mkdir()
            config_path = write_config(tmp, answers_dir)
            env = runner_env(tmp, answers_dir, config_path)
            answer_file = tmp / "answer.txt"
            answer_file.write_text("synthetic immutable answer", encoding="utf-8")
            receipt = run_runner(
                env, "--date", "2026-12-27", "--log", "pain_tolerate",
                "--actual-at", "07:40", "--answer-file", str(answer_file),
            )
            answers_path = answers_dir / "answers-2026-12-27.md"
            before_bytes = answers_path.read_bytes()
            before_status = run_runner(env, "--date", "2026-12-27", "--status")
            before_next = run_runner(env, "--date", "2026-12-27", "--next")
            self.assertEqual(before_next["next_key"], "pain_complaints")

            saved = []

            def save_answer(payload):
                saved.append(payload)
                return {"ok": True, "cleared": False}

            mirror_receipt = space_mirror.mirror_answers_file(
                answers_path, save_answer=save_answer
            )
            self.assertEqual(mirror_receipt["planned"], 1)
            self.assertEqual(len(mirror_receipt["mirrored"]), 1)
            self.assertEqual(mirror_receipt["lagging"], [])
            self.assertEqual(mirror_receipt["mirrored"][0]["effective_answer_sha256"],
                             receipt["answer_sha256"])
            self.assertFalse(mirror_receipt["authoritative"])
            self.assertTrue(mirror_receipt["may_lag"])
            self.assertFalse(mirror_receipt["advances_flow_position"])
            self.assertFalse(mirror_receipt["writes_answers_file"])
            self.assertFalse(mirror_receipt["dry_run"])
            self.assertEqual(saved, [{
                "entryDate": "2026-12-27",
                "section": "morning",
                "questionKey": "pain_tolerate",
                "answer": "synthetic immutable answer",
            }])
            self.assertEqual(answers_path.read_bytes(), before_bytes)
            self.assertEqual(
                run_runner(env, "--date", "2026-12-27", "--status"), before_status
            )
            self.assertEqual(
                run_runner(env, "--date", "2026-12-27", "--next"), before_next
            )

    def test_failed_mirror_lags_and_never_breaks_logging_position(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            answers_dir = tmp / "answers"
            answers_dir.mkdir()
            config_path = write_config(tmp, answers_dir)
            env = runner_env(tmp, answers_dir, config_path)
            answer_file = tmp / "answer.txt"
            answer_file.write_text("synthetic answer survives", encoding="utf-8")
            run_runner(
                env, "--date", "2026-12-27", "--log", "pain_tolerate",
                "--actual-at", "07:40", "--answer-file", str(answer_file),
            )
            answers_path = answers_dir / "answers-2026-12-27.md"
            before_bytes = answers_path.read_bytes()
            before_next = run_runner(env, "--date", "2026-12-27", "--next")

            def offline(payload):
                raise RuntimeError("space unavailable (synthetic)")

            receipt = space_mirror.mirror_answers_file(
                answers_path, save_answer=offline
            )
            self.assertEqual(receipt["mirrored"], [])
            self.assertEqual(len(receipt["lagging"]), 1)
            self.assertIn("synthetic", receipt["lagging"][0]["error"])
            self.assertTrue(receipt["may_lag"])
            self.assertFalse(receipt["authoritative"])
            self.assertFalse(receipt["advances_flow_position"])
            self.assertEqual(answers_path.read_bytes(), before_bytes)
            self.assertEqual(
                run_runner(env, "--date", "2026-12-27", "--next"), before_next
            )

    def test_dry_run_writes_nothing_and_skips_chat_only_keys(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            answers_path = tmp / "answers-2026-12-27.md"
            text = (
                "# Answers 2026-12-27\n\n"
                "### M01 pain_tolerate — scheduled first thing GMT, actual 07:40 GMT\n"
                "synthetic answer\n\n"
                "### M02 pain_complaints — skipped (no answer)\n\n"
                "### NB1 nb_fixed — scheduled 20:45 GMT, actual 20:50 GMT\n"
                "synthetic night before answer\n"
            )
            answers_path.write_text(text, encoding="utf-8")
            before = answers_path.read_bytes()
            receipt = space_mirror.mirror_answers_file(answers_path)
            self.assertTrue(receipt["dry_run"])
            self.assertEqual(receipt["planned"], 1)
            self.assertEqual(receipt["items"][0]["questionKey"], "pain_tolerate")
            reasons = {s["key"]: s["reason"] for s in receipt["skipped"]}
            self.assertEqual(reasons["nb_fixed"], "chat_only_no_space_field")
            self.assertEqual(reasons["pain_complaints"], "skipped")
            self.assertEqual(answers_path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
