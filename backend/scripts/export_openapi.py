"""Write the OpenAPI schema to backend/openapi.json.

The frontend generates its API types from this file (`npm run api:types`),
and CI fails if the committed file is out of date.
"""

import json
from pathlib import Path

from app.main import create_app

OUTPUT = Path(__file__).resolve().parents[1] / "openapi.json"


def main() -> None:
    schema = create_app().openapi()
    OUTPUT.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OpenAPI schema written to {OUTPUT}")


if __name__ == "__main__":
    main()
