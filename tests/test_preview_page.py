"""What this is: proof the Today page's test data fits its schema and the pictures carry their tags."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ssot import loader  # noqa: E402

PAGE = ROOT / "hosts" / "claude" / "page"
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
    if isinstance(value, dict):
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


def sample():
    html = (PAGE / "today.html").read_text(encoding="utf-8")
    return json.loads(re.search(r'id="page-data">(.*?)</script>', html, re.S)[1])


class PreviewPageTests(unittest.TestCase):
    def test_test_data_fits_the_schema_and_the_registry(self):
        data = sample()
        schema = json.loads((PAGE / "page-data.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(problems(data, schema), [])
        self.assertTrue(data["sample"])
        registry = loader.load_registry()
        spoken = {q.key: q.question for p in registry.phases for q in p.questions}
        self.assertEqual(data["question"]["text"], spoken[data["question"]["key"]])
        self.assertEqual([p["total"] for p in data["phases"]], [len(p.questions) for p in registry.phases])
        config = loader.load_config()
        self.assertEqual(schema["properties"]["list"]["items"]["properties"]["lane"]["enum"],
                         list(config.commitments.lanes))

    def test_preview_file_needs_nothing_outside_itself(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        self.addCleanup(sys.path.remove, str(ROOT / "scripts"))
        import build_preview
        page = build_preview.build()
        self.assertNotIn("<link", page)
        self.assertNotIn('url("fonts/', page)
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
