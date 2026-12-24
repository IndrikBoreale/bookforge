"""A project whose backup folder still holds the backups of a former book with its slug.

New projects avoid such a slug, but projects made before #395 may have one."""

import shutil
from pathlib import Path

from app.backup import auto
from app.projects import store as projects


def discard(client, variant: str) -> Path:
    """Discards a variant; returns its last backup."""
    response = client.post(f"/api/projects/{variant}/variants/discard")
    assert response.status_code == 200, response.text
    return Path(response.json()["backup"])


def take_over(client, slug: str, title: str = "Anderes Buch") -> str:
    """A new book in the place of a former project, sharing its backup folder."""
    assert projects.stored(slug) is None
    folder = auto.backup_root() / slug
    aside = folder.with_name(f"{slug}.aside")
    folder.rename(aside)
    data = {"title": title, "genre": "fantasy", "slug": slug}
    response = client.post("/api/projects", json=data)
    assert response.status_code == 201, response.text
    assert response.json()["slug"] == slug
    shutil.move(aside, folder)
    return slug
