"""Two entries of an imported volume become one (M34): what the volume stores for the one that goes
follows to the one that stays. `remap` of the features only gives an entry another ID; here both
may have a row of the same kind, so rows are joined and nothing is overwritten.

The tables are those of `app.story_data.ENTRIES`. The files are changed first and the caller's
transaction ends last: after an interruption both entries are still there, and doing it again
finds the files done."""

import json
import sqlite3

from app.appendix import service as appendix
from app.bible import store as bible
from app.book_import.analysis import join_texts, names
from app.clock import now_iso
from app.projects import store as projects
from app.projects.db import connect
from app.timeline.models import STATE_FIELDS


def follow(conn: sqlite3.Connection, slug: str, gone: int, stays: int) -> None:
    """`conn` is the open transaction of the volume's `project.db`."""
    _appendix(slug, gone, stays)
    for project in projects.list_projects():
        if project.translation_of == slug:
            _glossary(project.slug, gone, stays)
    _states(conn, gone, stays)
    _relations(conn, gone, stays)
    conn.execute("UPDATE chapter_questions SET entity_id = ? WHERE entity_id = ?", (stays, gone))


def _states(conn: sqlite3.Connection, gone: int, stays: int) -> None:
    """One row per chapter: two are joined field by field. What the author confirmed wins over a
    proposal, which then only fills empty fields."""
    kept = {
        row["chapter"]: row
        for row in conn.execute("SELECT * FROM entity_states WHERE entity_id = ?", (stays,))
    }
    for row in conn.execute("SELECT * FROM entity_states WHERE entity_id = ?", (gone,)).fetchall():
        other = kept.get(row["chapter"])
        if other is None:
            conn.execute("UPDATE entity_states SET entity_id = ? WHERE id = ?", (stays, row["id"]))
            continue
        same = row["status"] == other["status"]
        first, second = (other, row) if same or other["status"] == "confirmed" else (row, other)
        values = [
            join_texts(first[f], second[f], between="; ") if same else first[f] or second[f]
            for f in STATE_FIELDS
        ]
        sets = ", ".join(f"{f} = ?" for f in STATE_FIELDS)
        conn.execute("DELETE FROM entity_states WHERE id = ?", (row["id"],))
        conn.execute(
            f"UPDATE entity_states SET {sets}, status = ?, updated_at = ? WHERE id = ?",
            (*values, first["status"], now_iso(), other["id"]),
        )


def _relations(conn: sqlite3.Connection, gone: int, stays: int) -> None:
    """None of the entry with itself, and one per pair and chapter: a confirmed one stays, else
    that of the entry that stays. Two the author confirmed both stay if they say different things:
    the author sees them and decides."""
    before = {
        row["id"]
        for row in conn.execute("SELECT id FROM relations WHERE ? IN (a_id, b_id)", (gone,))
    }
    for column in ("a_id", "b_id"):
        conn.execute(f"UPDATE relations SET {column} = ? WHERE {column} = ?", (stays, gone))
    conn.execute("DELETE FROM relations WHERE a_id = b_id AND a_id = ?", (stays,))
    pairs: dict[tuple[int, int], list[sqlite3.Row]] = {}
    for row in conn.execute("SELECT * FROM relations WHERE ? IN (a_id, b_id)", (stays,)):
        pairs.setdefault((row["chapter"], row["a_id"] + row["b_id"] - stays), []).append(row)
    for rows in pairs.values():
        if not any(row["id"] in before for row in rows):
            continue
        first, *others = sorted(rows, key=lambda r: (r["proposed"], r["id"] in before, r["id"]))
        label = first["label"]
        for row in others:
            joined = join_texts(label, row["label"], between="; ")
            fits = len(joined) <= 200
            if not row["proposed"] and not (fits and row["kind"] == first["kind"]):
                continue
            if row["proposed"] == first["proposed"] and fits:
                label = joined
            conn.execute("DELETE FROM relations WHERE id = ?", (row["id"],))
        if label != first["label"]:
            conn.execute("UPDATE relations SET label = ? WHERE id = ?", (label, first["id"]))


def _appendix(slug: str, gone: int, stays: int) -> None:
    """Both have a text of their own: both are kept. Left out only if both were."""
    with appendix._save_lock:
        stored = appendix.store.load(slug)
        if gone not in stored.texts and gone not in stored.excluded:
            return
        text = join_texts(stored.texts.get(stays, ""), stored.texts.pop(gone, ""))
        if text:
            stored.texts[stays] = text
        out = {gone, stays} <= set(stored.excluded)
        stored.excluded = [i for i in stored.excluded if i != gone and (i != stays or out)]
        appendix.store.save(slug, stored)


def _glossary(translation: str, gone: int, stays: int) -> None:
    """The name of the entry that stays, or a confirmed one; the other becomes its alias. The same
    goes for the entries both have in the Bible of the translation, else they would clash there."""
    with connect(translation) as conn:
        rows = {
            row["source_id"]: row
            for row in conn.execute(
                "SELECT * FROM glossary WHERE source_id IN (?, ?)", (gone, stays)
            )
        }
        if gone not in rows:
            return
        if stays not in rows:
            conn.execute("UPDATE glossary SET source_id = ? WHERE source_id = ?", (stays, gone))
            return
        first, second = rows[stays], rows[gone]
        if second["status"] == "confirmed" and first["status"] != "confirmed":
            first, second = second, first
        aliases = _aliases(first, second, "name", "aliases")
        source_aliases = _aliases(first, second, "source_name", "source_aliases")
        conn.execute("DELETE FROM glossary WHERE source_id = ?", (second["source_id"],))
        targets = [t for t in (first["target_entity_id"], second["target_entity_id"]) if t]
        conn.execute(
            "UPDATE glossary SET source_id = ?, aliases = ?, source_aliases = ?, description = ?,"
            " reason = ?, target_entity_id = ? WHERE source_id = ?",
            (
                stays,
                aliases,
                source_aliases,
                join_texts(first["description"], second["description"])
                if first["status"] == second["status"]
                else first["description"] or second["description"],
                first["reason"] or second["reason"],
                targets[0] if targets else None,
                first["source_id"],
            ),
        )
        if len(set(targets)) == 2:
            _translated(conn, translation, gone=targets[1], stays=targets[0])


def _translated(conn: sqlite3.Connection, translation: str, gone: int, stays: int) -> None:
    other = bible.entities.find(conn, gone)
    entity = bible.entities.find(conn, stays)
    if other is None or entity is None:
        return
    follow(conn, translation, gone, stays)
    bible.entities.delete(conn, gone)
    chapters = [e.first_chapter for e in (entity, other) if e.first_chapter]
    changes = {
        "aliases": [n for n in names([entity, other]) if n != entity.name],
        "description": join_texts(entity.description, other.description),
        "attributes": {**other.attributes, **entity.attributes},
        "always_include": entity.always_include or other.always_include,
        "first_chapter": min(chapters, default=None),
        "voice": other.voice if entity.voice.empty else entity.voice,
    }
    bible.entities.update(conn, stays, changes)


def _aliases(first: sqlite3.Row, second: sqlite3.Row, name: str, aliases: str) -> str:
    known: dict[str, str] = {}
    for row in (first, second):
        for text in [row[name], *json.loads(row[aliases])]:
            known.setdefault(text.casefold(), text)
    del known[first[name].casefold()]
    return json.dumps(list(known.values()), ensure_ascii=False)
