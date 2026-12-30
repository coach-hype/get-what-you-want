#!/usr/bin/env python3
"""Private files: keep the answers folder and the program's own files to you.

What this is: one helper that sets the answers folder to 0700, the program's
own files in it to 0600, and its own subfolders to 0700.
Why it exists: answers are personal, and another account on the computer must
not be able to read them.
Benefits: one call after each save fixes the modes, leaves every other file
alone, and never follows a link inside the folder out of it. If the answers
folder path itself is a shortcut, its real folder is locked.
How to use:
  import private_files
  private_files.lock(answers_dir)
Next step: run python3 -m unittest tests.test_private_files
"""
import fnmatch
import os
import stat
from pathlib import Path

FOLDER_MODE = 0o700
FILE_MODE = 0o600
SPACE_DIR = "space"
OBLIGATIONS_DIR = ".reply-obligations"
OBLIGATIONS_ENV = "GET_WHAT_YOU_WANT_OBLIGATIONS_DIR"
DEFAULT_DB = "store.db"


def _is_link(path):
    try:
        return stat.S_ISLNK(os.lstat(path).st_mode)
    except OSError:
        return True


def _set_mode(path, mode):
    """Set a mode on a real entry only; a failure leaves the save alone."""
    try:
        if _is_link(path):
            return
        os.chmod(path, mode)
    except OSError:
        pass


def _database_names():
    names = {DEFAULT_DB}
    try:
        from ssot import loader
        names.add(loader.load_config().store.file_name)
    except Exception:
        pass
    return names


def _is_own_file(name, database_names):
    return (fnmatch.fnmatchcase(name, "answers-*.md")
            or any(name.startswith(database) for database in database_names))


def _lock_tree(root):
    if _is_link(root) or not root.is_dir():
        return
    _set_mode(root, FOLDER_MODE)
    try:
        entries = list(os.scandir(root))
    except OSError:
        return
    for entry in entries:
        if entry.is_symlink():
            continue
        path = Path(entry.path)
        if entry.is_dir(follow_symlinks=False):
            _lock_tree(path)
        elif entry.is_file(follow_symlinks=False):
            _set_mode(path, FILE_MODE)


def _is_inside(path, folder):
    if _is_link(path):
        return False
    try:
        inside = path.resolve()
        base = folder.resolve()
    except OSError:
        return False
    return inside == base or base in inside.parents


def _obligations_dir(folder):
    env_dir = os.environ.get(OBLIGATIONS_ENV)
    if env_dir:
        path = Path(env_dir).expanduser()
        return path if _is_inside(path, folder) else None
    return folder / OBLIGATIONS_DIR


def lock(answers_dir):
    """Set 0700 on the answers folder and its own subfolders and 0600 on its
    own files. Never raises, never follows a link inside the folder, and leaves
    other files alone. A shortcut for the answers folder is resolved first."""
    try:
        folder = Path(answers_dir)
        if _is_link(folder):
            try:
                folder = folder.resolve(strict=True)
            except OSError:
                return
        if _is_link(folder) or not folder.is_dir():
            return
        _set_mode(folder, FOLDER_MODE)
        databases = _database_names()
        try:
            entries = list(os.scandir(folder))
        except OSError:
            entries = []
        for entry in entries:
            if entry.is_symlink():
                continue
            if (entry.is_file(follow_symlinks=False)
                    and _is_own_file(entry.name, databases)):
                _set_mode(Path(entry.path), FILE_MODE)
        _lock_tree(folder / SPACE_DIR)
        obligations = _obligations_dir(folder)
        if obligations is not None:
            _lock_tree(obligations)
    except Exception:
        pass
