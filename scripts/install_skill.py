#!/usr/bin/env python3
"""NAME
  install_skill.py: copy this bundle's skill into each listed skill folder.

PURPOSE
  What this is: the one installer that refreshes every installed copy of
  SKILL.md, skill.yaml and references/ from this bundle.
  Why it exists: hosts load installed copies, and copies go stale when the
  bundle changes.
  Benefits: one command refreshes every listed folder, a second run changes
  nothing, and --check names every stale or missing copy.

USAGE
  python3 scripts/install_skill.py [--config FILE] [--check]
  Every command prints JSON. Listed folders come from install.skill_dirs in
  the loaded configuration, expanded from ~.
  --check writes nothing and exits 1 when a copy differs or is missing.

RECOMMENDED NEXT STEP
  Run: python3 scripts/install_skill.py --check
"""
import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

BUNDLE_DIR = Path(__file__).resolve().parent.parent
for _folder in (BUNDLE_DIR / "flow", BUNDLE_DIR):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import store  # noqa: E402
from ssot import loader  # noqa: E402

BUNDLE_FILES = ("SKILL.md", "skill.yaml")
REFERENCE_DIR = "references"
BUNDLE_MARKER = "BUNDLE_DIR"


class InstallSkillError(store.StoreError):
    """Fail-closed installer error naming what failed, why, and the one fix."""


def _bundle_contents(bundle):
    """Return {relative path: exact bytes} for the files this bundle installs."""
    contents = {}
    for name in BUNDLE_FILES:
        path = bundle / name
        if not path.is_file():
            raise InstallSkillError(
                f"the bundle is missing {name}.",
                "the installer copies the live skill files from this folder.",
                f"restore {name} in {bundle} and re-run.",
            )
        contents[name] = path.read_bytes()
    refs = bundle / REFERENCE_DIR
    if not refs.is_dir():
        raise InstallSkillError(
            f"the bundle is missing {REFERENCE_DIR}/.",
            "the installed skill carries its reference files.",
            f"restore {REFERENCE_DIR}/ in {bundle} and re-run.",
        )
    for path in sorted(refs.rglob("*")):
        if path.is_file():
            rel = path.relative_to(bundle).as_posix()
            contents[rel] = path.read_bytes()
    contents[BUNDLE_MARKER] = (str(bundle) + "\n").encode("utf-8")
    return contents


def _write_in_one_step(path, data):
    """Write beside the target, then replace it in one step."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="wb", prefix=f".{path.name}.", suffix=".tmp",
        dir=str(path.parent), delete=False,
    )
    temp_name = handle.name
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _check_folder(folder, contents):
    """Report what differs or is missing in one folder without writing."""
    if not folder.exists():
        return {
            "folder": str(folder),
            "exists": False,
            "missing": sorted(contents),
            "differs": [],
            "ok": False,
            "problems": ["missing folder"],
        }
    missing, differs = [], []
    for rel, data in contents.items():
        dest = folder / rel
        if not dest.is_file():
            missing.append(rel)
        elif dest.read_bytes() != data:
            differs.append(rel)
    problems = []
    if missing:
        problems.append("missing: " + ", ".join(sorted(missing)))
    if differs:
        problems.append("differs: " + ", ".join(sorted(differs)))
    return {
        "folder": str(folder),
        "exists": True,
        "missing": sorted(missing),
        "differs": sorted(differs),
        "ok": not problems,
        "problems": problems,
    }


def _install_folder(folder, contents):
    """Copy changed files into one folder; leave unrelated files alone."""
    folder.mkdir(parents=True, exist_ok=True)
    changed = []
    for rel, data in contents.items():
        dest = folder / rel
        if dest.exists() and not dest.is_file():
            raise InstallSkillError(
                f"{dest} is not a regular file.",
                "the installer replaces files, not folders.",
                f"move {dest} out of the way and re-run.",
            )
        if dest.is_file() and dest.read_bytes() == data:
            continue
        _write_in_one_step(dest, data)
        changed.append(rel)
    return sorted(changed)


def _skill_folders(config):
    """Return the configured folders with ~ expanded."""
    return [Path(raw).expanduser() for raw in config.install.skill_dirs]


def _empty_output(command):
    return {
        "ok": True,
        "command": command,
        "bundle": str(BUNDLE_DIR),
        "folders": [],
        "changed": False,
        "message": "no install folders are listed",
        "next_step": (
            "Add folders under install.skill_dirs in your config.json, then "
            "run python3 scripts/install_skill.py."
        ),
    }


def main(argv=None) -> int:
    """Run the installer or check installed copies, then print JSON."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="config file holding install.skill_dirs")
    parser.add_argument("--check", action="store_true",
                        help="verify copied folders without writing")
    args = parser.parse_args(argv)
    command = "check" if args.check else "install"
    try:
        config = loader.load_config(args.config)
        folders = _skill_folders(config)
        if not folders:
            print(json.dumps(_empty_output(command), indent=2, ensure_ascii=False))
            return 0
        contents = _bundle_contents(BUNDLE_DIR)
        if args.check:
            reports = [_check_folder(folder, contents) for folder in folders]
            bad = [report for report in reports if not report["ok"]]
            if bad:
                out = {
                    "ok": False,
                    "command": "check",
                    "bundle": str(BUNDLE_DIR),
                    "folders": reports,
                    "changed": False,
                    "message": "one or more installed copies differ or are missing",
                    "next_step": (
                        "Run python3 scripts/install_skill.py to refresh every "
                        "folder named in the Fix line."
                    ),
                }
                print(json.dumps(out, indent=2, ensure_ascii=False))
                names = "; ".join(
                    f"{report['folder']} ({', '.join(report['problems'])})"
                    for report in bad
                )
                print(
                    "REFUSED: one or more installed skill copies differ or are "
                    "missing. Why: stale skill copies teach the wrong flow. "
                    f"Fix: run python3 scripts/install_skill.py to refresh: {names}.",
                    file=sys.stderr,
                )
                return 1
            out = {
                "ok": True,
                "command": "check",
                "bundle": str(BUNDLE_DIR),
                "folders": reports,
                "changed": False,
                "message": "every listed folder matches this bundle",
                "next_step": (
                    "Run python3 flow_runner.py --date DATE --next to use the "
                    "installed skill."
                ),
            }
            print(json.dumps(out, indent=2, ensure_ascii=False))
            return 0
        reports = []
        changed_any = False
        for folder in folders:
            changed = _install_folder(folder, contents)
            changed_any = changed_any or bool(changed)
            reports.append({
                "folder": str(folder),
                "changed": changed,
                "status": "updated" if changed else "up_to_date",
            })
        out = {
            "ok": True,
            "command": "install",
            "bundle": str(BUNDLE_DIR),
            "folders": reports,
            "changed": changed_any,
            "message": (
                "installed the skill into each listed folder"
                if changed_any else
                "nothing changed; every listed folder already matches this bundle"
            ),
            "next_step": (
                "Run python3 scripts/install_skill.py --check to confirm every "
                "copy matches."
            ),
        }
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    except (InstallSkillError, store.StoreError, loader.SsotError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(
            f"REFUSED: the skill could not be installed ({exc}). Why: a listed "
            "folder or bundle file could not be read or written. Fix: check "
            "the folder paths in install.skill_dirs and re-run "
            "python3 scripts/install_skill.py --check.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
