"""The part a variant shares with its original: the chapters before the branch."""

import hashlib
import json
import sqlite3
from pathlib import Path

from app.jsonfile import JsonDoc, write_model
from app.projects import store as projects
from app.variants.models import SharedChange, SharedPart

SHARED_FILE = "variant.json"
store = JsonDoc(lambda slug: projects.project_dir(slug) / SHARED_FILE, SharedPart, SharedPart)

# Named columns: a column added later must not change the fingerprints already stored
_PLAN = "SELECT title, brief, beats FROM chapters WHERE number = ?"
_OUTLINE = (
    "SELECT title, goal, events, pov, notes, target_words FROM outline_entries WHERE number = ?"
)
_TEXT = "SELECT content FROM chapter_versions WHERE chapter = ? ORDER BY version DESC LIMIT 1"


def fingerprints(conn: sqlite3.Connection, before: int) -> dict[int, str]:
    """One fingerprint of text, plan and outline entry per chapter before `before`."""
    result = {}
    for number in range(1, before):
        rows = [conn.execute(sql, (number,)).fetchone() for sql in (_PLAN, _OUTLINE, _TEXT)]
        data = json.dumps([list(row) if row else None for row in rows], ensure_ascii=False)
        result[number] = hashlib.sha256(data.encode()).hexdigest()
    return result


def store_at(folder: Path, conn: sqlite3.Connection, start: int) -> None:
    """Remembers the shared part of a new variant whose folder is still being built."""
    write_model(folder / SHARED_FILE, SharedPart(fingerprints=fingerprints(conn, start)))


def changes(conn: sqlite3.Connection, before: int, taken: SharedPart) -> list[SharedChange]:
    """The chapters of the original (`conn`) that are not as the variant took them over."""
    status = dict(conn.execute("SELECT number, status FROM chapters").fetchall())
    result = []
    for number, fingerprint in fingerprints(conn, before).items():
        if fingerprint != taken.fingerprints.get(number):
            state = "ready" if status.get(number) == "approved" else "open"
            result.append(
                SharedChange(number=number, state=state if number in status else "deleted")
            )
    return result
