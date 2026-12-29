"""What this is: proof the page's test data fits its schema, the preview stands alone and the pictures are tagged."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ssot import loader  # noqa: E402

PAGE = ROOT / "space" / "page"
REPO = "https://github.com/enclave402/get-what-you-want"
KINDS = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool, "null": type(None)}


def problems(value, schema, where="data"):
    """Check the parts of JSON Schema this page's schema uses."""
    kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
    if not isinstance(value, tuple(KINDS[k] for k in kinds)):
        return [f"{where}: wrong type"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{where}: {value!r} is not allowed"]
    found = []
    if isinstance(value, dict) and "properties" in schema:
        found += [f"{where}: missing {k}" for k in schema.get("required", []) if k not in value]
        for key, item in value.items():
            if key in schema["properties"]:
                found += problems(item, schema["properties"][key], f"{where}.{key}")
            else:
                found.append(f"{where}: unknown {key}")
    if isinstance(value, list):
        for n, item in enumerate(value):
            found += problems(item, schema["items"], f"{where}[{n}]")
    return found


def read(name):
    return json.loads((PAGE / name).read_text(encoding="utf-8"))


class SpacePageTests(unittest.TestCase):
    def test_test_data_and_real_data_fit_the_schema(self):
        schema, sample = read("page-data.schema.json"), read("sample.json")
        self.assertEqual(problems(sample, schema), [])
        sys.path.insert(0, str(ROOT / "space"))
        self.addCleanup(sys.path.remove, str(ROOT / "space"))
        import sync
        with tempfile.TemporaryDirectory() as tmp:
            real = sync.build(sync.runner(tmp))
        self.assertEqual(problems(real, schema), [])
        self.assertEqual([q["text"] for q in sample["questions"]], [q["text"] for q in real["questions"]])
        self.assertEqual(schema["properties"]["followups"]["items"]["properties"]["lane"]["enum"],
                         list(loader.load_config().commitments.lanes))

    def test_each_list_item_keeps_its_lane_and_note(self):
        sys.path.insert(0, str(ROOT / "space"))
        self.addCleanup(sys.path.remove, str(ROOT / "space"))
        import sync
        rows = {"items": [{"text": "made up", "state": "open", "lane": "park", "park_reason": "after the move"},
                          {"text": "made up too", "state": "open", "lane": "calendar", "due_at": "2026-12-31"}]}
        with mock.patch.object(sync.subprocess, "run", return_value=mock.Mock(stdout=json.dumps(rows))):
            got = sync.followups(mock.Mock(ANSWERS_DIR="unused"))
        self.assertEqual([(i["lane"], i["note"]) for i in got], [("park", "after the move"), ("calendar", "2026-12-31")])

    def test_there_is_one_page_with_the_new_look_and_words(self):
        self.assertFalse((ROOT / "hosts" / "claude" / "page").exists())
        html = (PAGE / "index.html").read_text(encoding="utf-8")
        script = (PAGE / "app.js").read_text(encoding="utf-8")
        for wanted in ('data-tab="list"', "tokens.css", "Ariana Pineda", "The Now Habit"):
            self.assertIn(wanted, html)
        for wanted in ("I choose to start", "Guilt-free play counts too", "Save my words", "Your list"):
            self.assertIn(wanted, script)

    def test_preview_file_needs_nothing_outside_itself(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import build_preview
        page = build_preview.build()
        self.assertNotIn("<link", page)
        self.assertNotIn('<script src', page)
        self.assertNotIn('url("fonts/', page)
        self.assertIn("window.GWYW_PREVIEW = ", page)
        for name in re.findall(r'"(L\d\d-s\d\d)"', page):
            self.assertIn(f'"art/{name}.webp": "data:image/webp;base64,', page)

    def test_every_picture_points_back_to_the_product(self):
        pictures = sorted((ROOT / "visual" / "art").glob("*.webp"))
        self.assertEqual(len(pictures), 7)
        for picture in pictures:
            raw = picture.read_bytes()
            xmp = raw[raw.index(b"<x:xmpmeta"):raw.index(b"</x:xmpmeta>")].decode("utf-8")
            for wanted in ("Oliver", loader.load_config().launch.license_holder, "Get What You Want", "All rights reserved",
                           f"{REPO}/blob/main/visual/LICENSE-ART.md", "LicensorURL", "Description"):
                self.assertIn(wanted, xmp, f"{picture.name} lacks {wanted}")


if __name__ == "__main__":
    unittest.main()
