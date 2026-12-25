"""Shared pieces of the backup tests (M14): the backed-up book and archive helpers."""

import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest

from app.backup.layout import PREFIX, SERIES_PREFIX
from app.library import store as library
from app.projects import store as projects
from tests.fixtures import DE_PARAGRAPHS, long_text
from tests.helpers.chapters import draft
from tests.workflow import accept


@pytest.fixture
def book(client, project, claude):
    """Project with script, Bible entry, style source and one approved chapter."""
    slug = project["slug"]
    client.post(
        f"/api/projects/{slug}/script",
        files=[("files", ("plot.md", "# Plot\nMara hütet den Leuchtturm.".encode()))],
    )
    # The script must be analysed before it may be used for writing
    assert client.post(f"/api/projects/{slug}/script-review/analyze").status_code == 200
    client.post(
        f"/api/projects/{slug}/bible",
        json={"type": "character", "name": "Mara Lindqvist", "aliases": ["Mara"]},
    )
    own = library.add_item("eigen.txt", long_text(DE_PARAGRAPHS).encode(), "own")
    profile = {"sources": [{"item_id": own.id, "weight": 2.0}], "guideline": "Knapp."}
    client.patch(f"/api/projects/{slug}", json={"style_profile": profile})
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    draft(client, slug, 1)
    client.put(f"/api/projects/{slug}/chapters/1/content", json={"content": "Bearbeitet."})
    accept(client, slug, 1)
    return slug


@pytest.fixture
def saga(client, project):
    """Series 'Küstensaga' with two volumes and Mara in the series Bible."""
    from app.llm import client as llm

    first = project["slug"]
    client.patch(f"/api/projects/{first}", json={"naming_rules": ["Nordische Namen"]})
    client.post(
        f"/api/projects/{first}/bible",
        json={"type": "character", "name": "Mara Lindqvist", "aliases": ["Mara"]},
    )
    series = client.post("/api/series", json={"title": "Küstensaga", "from_project": first})
    s = series.json()["slug"]
    client.post(f"/api/series/{s}/volumes/{first}/promote")
    client.put(f"/api/series/{s}/volumes/{first}/summary", json={"summary": "Band 1."})
    llm.set_llm(lambda **kw: "Rückblick.")
    second = client.post(f"/api/series/{s}/volumes/next", json={"title": "Das Nebelmeer"})
    return s, first, second.json()["slug"]


def _export(client, slug) -> bytes:
    response = client.post(f"/api/projects/{slug}/backup/export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    return response.content


def _upload(client, path, data: bytes, **form):
    return client.post(
        path,
        files={"file": ("backup.bookforge.zip", data, "application/zip")},
        data={k: str(v).lower() if isinstance(v, bool) else v for k, v in form.items()},
    )


def _rewrite(data: bytes, change) -> bytes:
    """Copy an archive, letting `change(name, content)` alter or drop entries."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w") as dst:
        for name in src.namelist():
            result = change(name, src.read(name))
            if result is not None:
                dst.writestr(result[0], result[1])
    return out.getvalue()


def _replace_file(data: bytes, suffix: str, change) -> bytes:
    """Copy an archive with `change(content)` applied to the entry ending in `suffix`, and
    keep the manifest's size and checksum of that entry in step."""
    replaced = {}

    def swap(name, content):
        if name.endswith(suffix):
            replaced[name] = change(content)
            return name, replaced[name]
        return name, content

    rewritten = _rewrite(data, swap)
    ((db_name, db_bytes),) = replaced.items()

    def fix_manifest(name, content):
        if name != "manifest.json":
            return name, content
        manifest = json.loads(content)
        groups = [(PREFIX, manifest["files"])]
        if manifest.get("series"):
            groups.append((SERIES_PREFIX, manifest["series"]["files"]))
        for prefix, files in groups:
            for entry in files:
                if prefix + entry["path"] == db_name:
                    entry["size"] = len(db_bytes)
                    entry["sha256"] = hashlib.sha256(db_bytes).hexdigest()
        return name, json.dumps(manifest)

    return _rewrite(rewritten, fix_manifest)


@pytest.fixture
def script(client, project) -> Path:
    upload = {"files": ("idee.md", b"The old idea")}
    client.post(f"/api/projects/{project['slug']}/script", files=upload)
    return projects.project_dir(project["slug"]) / "script" / "idee.md"
