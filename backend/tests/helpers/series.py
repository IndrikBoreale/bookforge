"""Shared pieces of the series tests: a series made from a project, approved chapters."""

import pytest

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate


def write_book(slug, texts, approve=True):
    for i, text in enumerate(texts, start=1):
        chapters.create_chapter(slug, ChapterCreate(title=f"T{i}"))
        chapters.add_version(slug, i, text, "generated")
        if approve:
            chapters.mark_approved(slug, i, f"Zusammenfassung {slug} {i}")


@pytest.fixture
def series(client, project):
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"naming_rules": ["Nordische Namen"]})
    client.post(
        f"/api/projects/{slug}/bible",
        json={"type": "character", "name": "Mara Lindqvist", "aliases": ["Mara"]},
    )
    response = client.post("/api/series", json={"title": "Küstensaga", "from_project": slug})
    assert response.status_code == 201, response.text
    return response.json()
