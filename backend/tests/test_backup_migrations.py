"""Restoring backups from before migration tracking (M14): an old project.db or series.db
in the archive is migrated to the current schema on import."""

import sqlite3

import pytest

from app.config import get_settings
from app.migrations import applied_names
from app.projects import db as project_db
from app.series import db as series_db
from tests.helpers import backup
from tests.helpers.backup import _export, _replace_file, _upload
from tests.helpers.migrations import make_old

book = backup.book
saga = backup.saga

# Tables of the optional features, created by later steps (outline 0002, timeline 0003,
# marketing 0004, autofix 0007/0008, beta readers and activity by timestamped steps).
OPTIONAL_TABLES = [
    "outline_entries",
    "outline_meta",
    "plot_threads",
    "setups",
    "chapter_timeline",
    "entity_states",
    "marketing",
    "issue_fixes",
    "autofix_jobs",
    "beta_personas",
    "beta_recaps",
    "beta_reactions",
    "beta_jobs",
    "activity_events",
]


def _old(content: bytes, version: int, drop: list[str]) -> bytes:
    """A database as left by code from before name-based tracking, without `drop`."""
    path = get_settings().bookforge_data / "old.db"
    path.write_bytes(content)
    conn = sqlite3.connect(path)
    for table in drop:
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.commit()
    conn.close()
    make_old(path, version)
    conn = sqlite3.connect(path)
    conn.execute("VACUUM")
    conn.close()
    data = path.read_bytes()
    path.unlink()
    return data


def _state(path) -> tuple[set[str], set[str], int]:
    conn = sqlite3.connect(path)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        return applied_names(conn), tables, version
    finally:
        conn.close()


@pytest.mark.parametrize(
    "version, drop",
    [
        (0, OPTIONAL_TABLES),
        (1, OPTIONAL_TABLES),
        # Made before the switch with user_version 6: the autofix step (0007) not applied.
        (6, ["issue_fixes"]),
    ],
)
def test_restore_old_project_db_without_optional_tables(client, book, version, drop):
    data = _replace_file(_export(client, book), "project.db", lambda c: _old(c, version, drop))
    response = _upload(client, "/api/backup/import", data, slug="alt")
    assert response.status_code == 201, response.text

    # The database is migrated on first use, as every open does.
    with project_db.connect("alt"):
        pass
    path = get_settings().bookforge_data / "projects" / "alt" / "project.db"
    applied, tables, user_version = _state(path)
    assert applied == {step.name for step in project_db.MIGRATIONS}
    assert set(OPTIONAL_TABLES) <= tables
    legacy = [s.legacy_number for s in project_db.MIGRATIONS if s.legacy_number is not None]
    assert user_version == max(legacy)

    base = "/api/projects/alt"
    for path in [
        "",
        "/chapters",
        "/chapters/1",
        "/bible",
        "/outline",
        "/threads",
        "/setups",
        "/timeline",
        "/marketing",
        "/autofix/queue",
        "/beta-readers/personas",
        "/activity",
    ]:
        response = client.get(f"{base}{path}")
        assert response.status_code == 200, (path, response.text)
    assert client.get(f"{base}/chapters/1").json()["status"] == "approved"


def test_restore_volume_with_old_series_db(client, saga, tmp_path, monkeypatch):
    s, _, second = saga
    data = _replace_file(_export(client, second), "series.db", lambda c: _old(c, 0, []))

    # A second device: the import creates the series from the archive's series.db.
    monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / "other"))
    get_settings.cache_clear()
    response = _upload(client, "/api/backup/import", data)
    assert response.status_code == 201, response.text

    with series_db.connect(s):
        pass
    path = get_settings().bookforge_data / "series" / s / "series.db"
    applied, _, _ = _state(path)
    assert applied == {step.name for step in series_db.MIGRATIONS}
    assert client.get(f"/api/series/{s}").status_code == 200
    bible = client.get(f"/api/series/{s}/bible")
    assert bible.status_code == 200
    assert [e["name"] for e in bible.json()] == ["Mara Lindqvist"]
    assert client.get(f"/api/projects/{second}/bible").status_code == 200
