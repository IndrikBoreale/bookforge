"""Persistence of fix proposals (issue_fixes in project.db)."""

import json
import sqlite3

from app.autofix.models import FixEdit, FixStatus, FixVerification, IssueFix, JobState, Passage
from app.autofix.repetitions import SOURCE as REPETITION
from app.chapters import issues as chapter_issues
from app.chapters.models import LogicIssue
from app.clock import now_iso
from app.craft.service import anchor
from app.hooks import on_chapter_deleted
from app.projects.db import connect
from app.table import Table, Target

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


def latest_for_issue(target: Target, issue_id: int) -> IssueFix | None:
    with _fixes.open(target) as conn:
        row = conn.execute(
            "SELECT * FROM issue_fixes WHERE issue_id = ? ORDER BY id DESC LIMIT 1", (issue_id,)
        ).fetchone()
    return _fixes.row(row) if row else None


def create_fix(
    conn: sqlite3.Connection,
    issue_id: int,
    status: FixStatus,
    instruction: str,
    question: str,
    passages: list[Passage],
    edits: list[FixEdit],
    bases: dict[int, int],
) -> IssueFix:
    conn.execute(f"DELETE FROM issue_fixes WHERE issue_id = ? AND status IN {PENDING}", (issue_id,))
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


@on_chapter_deleted
def clean_up_findings(slug: str, number: int) -> None:
    """Findings and their proposals after chapter `number` was deleted (#390). One hook and
    one transaction for both: which proposals go depends on what happens to the finding.
    Closed findings lose their waiting proposals too, because they can be opened again."""
    with connect(slug) as conn:
        deleted, changed = chapter_issues.remove_chapter(conn, number)
        conn.executemany("DELETE FROM issue_fixes WHERE issue_id = ?", [(i.id,) for i in deleted])
        conn.executemany(
            f"DELETE FROM issue_fixes WHERE issue_id = ? AND status IN {PENDING}",
            [(i.id,) for i in changed],
        )
        _skip_in_running_job(conn, {i.id for i in (*deleted, *changed)})
        for issue in changed:
            if _quote_is_gone(conn, issue):
                chapter_issues.drop_quote(conn, issue.id)


def _quote_is_gone(conn: sqlite3.Connection, issue: LogicIssue) -> bool:
    """Whether no remaining chapter contains the main quote, which does not say where it came
    from. A fixed finding keeps it as history (its fix changed that very passage), and a
    repeated phrase is the finding itself."""
    if not issue.quote.strip() or issue.status == "fixed" or issue.source == REPETITION:
        return False
    latest = "SELECT content FROM chapter_versions WHERE chapter = ? ORDER BY version DESC LIMIT 1"
    texts = [conn.execute(latest, (number,)).fetchone() for number in issue.chapters]
    return not any(text and anchor(text["content"], issue.quote) for text in texts)


def _skip_in_running_job(conn: sqlite3.Connection, issue_ids: set[int]) -> None:
    """A running "Propose all" located these findings in the deleted chapter too, so it must
    not store its proposals for them later."""
    jobs = "SELECT id, items, states FROM autofix_jobs WHERE status = 'in_progress'"
    for job in conn.execute(jobs).fetchall():
        items, states = json.loads(job["items"]), json.loads(job["states"])
        skipped = {key for key in items if int(key) in issue_ids}
        if not skipped:
            continue
        items = {key: item for key, item in items.items() if key not in skipped}
        states |= dict.fromkeys(skipped, "skipped")
        conn.execute(
            "UPDATE autofix_jobs SET items = ?, states = ? WHERE id = ?",
            (json.dumps(items, ensure_ascii=False), json.dumps(states), job["id"]),
        )


def waits_in_job(conn: sqlite3.Connection, job_id: int, issue_id: int) -> bool:
    """Whether the job still has to store a proposal for this finding."""
    sql = "SELECT json_extract(states, ?) AS state FROM autofix_jobs WHERE id = ?"
    row = conn.execute(sql, (f'$."{issue_id}"', job_id)).fetchone()
    return row is not None and row["state"] == "pending"


def wait_again(conn: sqlite3.Connection, job_id: int, issue_ids: list[int]) -> None:
    """The job goes on, and these findings wait for their proposal again: in one transaction, as a
    running job without waiting findings would throw the paid proposals away."""
    sql = "UPDATE autofix_jobs SET status = 'in_progress', finished_at = NULL WHERE id = ?"
    conn.execute(sql, (job_id,))
    for issue_id in issue_ids:
        key = f'$."{issue_id}"'
        conn.execute(
            "UPDATE autofix_jobs SET states = json_replace(states, ?, 'pending'),"
            " errors = json_remove(errors, ?) WHERE id = ?",
            (key, key, job_id),
        )


def set_job_state(
    conn: sqlite3.Connection, job_id: int, issue_id: int, state: JobState, error: str
) -> None:
    key = f'$."{issue_id}"'
    conn.execute(
        "UPDATE autofix_jobs SET states = json_set(states, ?, ?) WHERE id = ?", (key, state, job_id)
    )
    if error:
        conn.execute(
            "UPDATE autofix_jobs SET errors = json_set(errors, ?, ?) WHERE id = ?",
            (key, error, job_id),
        )
