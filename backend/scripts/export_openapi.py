#!/usr/bin/env python3
"""Export OpenAPI 3.1 schema to docs/openapi.json."""

import json
from pathlib import Path

from app.main import create_app


def main() -> None:
    app = create_app()
    schema = app.openapi()
    output = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Exported OpenAPI schema to {output} ({len(schema.get('paths', {}))} paths)")


if __name__ == "__main__":
    main()
