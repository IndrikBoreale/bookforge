"""Shared pieces of the backup tests (M14): the backed-up book and archive helpers."""

import io
import zipfile

import pytest

from app.library import store as library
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
