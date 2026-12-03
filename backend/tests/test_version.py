"""The version lives in several files; the release PR (scripts/release.py) keeps them equal."""

import json
import re
import tomllib
from pathlib import Path

from app import __version__

ROOT = Path(__file__).resolve().parents[2]


def test_version_files_agree():
    backend = tomllib.loads((ROOT / "backend/pyproject.toml").read_text("utf-8"))
    finetune = tomllib.loads((ROOT / "finetune/pyproject.toml").read_text("utf-8"))
    frontend = json.loads((ROOT / "frontend/package.json").read_text("utf-8"))

    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)
    assert backend["project"]["version"] == __version__
    assert finetune["project"]["version"] == __version__
    assert frontend["version"] == __version__


def test_health_reports_the_version(client):
    assert client.get("/api/health").json()["version"] == __version__
