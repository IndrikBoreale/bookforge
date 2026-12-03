"""Name-based migration tracking: schema_migrations, legacy NNNN_ and timestamped files."""

import hashlib
import json
import sqlite3

import pytest

from app.config import get_settings
from app.migrations import MigrationError, applied_names, load_migrations, migrate
from app.projects import db as project_db
from tests.helpers import backup
from tests.helpers.backup import _export, _rewrite, _upload
from tests.helpers.migrations import make_old

book = backup.book

LOG_STEP = "def up(conn):\n    conn.execute(\"INSERT INTO log VALUES ('{name}')\")\n"


def _folder(tmp_path, names: list[str]):
    """A migration folder whose steps append their name to the table `log`."""
    folder = tmp_path / "steps"
    folder.mkdir(exist_ok=True)
    for name in names:
        text = (
            "SQL = 'CREATE TABLE log (name TEXT);'\n"
            if name == "0001_log"
            else LOG_STEP.format(name=name)
        )
        (folder / f"{name}.py").write_text(text, "utf-8")
    return load_migrations("steps", root=tmp_path)


def _log(conn) -> list[str]:
    return [r[0] for r in conn.execute("SELECT name FROM log")]


def _version(conn) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def _latest_legacy(steps) -> int:
    """user_version after a full migration: the highest legacy step number."""
    return max(s.legacy_number for s in steps if s.legacy_number is not None)


def test_fresh_db_records_every_step(tmp_path):
    names = ["0001_log", "0002_b", "202612021530_c", "202701010000_d"]
    steps = _folder(tmp_path, names)
    conn = sqlite3.connect(tmp_path / "t.db")
    migrate(conn, steps)
    assert _log(conn) == names[1:]
    assert applied_names(conn) == set(names)
    assert _version(conn) == 2  # highest legacy step; timestamps leave it alone
    applied_at = conn.execute("SELECT applied_at FROM schema_migrations").fetchone()[0]
    assert applied_at.startswith("20")
    migrate(conn, steps)  # nothing pending: no step runs twice
    assert _log(conn) == names[1:]
    conn.close()


def test_run_order_is_legacy_then_timestamps(tmp_path):
    names = ["202701010000_late", "0002_b", "0001_log", "202612021530_early", "0003_c"]
    steps = _folder(tmp_path, names)
    assert [s.name for s in steps] == [
        "0001_log",
        "0002_b",
        "0003_c",
        "202612021530_early",
        "202701010000_late",
    ]
    conn = sqlite3.connect(tmp_path / "t.db")
    migrate(conn, steps)
    assert _log(conn) == ["0002_b", "0003_c", "202612021530_early", "202701010000_late"]
    conn.close()


def test_step_merged_later_with_older_timestamp_still_runs(tmp_path):
    """Two parallel branches: the one merged second has the older timestamp."""
    conn = sqlite3.connect(tmp_path / "t.db")
    migrate(conn, _folder(tmp_path, ["0001_log", "202612050900_second_branch"]))
    migrate(conn, _folder(tmp_path, ["202612021530_first_branch"]))
    assert _log(conn) == ["202612050900_second_branch", "202612021530_first_branch"]
    conn.close()


def test_old_db_records_legacy_steps_up_to_user_version(tmp_path):
    names = ["0001_log", "0002_b", "0003_c", "0004_d"]
    path = tmp_path / "t.db"
    conn = sqlite3.connect(path)
    migrate(conn, _folder(tmp_path, names[:3]))
    conn.close()
    make_old(path, 3)  # as left by code from before the switch

    conn = sqlite3.connect(path)
    steps = _folder(tmp_path, [*names, "202612021530_e"])
    migrate(conn, steps)
    # 0002 and 0003 ran before (once each); only the new steps run now
    assert _log(conn) == ["0002_b", "0003_c", "0004_d", "202612021530_e"]
    assert applied_names(conn) == {s.name for s in steps}
    assert _version(conn) == 4
    conn.close()


def test_old_db_without_pending_steps_gets_the_table(tmp_path):
    path = tmp_path / "t.db"
    conn = sqlite3.connect(path)
    steps = _folder(tmp_path, ["0001_log", "0002_b"])
    migrate(conn, steps)
    conn.close()
    make_old(path, 2)
    conn = sqlite3.connect(path)
    migrate(conn, steps)
    assert applied_names(conn) == {"0001_log", "0002_b"}
    assert _log(conn) == ["0002_b"]
    conn.close()


def test_legacy_step_run_by_pre_switch_code_is_not_repeated(tmp_path):
    """Code from before the switch bumps user_version without recording the name."""
    conn = sqlite3.connect(tmp_path / "t.db")
    migrate(conn, _folder(tmp_path, ["0001_log"]))
    conn.execute("INSERT INTO log VALUES ('0002_b')")  # what the old code ran
    conn.execute("PRAGMA user_version = 2")
    conn.commit()
    migrate(conn, _folder(tmp_path, ["0002_b"]))
    assert _log(conn) == ["0002_b"]
    assert "0002_b" in applied_names(conn)
    conn.close()


def test_real_project_db_at_user_version_7(client, project):
    """A project.db from the last release before the switch: all seven legacy steps."""
    slug = project["slug"]
    path = get_settings().bookforge_data / "projects" / slug / "project.db"
    with project_db.connect(slug) as conn:
        conn.execute(
            "INSERT INTO entities (type, name, created_at, updated_at)"
            " VALUES ('character', 'Mara', '2024-01-01T00:00:00+00:00',"
            " '2024-01-01T00:00:00+00:00')"
        )
    make_old(path, 7)

    with project_db.connect(slug) as conn:
        assert conn.execute("SELECT name FROM entities").fetchone()[0] == "Mara"
        assert applied_names(conn) == {s.name for s in project_db.MIGRATIONS}
        assert _version(conn) == _latest_legacy(project_db.MIGRATIONS)
    assert client.get(f"/api/projects/{slug}/bible").status_code == 200


@pytest.mark.parametrize(
    ("names", "message"),
    [
        (["0001_log", "0001_other"], "duplicate migration number 0001"),
        (["0001_log", "202612021530_a", "202612021530_b"], "duplicate migration timestamp"),
        (["0001_log", "0003_c"], "missing 0002"),
    ],
)
def test_duplicate_names_and_legacy_gaps_are_errors(tmp_path, names, message):
    with pytest.raises(MigrationError, match=message):
        _folder(tmp_path, names)


def test_timestamps_need_no_sequence(tmp_path):
    """Gaps between timestamps are normal; only legacy numbers must be contiguous."""
    steps = _folder(tmp_path, ["0001_log", "202601010000_a", "202912312359_b"])
    assert len(steps) == 3


def test_backup_import_of_old_project_db(client, book):
    """A backup made before the switch: no schema_migrations, user_version 6, the autofix
    step (0007) not applied yet. The import migrates it to the current schema."""
    data = _export(client, book)

    def old_db(content: bytes) -> bytes:
        path = get_settings().bookforge_data / "old.db"
        path.write_bytes(content)
        conn = sqlite3.connect(path)
        conn.execute("DROP TABLE issue_fixes")
        conn.commit()
        conn.close()
        make_old(path, 6)
        conn = sqlite3.connect(path)
        conn.execute("VACUUM")
        conn.close()
        return path.read_bytes()

    def change(name, content):
        if name.endswith("project.db"):
            return name, old_db(content)
        return name, content

    rewritten = _rewrite(data, change)
    # Keep the manifest's size and checksum in step with the replaced database.
    replaced = {}
    _rewrite(rewritten, lambda n, c: replaced.update({n: c}) if n.endswith("project.db") else None)
    ((db_name, db_bytes),) = replaced.items()

    def fix_manifest(name, content):
        if name != "manifest.json":
            return name, content
        manifest = json.loads(content)
        for entry in manifest["files"]:
            if db_name.endswith(entry["path"]):
                entry["size"] = len(db_bytes)
                entry["sha256"] = hashlib.sha256(db_bytes).hexdigest()
        return name, json.dumps(manifest)

    response = _upload(client, "/api/backup/import", _rewrite(rewritten, fix_manifest), slug="alt")
    assert response.status_code == 201, response.text

    path = get_settings().bookforge_data / "projects" / "alt" / "project.db"
    conn = sqlite3.connect(path)
    try:
        assert applied_names(conn) == {s.name for s in project_db.MIGRATIONS}
        assert _version(conn) == _latest_legacy(project_db.MIGRATIONS)
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
        assert "issue_fixes" in tables
    finally:
        conn.close()
    chapter = client.get("/api/projects/alt/chapters/1").json()
    assert chapter["status"] == "approved"
