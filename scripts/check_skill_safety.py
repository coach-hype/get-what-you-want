"""NAME
  check_skill_safety: scan every SKILL.md with NVIDIA SkillSpector.

PURPOSE
  What this is: one command that scans each skill file at the pinned version.
  Why it exists: the README shows a score, and a score has to be checkable.
  Benefits: the score is re-measured, never copied by hand.

USAGE
  python3 scripts/check_skill_safety.py
  Needs uv (https://docs.astral.sh/uv/) and, the first time, the internet.
  Exit 0 when every skill has the score recorded in the SSOT, else 1.

RECOMMENDED NEXT STEP
  Run it after any change to a SKILL.md.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ssot import loader  # noqa: E402


def scan(path, version):
    """Return (score, findings) for one skill file."""
    done = subprocess.run(
        ["uvx", "--python", "3.13", "--from", f"skillspector=={version}",
         "skillspector", "scan", str(path), "--no-llm", "--format", "json"],
        cwd=ROOT, capture_output=True, text=True)
    try:
        report = json.loads(done.stdout)
    except json.JSONDecodeError:
        raise RuntimeError((done.stderr.strip().splitlines() or ["no report"])[-1]) from None
    return report["risk_assessment"]["score"], [
        f"{item['id']} line {item['location']['start_line']}: {item['finding']}"
        for item in report["issues"]]


def main() -> int:
    """Scan every tracked or new skill file and compare with the SSOT."""
    if len(sys.argv) > 1:
        print(__doc__)
        return 0 if sys.argv[1] in ("-h", "--help") else 2
    launch = loader.load_config(ROOT / loader.CONFIG_FILE, ROOT).launch
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard",
         "SKILL.md", "*/SKILL.md"], cwd=ROOT, capture_output=True, text=True,
        check=True).stdout.splitlines()
    skills, ok = [], bool(listed)
    for name in sorted(set(listed)):
        try:
            score, findings = scan(ROOT / name, launch.skillspector_version)
        except (OSError, RuntimeError) as exc:
            print(f"REFUSED: {name} was not scanned ({exc}). Why: the score has to "
                  "be measured. Fix: install uv, check the internet, run this again.",
                  file=sys.stderr)
            return 1
        ok = ok and score == launch.skillspector_score
        skills.append({"skill": name, "score": score, "findings": findings})
    print(json.dumps({
        "ok": ok, "command": "check_skill_safety", "skills": skills,
        "version": launch.skillspector_version, "expected": launch.skillspector_score,
        "next_step": "Nothing to do." if ok else
        "Fix the wording each finding names, then run this again."}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
