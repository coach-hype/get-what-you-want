#!/usr/bin/env python3
"""NAME
  install_skill.py: link each listed skill folder to this bundle.

PURPOSE
  What this is: the one installer that points every listed skill folder at
  this bundle.
  Why it exists: hosts load the skill from their own folders, and a copy there
  goes stale each time the bundle changes. A link cannot.
  Benefits: update this folder and every host has the update. An older copied
  folder is moved to a backup, never deleted.

USAGE
  python3 scripts/install_skill.py [--config FILE] [--check]
  Every command prints JSON. Listed folders come from install.skill_dirs and
  backups go to install.backup_dir, both expanded from ~.
  --check writes nothing and exits 1 when a folder is not a link to this bundle.

RECOMMENDED NEXT STEP
  Run: python3 scripts/install_skill.py --check
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

BUNDLE_DIR = Path(__file__).resolve().parent.parent
for _folder in (BUNDLE_DIR / "flow", BUNDLE_DIR):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import store  # noqa: E402
from ssot import loader  # noqa: E402

BUNDLE_FILES = ("SKILL.md", "skill.yaml")
REFERENCE_DIR = "references"


class InstallSkillError(store.StoreError):
    """Fail-closed installer error naming what failed, why, and the one fix."""


def _require_bundle(bundle):
    """Refuse to link to a folder that is missing part of the skill."""
    for name in (*BUNDLE_FILES, REFERENCE_DIR):
        if not (bundle / name).exists():
            raise InstallSkillError(
                f"the bundle is missing {name}.",
                "every linked skill folder would be missing it too.",
                f"restore {name} in {bundle} and re-run.",
            )


def _is_linked(folder, bundle):
    """True when the folder leads to this bundle."""
    return folder.exists() and folder.samefile(bundle)


def _check_folder(folder, bundle):
    """Say whether one folder leads to this bundle, without writing."""
    if _is_linked(folder, bundle):
        problem = None
    elif folder.is_symlink():
        problem = f"links to {os.readlink(folder)}"
    elif folder.exists():
        problem = "is a copy, not a link"
    else:
        problem = "missing"
    return {
        "folder": str(folder),
        "ok": problem is None,
        "problems": [problem] if problem else [],
    }


def _backup_path(folder, backup_root):
    """Return an unused backup path that names where the folder came from."""
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    origin = "-".join(part for part in folder.parts if part != folder.anchor)
    return backup_root / stamp / origin


def _link_folder(folder, bundle, backup_root):
    """Link one folder to the bundle, moving anything real to the backup."""
    if _is_linked(folder, bundle):
        return {"folder": str(folder), "status": "up_to_date", "backup": None}
    place = folder.parent.resolve() / folder.name
    if bundle.is_relative_to(place) or place.is_relative_to(bundle):
        raise InstallSkillError(
            f"{folder} overlaps this bundle.",
            "a link there would hide the bundle or loop back into it.",
            "list a folder outside the bundle in install.skill_dirs and re-run.",
        )
    if backup_root.resolve().is_relative_to(place):
        raise InstallSkillError(
            f"the backup folder {backup_root} is inside {folder}.",
            "a folder cannot be moved into itself.",
            "set install.backup_dir to a folder outside it and re-run.",
        )
    folder.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if folder.is_symlink():
        folder.unlink()
    elif folder.exists():
        backup = _backup_path(folder, backup_root)
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(folder), str(backup))
    try:
        folder.symlink_to(bundle, target_is_directory=True)
    except OSError:
        if backup:
            shutil.move(str(backup), str(folder))
        raise
    return {
        "folder": str(folder),
        "status": "linked",
        "backup": str(backup) if backup else None,
    }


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
    """Link the listed folders or check them, then print JSON."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="config file holding install.skill_dirs")
    parser.add_argument("--check", action="store_true",
                        help="verify the links without writing")
    args = parser.parse_args(argv)
    command = "check" if args.check else "install"
    try:
        config = loader.load_config(args.config)
        folders = _skill_folders(config)
        if not folders:
            print(json.dumps(_empty_output(command), indent=2, ensure_ascii=False))
            return 0
        _require_bundle(BUNDLE_DIR)
        if args.check:
            reports = [_check_folder(folder, BUNDLE_DIR) for folder in folders]
            bad = [report for report in reports if not report["ok"]]
            if bad:
                out = {
                    "ok": False,
                    "command": "check",
                    "bundle": str(BUNDLE_DIR),
                    "folders": reports,
                    "changed": False,
                    "message": "one or more skill folders are not linked to this bundle",
                    "next_step": (
                        "Run python3 scripts/install_skill.py to link every "
                        "folder named in the Fix line."
                    ),
                }
                print(json.dumps(out, indent=2, ensure_ascii=False))
                names = "; ".join(
                    f"{report['folder']} ({', '.join(report['problems'])})"
                    for report in bad
                )
                print(
                    "REFUSED: one or more skill folders are not linked to this "
                    "bundle. Why: a copy goes stale and teaches the wrong flow. "
                    f"Fix: run python3 scripts/install_skill.py to link: {names}.",
                    file=sys.stderr,
                )
                return 1
            out = {
                "ok": True,
                "command": "check",
                "bundle": str(BUNDLE_DIR),
                "folders": reports,
                "changed": False,
                "message": "every listed folder is linked to this bundle",
                "next_step": (
                    "Run python3 flow_runner.py --date DATE --next to use the "
                    "installed skill."
                ),
            }
            print(json.dumps(out, indent=2, ensure_ascii=False))
            return 0
        backup_root = Path(config.install.backup_dir).expanduser()
        reports = [_link_folder(folder, BUNDLE_DIR, backup_root)
                   for folder in folders]
        changed_any = any(report["status"] == "linked" for report in reports)
        out = {
            "ok": True,
            "command": "install",
            "bundle": str(BUNDLE_DIR),
            "folders": reports,
            "changed": changed_any,
            "message": (
                "linked each listed folder to this bundle"
                if changed_any else
                "nothing changed; every listed folder is already linked to this bundle"
            ),
            "next_step": (
                "Run python3 scripts/install_skill.py --check to confirm every "
                "link."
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
