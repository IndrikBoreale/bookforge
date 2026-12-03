"""Schema migrations: fresh databases and databases created before user_version existed.

Name-based tracking (schema_migrations, timestamped files): test_migration_tracking.py."""

import re
import sqlite3

import pytest

from app import db
from app.config import get_settings
from app.migrations import MigrationError, Step, load_migrations, migrate
from app.projects import db as project_db


def _schema(path) -> dict[str, list[tuple]]:
    """Columns per table plus the names of indexes and triggers."""
    conn = sqlite3.connect(path)
    try:
        objects = conn.execute(
            "SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        schema = {}
        for kind, name in objects:
            if kind == "table":
                schema[name] = sorted(
                    (r[1], r[2], r[3], r[4], r[5])
                    for r in conn.execute(f"PRAGMA table_info({name})")
                )
            else:
                schema[name] = [kind]
        return schema
    finally:
        conn.close()


def _legacy(steps) -> int:
    """user_version after migrating: the highest legacy step (timestamped steps keep it)."""
    return max(step.legacy_number or 0 for step in steps)


def _version(path) -> int:
    conn = sqlite3.connect(path)
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()


def make_old(path, version: int) -> None:
    """Turn a database into one left by code from before name-based tracking."""
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE IF EXISTS schema_migrations")
    conn.execute(f"PRAGMA user_version = {version}")
    conn.commit()
    conn.close()


def _steps(*runs) -> list[Step]:
    return [Step(f"{n:04d}_step", run) for n, run in enumerate(runs, start=1)]


def _fresh_global_schema(tmp_path) -> dict:
    path = tmp_path / "fresh.db"
    conn = sqlite3.connect(path)
    migrate(conn, db.MIGRATIONS)
    conn.close()
    return _schema(path)


# The global database as it looked before M9 (no genre and sync columns, no triggers).
LEGACY_GLOBAL = """
CREATE TABLE library_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,
    language TEXT NOT NULL,
    weight REAL NOT NULL,
    filename TEXT NOT NULL,
    word_count INTEGER NOT NULL DEFAULT 0,
    metrics TEXT,
    index_status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL
);
CREATE TABLE learned_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    language TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'proposed',
    evidence_count INTEGER NOT NULL DEFAULT 1,
    examples TEXT NOT NULL DEFAULT '[]',
    sources TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE finetune_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    language TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    status TEXT NOT NULL,
    passages TEXT NOT NULL,
    results TEXT NOT NULL DEFAULT '{}',
    failed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    finished_at TEXT
);
INSERT INTO library_items (title, kind, language, weight, filename, created_at)
VALUES ('Alt', 'own', 'de', 1.0, 'alt.txt', '2024-01-01T00:00:00+00:00');
INSERT INTO learned_rules (language, text, created_at, updated_at)
VALUES ('de', 'Kurze Sätze.', '2024-01-01T00:00:00+00:00', '2024-01-01T00:00:00+00:00');
"""


def test_fresh_global_db_is_at_latest_version(tmp_path):
    with db.connect():
        pass
    path = get_settings().bookforge_data / "global.db"
    assert _version(path) == _legacy(db.MIGRATIONS)
    schema = _schema(path)
    assert {"genre", "sync_id", "updated_at", "fingerprint", "source_project"} <= {
        c[0] for c in schema["library_items"]
    }
    assert schema["rules_sync_id"] == ["trigger"]


def test_legacy_global_db_upgrades(tmp_path):
    data = get_settings().bookforge_data
    data.mkdir(parents=True)
    path = data / "global.db"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY_GLOBAL)
    conn.close()

    with db.connect() as conn:
        item = conn.execute("SELECT * FROM library_items").fetchone()
        rule = conn.execute("SELECT * FROM learned_rules").fetchone()
    assert item["title"] == "Alt" and item["genre"] is None
    assert item["sync_id"] and item["updated_at"] == item["created_at"]
    assert rule["sync_id"]
    assert _version(path) == _legacy(db.MIGRATIONS)
    assert _schema(path) == _fresh_global_schema(tmp_path)

    # New rows still get sync IDs through the triggers.
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO learned_rules (language, text, created_at, updated_at)"
            " VALUES ('de', 'x', 'now', 'now')"
        )
        assert (
            conn.execute("SELECT count(*) FROM learned_rules WHERE sync_id IS NULL").fetchone()[0]
            == 0
        )


def test_current_global_db_without_version_upgrades(tmp_path):
    """A database created by the code before user_version: complete schema, version 0."""
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO learned_rules (language, text, created_at, updated_at)"
            " VALUES ('de', 'Regel', 'now', 'now')"
        )
    path = get_settings().bookforge_data / "global.db"
    before = _schema(path)
    make_old(path, 0)

    with db.connect() as conn:
        assert conn.execute("SELECT text FROM learned_rules").fetchone()[0] == "Regel"
    assert _version(path) == _legacy(db.MIGRATIONS)
    assert _schema(path) == before


# A project database from before the outline, timeline and marketing features.
LEGACY_PROJECT_TABLES = ("entities", "chapters", "chapter_versions")


@pytest.mark.parametrize("with_feature_tables", [False, True])
def test_legacy_project_db_upgrades(client, project, with_feature_tables):
    slug = project["slug"]
    path = get_settings().bookforge_data / "projects" / slug / "project.db"
    with project_db.connect(slug):
        pass
    fresh = _schema(path)
    assert _version(path) == _legacy(project_db.MIGRATIONS)

    # Rebuild the file as an older version would have left it.
    path.unlink()
    conn = sqlite3.connect(path)
    conn.executescript(project_db.MIGRATIONS[0].run)  # 0001_base_schema
    if with_feature_tables:
        conn.executescript(project_db.MIGRATIONS[1].run)  # 0002_outline
        conn.executescript(project_db.MIGRATIONS[3].run)  # 0004_marketing
    conn.execute(
        "INSERT INTO entities (type, name, created_at, updated_at)"
        " VALUES ('character', 'Mara', '2024-01-01T00:00:00+00:00', '2024-01-01T00:00:00+00:00')"
    )
    conn.commit()
    conn.close()
    assert _version(path) == 0

    with project_db.connect(slug) as conn:
        assert conn.execute("SELECT name FROM entities").fetchone()[0] == "Mara"
    assert _version(path) == _legacy(project_db.MIGRATIONS)
    assert _schema(path) == fresh

    # The feature modules work on the upgraded database.
    assert client.get(f"/api/projects/{slug}/outline").status_code == 200
    assert client.get(f"/api/projects/{slug}/timeline").status_code == 200
    assert client.get(f"/api/projects/{slug}/marketing").status_code == 200


def test_chapter_workflow_migration(client, project):
    """Step 0006_chapter_workflow (M3.1): chapters with text in the old 'draft' status
    need the review again."""
    slug = project["slug"]
    path = get_settings().bookforge_data / "projects" / slug / "project.db"
    with project_db.connect(slug):
        pass
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE chapter_issues")
    now = "2024-01-01T00:00:00+00:00"
    for number, status in ((1, "approved"), (2, "draft"), (3, "planned")):
        conn.execute(
            "INSERT INTO chapters (number, status, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (number, status, now, now),
        )
    conn.commit()
    conn.close()
    make_old(path, 5)

    with project_db.connect(slug) as conn:
        statuses = [r[0] for r in conn.execute("SELECT status FROM chapters ORDER BY number")]
        assert statuses == ["approved", "review_pending", "planned"]
        assert conn.execute("SELECT COUNT(*) FROM chapter_issues").fetchone()[0] == 0
    assert _version(path) == _legacy(project_db.MIGRATIONS)


def test_migrate_applies_only_pending_steps(tmp_path):
    calls = []
    steps = _steps(
        "CREATE TABLE a (x INTEGER);",
        lambda conn: calls.append("b"),
        """
        CREATE TABLE c (y INTEGER);
        CREATE TRIGGER c_trg AFTER INSERT ON c BEGIN UPDATE c SET y = 1; END;
        """,
    )
    conn = sqlite3.connect(tmp_path / "t.db")
    migrate(conn, steps[:2])
    migrate(conn, steps[:2])
    assert calls == ["b"]
    migrate(conn, steps)
    assert calls == ["b"]
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 3
    names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
    assert {"a", "c", "c_trg"} <= names
    conn.close()


def test_failed_migration_rolls_back(tmp_path):
    def boom(conn):
        raise RuntimeError("boom")

    conn = sqlite3.connect(tmp_path / "t.db")
    with pytest.raises(RuntimeError):
        migrate(conn, _steps("CREATE TABLE a (x INTEGER);", boom))
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 0
    assert conn.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0
    conn.close()


def test_legacy_series_db_upgrades(client, project):
    """A series.db created before user_version existed (series schema, version 0)."""
    from app.series import db as series_db
    from app.series.store import series_dir

    response = client.post(
        "/api/series", json={"title": "Küstensaga", "from_project": project["slug"]}
    )
    assert response.status_code == 201, response.text
    slug = response.json()["slug"]
    path = series_dir(slug) / "series.db"
    with series_db.connect(slug):
        pass
    fresh = _schema(path)
    assert _version(path) == _legacy(series_db.MIGRATIONS)

    path.unlink()
    conn = sqlite3.connect(path)
    conn.executescript(series_db.MIGRATIONS[0].run)  # 0001_base_schema
    conn.execute(
        "INSERT INTO entities (type, name, aliases, attributes, created_at, updated_at)"
        " VALUES ('character', 'Mara', '[\"M.\"]', '{\"Alter\": \"30\"}',"
        " '2024-01-01T00:00:00+00:00', '2024-01-01T00:00:00+00:00')"
    )
    conn.commit()
    conn.close()
    assert _version(path) == 0

    with series_db.connect(slug) as conn:
        assert conn.execute("SELECT name FROM entities").fetchone()[0] == "Mara"
    assert _version(path) == _legacy(series_db.MIGRATIONS)
    assert _schema(path) == fresh

    bible = client.get(f"/api/series/{slug}/bible")
    assert bible.status_code == 200, bible.text
    assert any(e["name"] == "Mara" and e["aliases"] == ["M."] for e in bible.json())


# Legacy steps that existing databases and backups carry in their user_version. Their
# files must keep their number and name; new steps are timestamped files, so this list
# only grows if a branch from before the switch still adds a numbered file.
RELEASED = {
    "global_db": [
        "0001_base_schema",
        "0002_genre_columns",
        "0003_sync_columns",
        "0004_sync_triggers",
        "0005_backfill_sync_ids",
        "0006_costs",
    ],
    "project_db": [
        "0001_base_schema",
        "0002_outline",
        "0003_timeline",
        "0004_marketing",
        "0005_planned_thread_chapters",
        "0006_chapter_workflow",
        "0007_autofix",
    ],
    "series_db": ["0001_base_schema"],
}


@pytest.mark.parametrize("folder", sorted(RELEASED))
def test_migration_folders_are_consistent(folder):
    from pathlib import Path

    import app.migrations

    root = Path(app.migrations.__file__).parent / folder
    names = sorted(p.stem for p in root.glob("*.py") if p.name != "__init__.py")
    legacy = [n for n in names if re.match(r"^\d{4}_", n)]
    assert [int(n[:4]) for n in legacy] == list(range(1, len(legacy) + 1))
    assert legacy[: len(RELEASED[folder])] == RELEASED[folder]
    assert [s.name for s in load_migrations(folder)] == names


def _folder(tmp_path, files: dict[str, str]):
    folder = tmp_path / "steps"
    folder.mkdir()
    for name, text in files.items():
        (folder / name).write_text(text, "utf-8")
    return folder


def test_load_migrations_in_number_order(tmp_path):
    _folder(
        tmp_path,
        {
            "0002_second.py": "def up(conn):\n    conn.execute('CREATE TABLE b (x)')\n",
            "0001_first.py": "SQL = 'CREATE TABLE a (x);'\n",
        },
    )
    steps = load_migrations("steps", root=tmp_path)
    assert [s.name for s in steps] == ["0001_first", "0002_second"]
    assert steps[0].run == "CREATE TABLE a (x);" and callable(steps[1].run)
    conn = sqlite3.connect(tmp_path / "t.db")
    migrate(conn, steps)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    conn.close()


@pytest.mark.parametrize(
    ("files", "message"),
    [
        (
            {"0001_a.py": "SQL = ''\n", "0001_b.py": "SQL = ''\n"},
            "duplicate migration number 0001 in steps: 0001_a.py and 0001_b.py",
        ),
        (
            {"202612021530_a.py": "SQL = ''\n", "202612021530_b.py": "SQL = ''\n"},
            "duplicate migration timestamp 202612021530 in steps",
        ),
        ({"202613021530_a.py": "SQL = ''\n"}, "202613021530 is not a valid YYYYMMDDHHMM"),
        ({"20261202_a.py": "SQL = ''\n"}, "20261202_a.py: expected a name like YYYYMMDDHHMM"),
        ({"0001_a.py": "SQL = ''\n", "0003_c.py": "SQL = ''\n"}, "missing 0002"),
        ({"0002_b.py": "SQL = ''\n"}, "missing 0001"),
        ({"1_a.py": "SQL = ''\n"}, "1_a.py: expected a name like YYYYMMDDHHMM_name.py"),
        ({"0001_a.py": "X = 1\n"}, "0001_a.py must define exactly one of SQL or up(conn)"),
        (
            {"0001_a.py": "SQL = ''\ndef up(conn):\n    pass\n"},
            "0001_a.py must define exactly one of SQL or up(conn)",
        ),
    ],
)
def test_load_migrations_rejects_inconsistent_folders(tmp_path, files, message):
    _folder(tmp_path, files)
    with pytest.raises(MigrationError, match=re.escape(message)):
        load_migrations("steps", root=tmp_path)
