"""Persistence of fix proposals (issue_fixes in project.db)."""

import json
from datetime import UTC, datetime

from app.autofix.models import FixEdit, FixStatus, FixVerification, IssueFix, Passage
from app.errors import not_found
from app.projects.db import connect

# Proposals that still wait for the author; a new proposal replaces them
PENDING = ("ready", "needs_author", "stale")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _fix(row) -> IssueFix:
    data = dict(row)
    data["passages"] = json.loads(data["passages"])
    data["edits"] = json.loads(data["edits"])
    data["bases"] = {int(k): v for k, v in json.loads(data["bases"]).items()}
    data["verification"] = json.loads(data.get("verification") or "null")
    return IssueFix(**data)


def get_fix(slug: str, fix_id: int) -> IssueFix:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM issue_fixes WHERE id = ?", (fix_id,)).fetchone()
    if row is None:
        raise not_found("autofix.not_found", id=fix_id)
    return _fix(row)


def latest_for_issue(slug: str, issue_id: int) -> IssueFix | None:
    with connect(slug) as conn:
        row = conn.execute(
            "SELECT * FROM issue_fixes WHERE issue_id = ? ORDER BY id DESC LIMIT 1", (issue_id,)
        ).fetchone()
    return _fix(row) if row else None


def create_fix(
    slug: str,
    issue_id: int,
    status: FixStatus,
    instruction: str,
    question: str,
    passages: list[Passage],
    edits: list[FixEdit],
    bases: dict[int, int],
) -> IssueFix:
    with connect(slug) as conn:
        conn.execute(
            f"DELETE FROM issue_fixes WHERE issue_id = ? AND status IN {PENDING}", (issue_id,)
        )
        cursor = conn.execute(
            "INSERT INTO issue_fixes (issue_id, status, instruction, question, passages, edits,"
            " bases, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                issue_id,
                status,
                instruction,
                question,
                json.dumps([p.model_dump() for p in passages], ensure_ascii=False),
                json.dumps([e.model_dump() for e in edits], ensure_ascii=False),
                json.dumps(bases),
                _now(),
            ),
        )
        fix_id = cursor.lastrowid
    return get_fix(slug, fix_id)


def set_status(
    slug: str, fix_id: int, status: FixStatus, edits: list[FixEdit] | None = None
) -> IssueFix:
    resolved = None if status in PENDING else _now()
    with connect(slug) as conn:
        if edits is not None:
            conn.execute(
                "UPDATE issue_fixes SET edits = ? WHERE id = ?",
                (json.dumps([e.model_dump() for e in edits], ensure_ascii=False), fix_id),
            )
        conn.execute(
            "UPDATE issue_fixes SET status = ?, resolved_at = ? WHERE id = ?",
            (status, resolved, fix_id),
        )
    return get_fix(slug, fix_id)


def set_verification(slug: str, fix_id: int, verification: FixVerification) -> IssueFix:
    with connect(slug) as conn:
        conn.execute(
            "UPDATE issue_fixes SET verification = ? WHERE id = ?",
            (verification.model_dump_json(), fix_id),
        )
    return get_fix(slug, fix_id)


def latest_by_issue(slug: str) -> dict[int, tuple[FixStatus, str]]:
    """Status and creation time of the latest proposal of every issue that has one."""
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT issue_id, status, created_at FROM issue_fixes WHERE id IN"
            " (SELECT MAX(id) FROM issue_fixes GROUP BY issue_id)"
        ).fetchall()
    return {row["issue_id"]: (row["status"], row["created_at"]) for row in rows}
