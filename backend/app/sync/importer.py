"""Dateien im Sync-Repo → Datenbank. Pro Eintrag gewinnt der neuere Stand; lokale, noch nicht
hochgeladene Änderungen bleiben erhalten, wenn sie jünger sind."""

import json
import logging
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app.db import connect
from app.library import store as library
from app.style.passages import index_item
from app.sync.layout import META, RULES, TEMPLATES, TEXT, TEXTS, parse_time

log = logging.getLogger(__name__)


@dataclass
class ImportResult:
    added: int = 0
    updated: int = 0
    deleted: int = 0
    to_index: list[int] = field(default_factory=list)

    @property
    def changed(self) -> int:
        return self.added + self.updated + self.deleted


def _load(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text("utf-8"))
        parse_time(data["updated_at"])
        if not isinstance(data.get("sync_id"), str):
            return None
        return data
    except Exception:
        log.warning("Sync-Datei übersprungen: %s", path)
        return None


def _decide(conn, kind: str, sync_id: str, remote_at: datetime, local_at: str | None) -> str:
    """'skip', 'delete', 'insert' oder 'update' für einen Remote-Eintrag."""
    tomb = conn.execute(
        "SELECT deleted_at FROM sync_tombstones WHERE kind = ? AND sync_id = ?", (kind, sync_id)
    ).fetchone()
    if tomb and parse_time(tomb["deleted_at"]) >= remote_at:
        return "skip"
    if local_at is None:
        return "insert"
    return "update" if remote_at > parse_time(local_at) else "skip"


def _remember_deletion(conn, kind: str, sync_id: str, deleted_at: str) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO sync_tombstones (kind, sync_id, deleted_at) VALUES (?, ?, ?)",
        (kind, sync_id, deleted_at),
    )


def _clear_tombstone(conn, kind: str, sync_id: str) -> None:
    conn.execute("DELETE FROM sync_tombstones WHERE kind = ? AND sync_id = ?", (kind, sync_id))


def import_rules(repo: Path, result: ImportResult) -> None:
    for path in sorted((repo / RULES).glob("*.json")):
        data = _load(path)
        if data is None:
            continue
        sid, remote_at = data["sync_id"], parse_time(data["updated_at"])
        with connect() as conn:
            local = conn.execute(
                "SELECT id, updated_at FROM learned_rules WHERE sync_id = ?", (sid,)
            ).fetchone()
            if data.get("deleted"):
                if local and parse_time(local["updated_at"]) <= remote_at:
                    conn.execute("DELETE FROM learned_rules WHERE id = ?", (local["id"],))
                    _remember_deletion(conn, "rule", sid, data["updated_at"])
                    result.deleted += 1
                continue
            action = _decide(conn, "rule", sid, remote_at, local["updated_at"] if local else None)
            values = (
                data["language"],
                data.get("genre"),
                data["text"],
                data["status"],
                int(data.get("evidence_count", 1)),
                json.dumps(data.get("examples", []), ensure_ascii=False),
                json.dumps(data.get("sources", [])),
                data["created_at"],
                data["updated_at"],
            )
            if action == "insert":
                conn.execute(
                    "INSERT INTO learned_rules (language, genre, text, status, evidence_count,"
                    " examples, sources, created_at, updated_at, sync_id)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (*values, sid),
                )
                _clear_tombstone(conn, "rule", sid)
                result.added += 1
            elif action == "update":
                conn.execute(
                    "UPDATE learned_rules SET language = ?, genre = ?, text = ?, status = ?,"
                    " evidence_count = ?, examples = ?, sources = ?, created_at = ?,"
                    " updated_at = ? WHERE id = ?",
                    (*values, local["id"]),
                )
                result.updated += 1


def _write_text(item_id: int, text: str) -> None:
    folder = library.item_dir(item_id)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / library.TEXT_FILE).write_text(text, "utf-8")


def import_texts(repo: Path, result: ImportResult) -> None:
    root = repo / TEXTS
    if not root.is_dir():
        return
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        data = _load(folder / META)
        if data is None:
            continue
        sid, remote_at = data["sync_id"], parse_time(data["updated_at"])
        with connect() as conn:
            local = conn.execute(
                "SELECT id, updated_at FROM library_items WHERE sync_id = ?", (sid,)
            ).fetchone()
            if data.get("deleted"):
                if local and parse_time(local["updated_at"]) <= remote_at:
                    conn.execute("DELETE FROM library_items WHERE id = ?", (local["id"],))
                    _remember_deletion(conn, "text", sid, data["updated_at"])
                    shutil.rmtree(library.item_dir(local["id"]), ignore_errors=True)
                    result.deleted += 1
                continue
            if not (folder / TEXT).is_file():
                continue
            action = _decide(conn, "text", sid, remote_at, local["updated_at"] if local else None)
            if action == "skip":
                continue
            metrics = json.dumps(data["metrics"], ensure_ascii=False) if data["metrics"] else None
            values = (
                data["title"],
                data.get("author", ""),
                data["language"],
                data.get("genre"),
                float(data["weight"]),
                data.get("filename") or library.TEXT_FILE,
                int(data.get("word_count", 0)),
                metrics,
                data.get("source_project"),
                data.get("fingerprint"),
                data["created_at"],
                data["updated_at"],
            )
            if action == "insert":
                cur = conn.execute(
                    "INSERT INTO library_items (title, author, language, genre, weight,"
                    " filename, word_count, metrics, source_project, fingerprint, created_at,"
                    " updated_at, kind, index_status, sync_id)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'own', 'pending', ?)",
                    (*values, sid),
                )
                item_id = cur.lastrowid
                _clear_tombstone(conn, "text", sid)
                result.added += 1
            else:
                item_id = local["id"]
                conn.execute(
                    "UPDATE library_items SET title = ?, author = ?, language = ?, genre = ?,"
                    " weight = ?,"
                    " filename = ?, word_count = ?, metrics = ?, source_project = ?,"
                    " fingerprint = ?, created_at = ?, updated_at = ?, kind = 'own',"
                    " index_status = 'pending' WHERE id = ?",
                    (*values, item_id),
                )
                result.updated += 1
        _write_text(item_id, (folder / TEXT).read_text("utf-8"))
        result.to_index.append(item_id)


def import_templates(repo: Path, result: ImportResult) -> None:
    for path in sorted((repo / TEMPLATES).glob("*.json")):
        data = _load(path)
        if data is None:
            continue
        sid, remote_at = data["sync_id"], parse_time(data["updated_at"])
        with connect() as conn:
            local = conn.execute(
                "SELECT updated_at FROM style_templates WHERE sync_id = ?", (sid,)
            ).fetchone()
            if data.get("deleted"):
                if local and parse_time(local["updated_at"]) <= remote_at:
                    conn.execute("DELETE FROM style_templates WHERE sync_id = ?", (sid,))
                    _remember_deletion(conn, "template", sid, data["updated_at"])
                    result.deleted += 1
                continue
            action = _decide(
                conn, "template", sid, remote_at, local["updated_at"] if local else None
            )
            if action == "skip":
                continue
            conn.execute(
                "INSERT OR REPLACE INTO style_templates (sync_id, name, language, profile, style,"
                " naming_rules, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    sid,
                    data["name"],
                    data["language"],
                    json.dumps(data["profile"], ensure_ascii=False),
                    json.dumps(data["style"], ensure_ascii=False),
                    json.dumps(data.get("naming_rules", []), ensure_ascii=False),
                    data["created_at"],
                    data["updated_at"],
                ),
            )
            _clear_tombstone(conn, "template", sid)
            if action == "insert":
                result.added += 1
            else:
                result.updated += 1


def import_all(repo: Path) -> ImportResult:
    result = ImportResult()
    import_rules(repo, result)
    import_texts(repo, result)
    import_templates(repo, result)
    return result


def index_imported(result: ImportResult) -> None:
    for item_id in result.to_index:
        index_item(item_id)
