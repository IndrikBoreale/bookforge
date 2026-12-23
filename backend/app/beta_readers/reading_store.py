"""Reader recaps and reactions in project.db (tables `beta_recaps`, `beta_reactions`)."""

import json

from app.beta_readers.models import Reaction
from app.clock import now_iso
from app.hooks import on_chapter_deleted
from app.projects.db import connect


def get_recaps(slug: str, hashes: dict[int, str]) -> dict[int, str]:
    """Cached recaps for {chapter: text hash}; chapters without a matching recap are missing."""
    found: dict[int, str] = {}
    with connect(slug) as conn:
        for number, text_hash in hashes.items():
            row = conn.execute(
                "SELECT recap FROM beta_recaps WHERE chapter = ? AND text_hash = ?",
                (number, text_hash),
            ).fetchone()
            if row is not None:
                found[number] = row["recap"]
    return found


def save_recap(slug: str, number: int, text_hash: str, recap: str) -> None:
    with connect(slug) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO beta_recaps (chapter, text_hash, recap, created_at)"
            " VALUES (?, ?, ?, ?)",
            (number, text_hash, recap, now_iso()),
        )


def reaction_hashes(slug: str, number: int) -> dict[int, str]:
    """{persona id: input hash} of the stored reactions of one chapter."""
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT persona_id, input_hash FROM beta_reactions WHERE chapter = ?", (number,)
        ).fetchall()
    return {r["persona_id"]: r["input_hash"] for r in rows}


def save_reactions(
    slug: str,
    number: int,
    reactions: list[Reaction],
    *,
    input_hash: str,
    text_hash: str,
    job_id: int,
    model: str,
) -> None:
    now = now_iso()
    with connect(slug) as conn:
        for reaction in reactions:
            conn.execute(
                "INSERT OR REPLACE INTO beta_reactions (chapter, persona_id, input_hash,"
                " text_hash, job_id, model, data, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    number,
                    reaction.persona_id,
                    input_hash,
                    text_hash,
                    job_id,
                    model,
                    json.dumps(reaction.model_dump(), ensure_ascii=False),
                    now,
                ),
            )


def reactions(slug: str, numbers: list[int], persona_ids: list[int]) -> dict[int, list[Reaction]]:
    """Stored reactions per chapter, in persona order."""
    if not numbers or not persona_ids:
        return {}
    order = {pid: i for i, pid in enumerate(persona_ids)}
    marks = ", ".join("?" * len(numbers))
    with connect(slug) as conn:
        rows = conn.execute(
            f"SELECT chapter, persona_id, data FROM beta_reactions WHERE chapter IN ({marks})",
            numbers,
        ).fetchall()
    result: dict[int, list[Reaction]] = {}
    for row in rows:
        if row["persona_id"] in order:
            result.setdefault(row["chapter"], []).append(
                Reaction.model_validate(json.loads(row["data"]))
            )
    for items in result.values():
        items.sort(key=lambda r: order[r.persona_id])
    return result


def chapter_rows(slug: str, number: int) -> list[dict]:
    """Stored reactions of one chapter with the text hash they were read from."""
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT persona_id, text_hash, created_at, data FROM beta_reactions WHERE chapter = ?",
            (number,),
        ).fetchall()
    return [
        {
            "persona_id": r["persona_id"],
            "text_hash": r["text_hash"],
            "created_at": r["created_at"],
            "reaction": Reaction.model_validate(json.loads(r["data"])),
        }
        for r in rows
    ]


@on_chapter_deleted
def delete_for_chapter(slug: str, number: int) -> None:
    with connect(slug) as conn:
        conn.execute("DELETE FROM beta_recaps WHERE chapter = ?", (number,))
        conn.execute("DELETE FROM beta_reactions WHERE chapter = ?", (number,))
