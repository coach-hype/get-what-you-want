"""The one door to the SSOT data files.

What this is: the only code that opens ssot/registry.json,
ssot/config.example.json, or a person's own config.json.
Why it exists: a second reader could skip validation or read a stale copy.
Benefits: every value is checked, frozen, and read from one place, and every
failure says what broke and the one fix.
How to use:
  from ssot import loader
  loader.load_config().endpointing.base_ms
  loader.load_registry(root=some_copy)   # a folder that holds ssot/
Next step: to add a value, edit ssot/models.py and the JSON file, then run
python3 -m ssot.export_schema.
"""
import hashlib
import os
from pathlib import Path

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

from ssot.models import ConfigModel, RegistryModel

REPO_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_FILE = "ssot/registry.json"
CONFIG_FILE = "ssot/config.example.json"
SSOT_FILES = (REGISTRY_FILE, CONFIG_FILE)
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


def _parse(model, raw, name):
    """Validate raw JSON, turning Pydantic errors into one plain message."""
    try:
        return model.model_validate_json(raw)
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
    name = CONFIG_FILE if chosen == ssot_paths(root)[CONFIG_FILE] else str(chosen)
    return _load(parse_config, chosen, _read(chosen, name), name)
