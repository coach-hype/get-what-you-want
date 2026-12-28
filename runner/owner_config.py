"""NAME
  owner_config: keep one person's private config.json in step with the SSOT.

PURPOSE
  What this is: a small step the ticket runner does after a merge.
  Why it exists: new tickets add settings. A private config.json that lacks
  them stops every command.
  Benefits: the person's own values stay; new settings appear by themselves.

USAGE
  python3 runner/owner_config.py VALUES.json
  VALUES.json holds only the person's own values, in the shape of config.json.
  It is private and stays outside the repository.

RECOMMENDED NEXT STEP
  Run: python3 flow/registry.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "flow")]

from ssot import loader  # noqa: E402


def overlay(base, extra):
    """Return base with every value of extra laid over it."""
    if not (isinstance(base, dict) and isinstance(extra, dict)):
        return extra
    return {**base, **{key: overlay(base.get(key), value)
                       for key, value in extra.items()}}


def main(argv) -> int:
    """Write config.json from the shipped example plus the person's values."""
    if len(argv) != 1 or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv else 2
    values = json.loads(Path(argv[0]).read_text("utf-8"))
    example = json.loads(loader.read_ssot_bytes(loader.CONFIG_FILE, ROOT))
    text = json.dumps(overlay(example, values), indent=2, ensure_ascii=False) + "\n"
    loader.parse_config(text.encode("utf-8"))
    target = ROOT / loader.LOCAL_CONFIG_NAME
    same = target.exists() and target.read_text("utf-8") == text
    if target.exists() and not same:
        target.with_suffix(".previous.local.json").write_text(
            target.read_text("utf-8"), "utf-8")
    target.write_text(text, "utf-8")
    print(f"{target.name}: {'no change' if same else 'updated'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
