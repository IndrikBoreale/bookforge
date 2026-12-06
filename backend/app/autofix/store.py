"""Persistence of fix proposals (issue_fixes in project.db)."""

from app.autofix.models import FixEdit, FixStatus, FixVerification, IssueFix, Passage
from app.clock import now_iso
from app.projects.db import connect
from app.table import Table

# Proposals that still wait for the author; a new proposal replaces them
PENDING = ("ready", "needs_author", "stale")


_fixes = Table(
    "issue_fixes",
    IssueFix,
    json_fields=("passages", "edits", "bases", "verification"),
    not_found_code="autofix.not_found",
)


def get_fix(slug: str, fix_id: int) -> IssueFix:
    return _fixes.get(slug, fix_id)


def latest_for_issue(slug: str, issue_id: int) -> IssueFix | None:
    with connect(slug) as conn:
        row = conn.execute(
            "SELECT * FROM issue_fixes WHERE issue_id = ? ORDER BY id DESC LIMIT 1", (issue_id,)
        ).fetchone()
    return _fixes.row(row) if row else None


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
        return _fixes.insert(
            conn,
            {
                "issue_id": issue_id,
                "status": status,
                "instruction": instruction,
                "question": question,
                "passages": passages,
                "edits": edits,
                "bases": bases,
            },
        )


def set_status(
    slug: str, fix_id: int, status: FixStatus, edits: list[FixEdit] | None = None
) -> IssueFix:
    resolved = None if status in PENDING else now_iso()
    changes = {"status": status, "resolved_at": resolved}
    if edits is not None:
        changes["edits"] = edits
    return _fixes.update(slug, fix_id, changes)


def set_verification(slug: str, fix_id: int, verification: FixVerification) -> IssueFix:
    return _fixes.update(slug, fix_id, {"verification": verification})


def latest_by_issue(slug: str) -> dict[int, tuple[FixStatus, str]]:
    """Status and creation time of the latest proposal of every issue that has one."""
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT issue_id, status, created_at FROM issue_fixes WHERE id IN"
            " (SELECT MAX(id) FROM issue_fixes GROUP BY issue_id)"
        ).fetchall()
    return {row["issue_id"]: (row["status"], row["created_at"]) for row in rows}
