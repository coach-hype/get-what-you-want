"""Enforcement tests for the central SSOT spine (COA-1423).

What this is: the checks that keep ssot/ the only home for shared values.
Why it exists: a rule nobody runs is a rule that drifts.
How to use: python3 -m unittest tests.test_ssot_spine -v
Next step: on a failure, do exactly what its Fix: line says.
"""
import ast
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parent.parent
for folder in (ROOT, ROOT / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import mirror_setup  # noqa: E402
import registry as registry_mod  # noqa: E402
from ssot import export_schema, loader  # noqa: E402
from ssot.models import ConfigModel, RegistryModel  # noqa: E402

MODELS = {loader.REGISTRY_FILE: RegistryModel, loader.CONFIG_FILE: ConfigModel}
SSOT_BASENAMES = {Path(name).name for name in loader.SSOT_FILES} | {
    loader.LOCAL_CONFIG_NAME
}
OPENERS = {"open", "Path", "join", "load", "loads"}
READERS = {"read_text", "read_bytes", "open"}
SKIP_MARK = "# ssot-ok:"
MIN_TEXT = 12
MIN_NUMBER = 100


def python_files():
    """Every tracked or new Python file outside ssot/."""
    out = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "*.py"],
        cwd=ROOT, capture_output=True, text=True,
    )
    if out.returncode == 0:
        found = [ROOT / name for name in out.stdout.splitlines()]
    else:  # a copied bundle has no git
        found = [p for p in ROOT.rglob("*.py")
                 if not {".venv", ".worktrees"} & set(p.relative_to(ROOT).parts)]
    return sorted(p for p in found
                  if p.exists() and p.relative_to(ROOT).parts[0] != "ssot")


def ssot_copy(tmp):
    """Copy ssot/ into a temp folder that then works as a root."""
    shutil.copytree(ROOT / "ssot", Path(tmp) / "ssot",
                    ignore=shutil.ignore_patterns("__pycache__"))
    return Path(tmp)


def edit_json(root, name, change):
    """Apply change() to one SSOT file in a temp copy."""
    path = loader.ssot_paths(root)[name]
    data = json.loads(path.read_bytes())
    change(data)
    path.write_text(json.dumps(data), encoding="utf-8")


def path_uses(tree):
    """Yield (line, filename) for SSOT filenames used to build or open a path."""
    named = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and _filename(node.value):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    named[target.id] = _filename(node.value)

    def hit(node):
        return _filename(node) or named.get(getattr(node, "id", None))

    for node in ast.walk(tree):
        parts = []
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            parts = [node.left, node.right]
        elif isinstance(node, ast.Call):
            func = node.func
            name = getattr(func, "id", getattr(func, "attr", None))
            if name in OPENERS:
                parts = list(node.args)
            if isinstance(func, ast.Attribute) and name in READERS:
                parts.append(func.value)
        for part in parts:
            if hit(part):
                yield node.lineno, hit(part)


def _filename(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        if node.value.rsplit("/", 1)[-1] in SSOT_BASENAMES:
            return node.value
    return None


def database_opens(tree):
    """Yield the line of each direct sqlite3 connection."""
    names = {alias.asname or alias.name for node in ast.walk(tree)
             if isinstance(node, ast.Import)
             for alias in node.names if alias.name == "sqlite3"}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "sqlite3":
            if any(alias.name == "connect" for alias in node.names):
                yield node.lineno
        elif (isinstance(node, ast.Attribute) and node.attr == "connect"
              and getattr(node.value, "id", None) in names):
            yield node.lineno


def leaves(value, path):
    """Yield (key path, value) for every leaf of a JSON value."""
    if isinstance(value, dict):
        for key, item in value.items():
            yield from leaves(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from leaves(item, f"{path}[{index}]")
    else:
        yield path, value


def distinctive_values(config, registry):
    """Map each value that must not be copied to the key path that owns it."""
    owned = {}
    for path, value in leaves(config, "config"):
        if isinstance(value, str):
            keep = len(value) >= MIN_TEXT
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            keep = value != int(value) or abs(value) >= MIN_NUMBER
        else:
            keep = False
        if keep:
            owned.setdefault(value, path)
    for phase in registry["phases"]:
        for question in phase["questions"]:
            owned.setdefault(question["question"],
                             f"registry question {question['key']}")
    return owned


def copied_values(source, owned):
    """Yield (line, key path) for each owned value repeated in source."""
    tree = ast.parse(source)
    lines = source.splitlines()
    docstrings = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (isinstance(body, list) and body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)):
            docstrings.add(id(body[0].value))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or id(node) in docstrings:
            continue
        value = node.value
        if type(value) not in (str, int, float) or value not in owned:
            continue
        if not any(SKIP_MARK in line
                   for line in lines[node.lineno - 1:node.end_lineno]):
            yield node.lineno, owned[value]


class ModelTests(unittest.TestCase):
    def test_a_shipped_files_validate(self):
        for name, model in MODELS.items():
            with self.subTest(name):
                model.model_validate_json(loader.read_ssot_bytes(name))

    def test_b_unknown_keys_fail(self):
        changes = {
            loader.REGISTRY_FILE: [
                lambda d: d.update(surprise=1),
                lambda d: d["phases"][0]["questions"][0].update(surprise=1)],
            loader.CONFIG_FILE: [
                lambda d: d.update(surprise=1),
                lambda d: d["endpointing"].update(surprise=1)],
        }
        for name, edits in changes.items():
            for edit in edits:
                with self.subTest(name), tempfile.TemporaryDirectory() as td:
                    root = ssot_copy(td)
                    edit_json(root, name, edit)
                    raw = loader.read_ssot_bytes(name, root)
                    with self.assertRaises(ValidationError):
                        MODELS[name].model_validate_json(raw)

    def test_loaded_values_are_frozen(self):
        config = loader.load_config(root=ROOT)
        with self.assertRaises(ValidationError):
            config.timezone = "UTC"
        with self.assertRaises(ValidationError):
            config.endpointing.min_speech_ms = 1
        with self.assertRaises(AttributeError):
            config.commitments.lanes.append("later")
        with self.assertRaises(AttributeError):
            loader.load_registry().phases.append(None)

    def test_endpointing_only_keeps_min_speech_ms(self):
        config = loader.parse_config(loader.read_ssot_bytes(loader.CONFIG_FILE))
        self.assertEqual(
            set(type(config.endpointing).model_fields), {"min_speech_ms"})
        self.assertTrue(config.router.leading_fillers)
        self.assertTrue(config.router.late_addition_patterns)
        self.assertTrue(config.commitments.vague_markers)
        self.assertTrue(config.commitments.outward_action_words)

    def test_structured_commitment_fields_exist_in_the_registry(self):
        slots = {(q.key, slot.name) for phase in loader.load_registry().phases
                 for q in phase.questions for slot in q.slots}
        config = loader.parse_config(loader.read_ssot_bytes(loader.CONFIG_FILE))
        for field in config.commitments.structured_fields:
            self.assertIn((field.key, field.slot), slots)


class SchemaTests(unittest.TestCase):
    def test_c_committed_schemas_match_the_models(self):
        for name, model in export_schema.SCHEMA_MODELS.items():
            with self.subTest(name):
                committed = (export_schema.SCHEMA_DIR / name).read_text("utf-8")
                self.assertTrue(
                    committed == export_schema.render_schema(model),
                    f"ssot/schema/{name} does not match ssot/models.py. "
                    "Fix: run python -m ssot.export_schema")


class SingleDoorTests(unittest.TestCase):
    def test_d_only_the_loader_builds_ssot_paths(self):
        found = [f"{path.relative_to(ROOT)}:{line} uses {name!r} as a path. "
                 "Fix: use ssot/loader.py"
                 for path in python_files()
                 for line, name in path_uses(ast.parse(path.read_text("utf-8")))]
        self.assertEqual(found, [])

    def test_path_rule_catches_each_form(self):
        for source in ('open("registry.json")', 'base / "config.json"',
                       'NAME = "registry.json"\nbase / NAME',
                       'os.path.join(a, "ssot/config.example.json")',
                       'Path("registry.json").read_text()'):
            with self.subTest(source):
                self.assertTrue(list(path_uses(ast.parse(source))))
        self.assertFalse(list(path_uses(ast.parse('print("see registry.json")'))))

    def test_only_store_opens_the_database(self):
        found = [f"{path.relative_to(ROOT)}:{line} opens a database. "
                 "Fix: go through flow/store.py"
                 for path in python_files() if path != ROOT / "flow/store.py"
                 for line in database_opens(ast.parse(path.read_text("utf-8")))]
        self.assertEqual(found, [])
        for source in ("import sqlite3\nsqlite3.connect(p)",
                       "import sqlite3 as db\ndb.connect(p)",
                       "from sqlite3 import connect"):
            with self.subTest(source):
                self.assertTrue(list(database_opens(ast.parse(source))))

    def test_f_no_copied_values(self):
        owned = distinctive_values(
            *(loader.spoken_view(json.loads(loader.read_ssot_bytes(name)))
              for name in (loader.CONFIG_FILE, loader.REGISTRY_FILE)))
        found = [f"{path.relative_to(ROOT)}:{line} copies {key}. "
                 f"Fix: read {key} through ssot/loader.py"
                 for path in python_files()
                 for line, key in copied_values(path.read_text("utf-8"), owned)]
        self.assertEqual(found, [])

    def test_copy_rule_and_its_skip_mark(self):
        owned = {"a long shared phrase": "config.x", 2.5: "config.y"}
        self.assertEqual(list(copied_values('x = "a long shared phrase"', owned)),
                         [(1, "config.x")])
        self.assertEqual(list(copied_values("x = 2.5", owned)), [(1, "config.y")])
        self.assertEqual(
            list(copied_values("x = 2.5  # ssot-ok: unrelated ratio", owned)), [])

    def test_ssot_folder_holds_only_the_declared_data_files(self):
        data = {p.relative_to(ROOT).as_posix() for p in (ROOT / "ssot").glob("*")
                if p.suffix in {".json", ".yaml", ".yml", ".toml"}}
        self.assertEqual(data, {*loader.SSOT_FILES, loader.RULES_FILE})
        self.assertEqual((ROOT / "questions.json").resolve(),
                         loader.ssot_paths()[loader.REGISTRY_FILE].resolve())


class LoaderTests(unittest.TestCase):
    def test_e_code_reads_an_edited_copy(self):
        with tempfile.TemporaryDirectory() as td:
            root = ssot_copy(td)
            before = loader.parse_config(
                loader.read_ssot_bytes(loader.CONFIG_FILE, root)).endpointing
            path = loader.ssot_paths(root)[loader.CONFIG_FILE]
            self.assertEqual(loader.load_config(path, root).endpointing, before)
            edit_json(root, loader.CONFIG_FILE, lambda d: d["endpointing"].update(
                min_speech_ms=before.min_speech_ms + 1))
            config, used = registry_mod.load_config(root, path)
            self.assertEqual(used, path)
            self.assertEqual(config["endpointing"]["min_speech_ms"],
                             before.min_speech_ms + 1)
            edit_json(root, loader.REGISTRY_FILE, lambda d: d["phases"][0][
                "questions"][0].update(question="Edited?"))
            self.assertEqual(
                loader.load_registry(root).phases[0].questions[0].question,
                "Edited?")

    def test_bad_file_gives_one_plain_fix(self):
        with tempfile.TemporaryDirectory() as td:
            root = ssot_copy(td)
            edit_json(root, loader.CONFIG_FILE,
                      lambda d: d["schedule"].update(night_before="9pm"))
            path = loader.ssot_paths(root)[loader.CONFIG_FILE]
            with self.assertRaises(loader.SsotError) as caught:
                loader.load_config(path, root)
            text = str(caught.exception)
            self.assertIn("schedule.night_before", text)
            self.assertIn(loader.CONFIG_FILE, text)
            self.assertEqual(text.count("Fix:"), 1)

    def test_setup_page_embeds_the_exact_bytes(self):
        page = (ROOT / "setup.html").read_text("utf-8")
        embedded = {m["name"]: mirror_setup.html.unescape(m["body"]).encode()
                    for m in mirror_setup.PRE_RE.finditer(page)}
        for name in loader.SSOT_FILES:
            self.assertEqual(embedded[name], loader.read_ssot_bytes(name))


if __name__ == "__main__":
    unittest.main()
