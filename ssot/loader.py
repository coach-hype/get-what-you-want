"""The one door to the SSOT data files.

What this is: the only code that opens ssot/registry.json,
ssot/config.example.json, or a person's own config.json.
Why it exists: a second reader could skip validation or read a stale copy.
Benefits: every value is checked, frozen, and read from one place, and every
failure says what broke and the one fix.
How to use:
  from ssot import loader
  loader.load_config().endpointing.min_speech_ms
  loader.load_registry(root=some_copy)   # a folder that holds ssot/
Next step: to add a value, edit ssot/models.py and the JSON file, then run
python3 -m ssot.export_schema.
"""
import hashlib
import json
import os
import sys
from functools import partial
from pathlib import Path

from ssot import LOWEST_PYTHON

if sys.version_info < LOWEST_PYTHON:
    raise SystemExit(
        "REFUSED: this is Python %d.%d." % sys.version_info[:2]
        + " Why: the packages this needs do not run on it. Fix: install Python "
        "%d.%d or newer, then follow step 1 of INSTALL.md with it." % LOWEST_PYTHON)

try:
    from pydantic import ValidationError
except ModuleNotFoundError as exc:
    if exc.name != "pydantic":
        raise
    raise SystemExit(
        "REFUSED: Pydantic is not installed for this Python. Why: it checks "
        "every question and setting before use. Fix: run python3 -m venv .venv "
        "&& . .venv/bin/activate && pip install -r requirements.txt, then "
        "re-run."
    ) from exc

from ssot.models import ConfigModel, LanguageRulesModel, RegistryModel

REPO_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_FILE = "ssot/registry.json"
CONFIG_FILE = "ssot/config.example.json"
SSOT_FILES = (REGISTRY_FILE, CONFIG_FILE)
RULES_FILE = "ssot/language_rules.json"
# Settings only the person can answer. They are never filled from the example.
PERSONAL = ("paths", "person", "schedule", "space", "timezone", "timezone_label")
# Settings an earlier version had. An own config.json that still has them works.
# Add a name here when you remove a setting from ssot/models.py.
RETIRED = {"endpointing": (
    "base_ms", "min_ms", "max_ms", "reflection_multiplier", "low_capacity_multiplier",
    "assent_multiplier", "dysfluency_extension_ms", "turn_type_by_phase")}
LOCAL_CONFIG_NAME = "config.json"
CONFIG_ENV = "GET_WHAT_YOU_WANT_CONFIG"

_CACHE = {}


class SsotError(Exception):
    """Fail-closed error naming what failed, why, and the one fix."""

    def __init__(self, message, why, fix):
        super().__init__(f"{message} Why: {why} Fix: {fix}")


def _root(root):
    return Path(root) if root else REPO_ROOT


def ssot_paths(root: Path | None = None) -> dict[str, Path]:
    """Map each SSOT file name to its path under root (default: this repo)."""
    base = _root(root)
    return {name: base / name for name in SSOT_FILES}


def _read(path, name):
    try:
        return Path(path).read_bytes()
    except FileNotFoundError as exc:
        raise SsotError(
            f"{name} not found: {path}.",
            "it is canonical state and will not be guessed.",
            f"restore {name} and re-run.",
        ) from exc
    except OSError as exc:
        raise SsotError(
            f"cannot read {name} {path} (error: {exc}).",
            "an unreadable file would make the flow drift or fail open.",
            f"make {name} readable and re-run.",
        ) from exc


def read_ssot_bytes(name: str, root: Path | None = None) -> bytes:
    """Return the exact bytes of one SSOT file."""
    paths = ssot_paths(root)
    if name not in paths:
        raise SsotError(
            f"{name} is not an SSOT file.",
            f"the only SSOT files are {', '.join(SSOT_FILES)}.",
            "ask for one of those names.",
        )
    return _read(paths[name], name)


def _parse(model, raw, name, context=None):
    """Validate raw JSON, turning Pydantic errors into one plain message."""
    try:
        return model.model_validate_json(raw, context=context)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc']) or 'file'}: "
            f"{error['msg']} [{error['type']}]"
            for error in exc.errors()
        )
        raise SsotError(
            f"{name} is not valid: {problems}.",
            "every question and setting is checked before use.",
            f"correct the named fields in {name} and re-run.",
        ) from exc


def parse_registry(raw: bytes | str, name: str = REGISTRY_FILE) -> RegistryModel:
    """Validate registry JSON that is already in memory."""
    return _parse(RegistryModel, raw, name)


def parse_config(raw: bytes | str, name: str = "configuration") -> ConfigModel:
    """Validate configuration JSON that is already in memory."""
    return _parse(ConfigModel, raw, name)


def _load(parse, path, raw, name):
    key = (str(Path(path).resolve()), hashlib.sha256(raw).hexdigest())
    if key not in _CACHE:
        _CACHE[key] = parse(raw, name)
    return _CACHE[key]


def clear_cache() -> None:
    """Forget every loaded file."""
    _CACHE.clear()


def config_path(path: Path | None = None, root: Path | None = None,
                use_env: bool = True) -> Path:
    """Choose the config file: path, environment, local config, example."""
    chosen = path or (os.environ.get(CONFIG_ENV) if use_env else None)
    if chosen:
        return Path(chosen).expanduser()
    local = _root(root) / LOCAL_CONFIG_NAME
    return local if local.exists() else ssot_paths(root)[CONFIG_FILE]


def load_registry(root: Path | None = None) -> RegistryModel:
    """Load and validate the question registry."""
    raw = read_ssot_bytes(REGISTRY_FILE, root)
    return _load(parse_registry, ssot_paths(root)[REGISTRY_FILE], raw, REGISTRY_FILE)


def load_config(path: Path | None = None, root: Path | None = None) -> ConfigModel:
    """Load and validate the configuration chosen by config_path()."""
    chosen = config_path(path, root)
    shipped = ssot_paths(root)[CONFIG_FILE]
    name = CONFIG_FILE if chosen == shipped else str(chosen)
    raw = _read(chosen, name)
    if chosen != shipped:
        raw = _brought_up_to_date(raw, root)
    return _load(parse_config, chosen, raw, name)


def _brought_up_to_date(raw, root):
    """Make an own config.json from an earlier version fit this one.

    Its own values always win. A setting it does not have yet comes from the
    shipped file, and a retired one is dropped. A personal setting is never
    guessed, and an unknown name still refuses, so a typo is not hidden.
    """
    try:
        own = json.loads(raw)
    except ValueError:
        return raw
    if not isinstance(own, dict):
        return raw
    for section, names in RETIRED.items():
        if isinstance(own.get(section), dict):
            own[section] = {k: v for k, v in own[section].items() if k not in names}
    shipped = json.loads(read_ssot_bytes(CONFIG_FILE, root))
    for key, value in shipped.items():
        if key in PERSONAL:
            continue
        mine = own.setdefault(key, value)
        if isinstance(mine, dict) and isinstance(value, dict):
            own[key] = {**value, **mine}
    own["bundle_version"] = shipped["bundle_version"]  # the program's, not the person's
    return json.dumps(own).encode("utf-8")


def spoken_view(data):
    """Return raw settings data with each spoken line cut to its spoken words."""
    if isinstance(data, dict):
        if set(data) <= {"spoken", "builder_note"} and "spoken" in data:
            return data["spoken"]
        return {key: spoken_view(value) for key, value in data.items()}
    if isinstance(data, list):
        return [spoken_view(value) for value in data]
    return data


def spoken_lines(data, path=""):
    """Yield (dotted path, spoken words) for each two-field line in raw data."""
    if isinstance(data, dict) and "spoken" in data:
        yield path, data["spoken"]
        return
    items = (data.items() if isinstance(data, dict)
             else enumerate(data) if isinstance(data, list) else ())
    for key, value in items:
        yield from spoken_lines(value, f"{path}.{key}" if path else str(key))


def check_shipped(root: Path | None = None) -> dict[str, list]:
    """Refuse a shipped file with a spoken line lacking two fields.

    Returns each shipped file's (path, spoken words) pairs.
    """
    found = {}
    for name, model in ((REGISTRY_FILE, RegistryModel),
                        (CONFIG_FILE, ConfigModel)):
        raw = read_ssot_bytes(name, root)
        _parse(model, raw, name, context={"notes_required": True})
        found[name] = list(spoken_lines(json.loads(raw)))
    return found


def load_language_rules(root: Path | None = None) -> LanguageRulesModel:
    """Load the rules for spoken words."""
    path = _root(root) / RULES_FILE
    return _load(partial(_parse, LanguageRulesModel), path,
                 _read(path, RULES_FILE), RULES_FILE)
