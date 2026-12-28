"""Every doc opens so that a reader with no memory can use it."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ssot import loader

ROOT = Path(__file__).resolve().parent.parent
OUT_OF_SCOPE = ("tests/", "baseline/fixtures/")
CODE = ("*.py", "*.sh", "*.ts", "*.css", "*.txt", "skill.yaml", "bin/*")
# The answers every code file gives near its top, in any of the usual spellings.
ANSWERS = {
    "what it is": r"what this is|^NAME$",
    "why it exists": r"why it exists",
    "how to use it": r"how to use|^USAGE$",
    "next step": r"next step",
}


def docs(root):
    """Return the tracked docs in scope; every doc when root is not a clone."""
    listed = subprocess.run(["git", "ls-files", "--cached", "--others",
                             "--exclude-standard", "*.md"], cwd=root,
                            capture_output=True, text=True)
    names = listed.stdout.splitlines() if listed.returncode == 0 else [
        str(path.relative_to(root)) for path in root.rglob("*.md")
        if not any(part.startswith(".") for part in path.relative_to(root).parts)]
    return sorted(name for name in set(names)
                  if not name.startswith(OUT_OF_SCOPE) and (root / name).exists())


def missing_headings(text, headings):
    """Return the headings that do not open the doc, in order."""
    leads = re.findall(r"^(?:> )?\*\*([^*:]+):\*\*", text, re.M)[:len(headings)]
    return [heading for number, heading in enumerate(headings)
            if leads[number:number + 1] != [heading]]


def code_files(root=ROOT):
    """Return the tracked code files that need a header."""
    listed = subprocess.run(["git", "ls-files", "--cached", "--others",
                             "--exclude-standard", *CODE], cwd=root,
                            capture_output=True, text=True)
    return sorted(name for name in set(listed.stdout.splitlines())
                  if not name.startswith(OUT_OF_SCOPE) and (root / name).exists())


def unanswered(text):
    """Return the header answers missing from the top of a code file."""
    top = "\n".join(text.splitlines()[:80])
    return [name for name, pattern in ANSWERS.items()
            if not re.search(pattern, top, re.I | re.M)]


def headings(root=ROOT):
    """Return the required headings from the SSOT."""
    return loader.load_config(root / loader.CONFIG_FILE, root).docs.amnesiac_headings


class DocsTests(unittest.TestCase):
    """The rule, on the real docs and on broken copies."""

    def test_every_doc_opens_with_the_headings(self):
        """Each failure names the file, the heading and the fix."""
        problems = [
            f"{name}: missing or out of order: {', '.join(lost)}. Fix: open the "
            "file with '**HEADING:**' lines in the order of docs.amnesiac_headings"
            for name in docs(ROOT)
            if (lost := missing_headings((ROOT / name).read_text("utf-8"), headings()))]
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_every_code_file_opens_with_the_answers(self):
        """A script or module says what it is, why, how, and what comes next."""
        problems = [f"{name}: header lacks {', '.join(lost)}"
                    for name in code_files()
                    if (lost := unanswered((ROOT / name).read_text("utf-8")))]
        self.assertEqual(problems, [], "\n" + "\n".join(problems))

    def test_a_code_file_without_a_header_is_named(self):
        """A bare file is reported."""
        self.assertEqual(unanswered("import sys\n"), list(ANSWERS))

    def test_a_doc_without_a_heading_is_named(self):
        """Taking one lead out of a good doc is noticed."""
        text = (ROOT / "ssot" / "README.md").read_text("utf-8")
        second = headings()[1]
        self.assertIn(second, missing_headings(text.replace(f"**{second}:**", ""),
                                               headings()))

    def test_headings_come_from_the_ssot(self):
        """A renamed heading in a copy of the SSOT makes good docs fail."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / "ssot", root / "ssot")
            path = root / loader.CONFIG_FILE
            data = json.loads(path.read_text("utf-8"))
            data["docs"]["amnesiac_headings"][0] = "Renamed heading"
            path.write_text(json.dumps(data), "utf-8")
            text = (ROOT / "ssot" / "README.md").read_text("utf-8")
            self.assertEqual(missing_headings(text, headings(root)), ["Renamed heading"])


if __name__ == "__main__":
    unittest.main()
