"""Write the FastAPI OpenAPI schema to a JSON file without starting a server.

Usage: uv run python scripts/export_openapi.py [output path]
Default output: ../frontend/openapi.json (input for `npm run gen:api`).
"""

import atexit
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# create_app() creates the data folder; keep that out of the user's real data directory.
DATA = tempfile.mkdtemp(prefix="bookforge-openapi-")
atexit.register(shutil.rmtree, DATA, ignore_errors=True)
os.environ["BOOKFORGE_DATA"] = DATA

from app.main import create_app  # noqa: E402


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "frontend" / "openapi.json"
    schema = create_app().openapi()
    # Sorted paths keep api.gen.ts independent of the order in which routers are registered.
    schema["paths"] = dict(sorted(schema["paths"].items()))
    out.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OpenAPI schema written to {out}")


if __name__ == "__main__":
    main()
