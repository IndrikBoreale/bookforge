"""Claude reads a chapter for seconds, and the author can reopen, change or delete it in that
time. `read` notes which text a call gets; `storing` opens the transaction for its answer only
while that text still counts. The check and the writes share the transaction, so nothing can
slip in between:

    text = reading.read(slug, number)
    answer = complete_model(..., prompt=text.content)
    with reading.storing(slug, text) as conn: ...

A call about the whole book leaves out what no longer counts: it compares `latest_versions`
from before it read anything with those in the transaction for its answer.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from app.errors import conflict, not_found
from app.projects.db import connect, writing


@dataclass(frozen=True)
class ReadText:
    number: int
    # Row of the version, None without a text. Never given out twice, unlike version numbers:
    # a chapter deleted and written again starts at version 1 too.
    version_id: int | None
    content: str
    # Only the latest text of an approved chapter counts (what approval hooks record). Without:
    # a later version does no harm, but the text must still belong to the chapter.
    approved: bool


def _versions(conn: sqlite3.Connection, number: int, approved: bool) -> list[sqlite3.Row]:
    """The chapter's versions, latest first; refuses a missing or not approved chapter."""
    chapter = conn.execute("SELECT status FROM chapters WHERE number = ?", (number,)).fetchone()
    if chapter is None:
        raise not_found("chapter.not_found", number=number)
    if approved and chapter["status"] != "approved":
        raise conflict("chapter.not_approved", number=number)
    return conn.execute(
        "SELECT id, content FROM chapter_versions WHERE chapter = ? ORDER BY version DESC",
        (number,),
    ).fetchall()


def read(slug: str, number: int, *, approved: bool = True) -> ReadText:
    with connect(slug) as conn:
        versions = _versions(conn, number, approved)
    latest = versions[0] if versions else {"id": None, "content": ""}
    return ReadText(number, latest["id"], latest["content"], approved)


@contextmanager
def storing(slug: str, text: ReadText) -> Iterator[sqlite3.Connection]:
    with writing(slug) as conn:
        ids = [row["id"] for row in _versions(conn, text.number, text.approved)] or [None]
        if text.version_id not in (ids[:1] if text.approved else ids):
            raise conflict("chapter.text_changed", number=text.number)
        yield conn


def latest_versions(conn: sqlite3.Connection) -> dict[int, int | None]:
    """The row of every chapter's latest version, None without a text."""
    sql = (
        "SELECT number, (SELECT id FROM chapter_versions WHERE chapter = number"
        " ORDER BY version DESC LIMIT 1) FROM chapters"
    )
    return {number: version for number, version in conn.execute(sql)}
