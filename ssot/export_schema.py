"""Write the JSON Schema for each SSOT model.

What this is: the generator for ssot/schema/.
Why it exists: a new or changed field must show up as a reviewable diff.
Benefits: the schemas always match the models, and nobody edits them by hand.
How to use: python3 -m ssot.export_schema
Next step: commit ssot/schema/ together with the ssot/models.py change.
"""
import json
from pathlib import Path

from ssot.models import ConfigModel, RegistryModel

SCHEMA_DIR = Path(__file__).resolve().parent / "schema"
SCHEMA_MODELS = {
    "registry.schema.json": RegistryModel,
    "config.schema.json": ConfigModel,
}


def render_schema(model) -> str:
    """Return the exact text of one committed schema file."""
    schema = model.model_json_schema(mode="validation", by_alias=True)
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    """Write every schema file and say what was written."""
    SCHEMA_DIR.mkdir(exist_ok=True)
    for name, model in SCHEMA_MODELS.items():
        (SCHEMA_DIR / name).write_text(render_schema(model), encoding="utf-8")
        print(f"wrote ssot/schema/{name}")
    print("Next step: commit ssot/schema/ with the ssot/models.py change.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
