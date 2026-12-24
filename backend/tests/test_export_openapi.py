"""scripts/export_openapi.py: runs with every `npm run gen:api`, so it must leave nothing behind."""

import json
import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def test_export_writes_the_schema_and_removes_its_data_folder(tmp_path):
    temp = tmp_path / "temp"
    temp.mkdir()
    out = tmp_path / "openapi.json"
    env = {**os.environ, "TEMP": str(temp), "TMP": str(temp), "TMPDIR": str(temp)}

    script = [sys.executable, "scripts/export_openapi.py", str(out)]
    subprocess.run(script, cwd=BACKEND, env=env, check=True, capture_output=True)

    assert json.loads(out.read_text("utf-8"))["paths"]
    assert list(temp.glob("bookforge-*")) == []
