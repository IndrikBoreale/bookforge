"""Database -> files in the sync repo. Only own texts, rules, templates and tombstones;
reference books never leave the device."""

import shutil
from pathlib import Path

from app.db import connect, row_to_dict
from app.library import store as library
from app.sync.layout import (
    FORMAT,
    MANIFEST,
    META,
    RULES,
    TEMPLATES,
    TEXT,
    TEXTS,
    dumps,
    tombstone,
    write_if_changed,
)


def _rule(row) -> dict:
    row = row_to_dict(row, json_fields=("examples", "sources"))
    return {
        "sync_id": row["sync_id"],
        "language": row["language"],
        "genre": row["genre"],
        "text": row["text"],
        "status": row["status"],
        "evidence_count": row["evidence_count"],
        "examples": row["examples"],
        "sources": row["sources"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _text_meta(row, fingerprint: str | None) -> dict:
    row = row_to_dict(row, json_fields=("metrics",))
    return {
        "sync_id": row["sync_id"],
        "title": row["title"],
        "author": row["author"],
        "language": row["language"],
        "genre": row["genre"],
        "weight": row["weight"],
        "filename": row["filename"],
        "word_count": row["word_count"],
        "metrics": row["metrics"],
        "source_project": row["source_project"],
        "fingerprint": fingerprint,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _template(row) -> dict:
    row = row_to_dict(row, json_fields=("profile", "style", "naming_rules"))
    return {
        "sync_id": row["sync_id"],
        "name": row["name"],
        "language": row["language"],
        "profile": row["profile"],
        "style": row["style"],
        "naming_rules": row["naming_rules"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def export_all(repo: Path) -> None:
    write_if_changed(repo / MANIFEST, dumps({"format": FORMAT}))
    with connect() as conn:
        rules = conn.execute("SELECT * FROM learned_rules").fetchall()
        texts = conn.execute("SELECT * FROM library_items WHERE kind = 'own'").fetchall()
        templates = conn.execute("SELECT * FROM style_templates").fetchall()
        tombstones = conn.execute("SELECT * FROM sync_tombstones").fetchall()

    for row in rules:
        write_if_changed(repo / RULES / f"{row['sync_id']}.json", dumps(_rule(row)))

    for row in texts:
        try:
            text = library.read_text(row["id"])
        except Exception:
            continue  # Text missing locally (e.g. upload aborted): don't overwrite anything.
        folder = repo / TEXTS / row["sync_id"]
        write_if_changed(folder / TEXT, text)
        meta = _text_meta(row, library.fingerprint(row["id"]))
        write_if_changed(folder / META, dumps(meta))

    for row in templates:
        write_if_changed(repo / TEMPLATES / f"{row['sync_id']}.json", dumps(_template(row)))

    for row in tombstones:
        content = dumps(tombstone(row["sync_id"], row["deleted_at"]))
        if row["kind"] == "rule":
            write_if_changed(repo / RULES / f"{row['sync_id']}.json", content)
        elif row["kind"] == "template":
            write_if_changed(repo / TEMPLATES / f"{row['sync_id']}.json", content)
        elif row["kind"] == "text":
            folder = repo / TEXTS / row["sync_id"]
            if (folder / TEXT).exists():
                (folder / TEXT).unlink()
            if folder.is_dir():
                for extra in folder.iterdir():
                    if extra.name != META:
                        shutil.rmtree(extra) if extra.is_dir() else extra.unlink()
            write_if_changed(folder / META, content)
