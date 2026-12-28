"""Logic problems found by a later whole-book check (contradictions, timeline and
knowledge errors). Each problem is shown at every chapter it involves and can be fixed
from there: Claude rewrites the chapter with the explanation as feedback."""

import hashlib
import json
import logging
import re
import sqlite3
from collections import Counter

from app.chapters.models import IssueStatus, LogicIssue
from app.clock import now_iso
from app.errors import conflict
from app.projects.db import connect
from app.table import Table, Target

log = logging.getLogger(__name__)

FIX_TEXT = {
    "de": {
        "intro": (
            "Eine spätere Logikprüfung des ganzen Buches hat in diesem Kapitel einen Fehler "
            "gefunden. Behebe genau diesen Fehler und ändere sonst so wenig wie möglich."
        ),
        "category": "Art",
        "chapters": "Betroffene Kapitel",
        "quote": "Textstelle",
        "explanation": "Erklärung",
        "suggestion": "Vorschlag",
        "choice": "So soll der Fehler gelöst werden (Entscheidung des Autors)",
        "quotes": ("„", "“"),
    },
    "en": {
        "intro": (
            "A later logic check of the whole book found an error in this chapter. Fix exactly "
            "this error and change as little else as possible."
        ),
        "category": "Kind",
        "chapters": "Chapters involved",
        "quote": "Passage",
        "explanation": "Explanation",
        "suggestion": "Suggestion",
        "choice": "Resolve it this way (the author's decision)",
        "quotes": ("“", "”"),
    },
}


_issues = Table(
    "chapter_issues",
    LogicIssue,
    json_fields=("chapters", "quotes", "options"),
    not_found_code="issue.not_found",
)
_issue = _issues.row


def fingerprint(category: str, chapters: list[int], quote: str) -> str:
    """Category, chapters and normalized quote, so a later review recognizes a finding
    that was already fixed or rejected (M20)."""
    normalized = " ".join(re.findall(r"\w+", quote.lower()))
    key = f"{category}|{','.join(map(str, sorted(chapters)))}|{normalized}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def list_issues(
    slug: str, status: IssueStatus | None = None, chapter: int | None = None
) -> list[LogicIssue]:
    found = _issues.list(slug, "status = ?", (status,)) if status else _issues.list(slug)
    if chapter is not None:
        found = [i for i in found if chapter in i.chapters]
    return found


def awaiting_approval(
    slug: str, approved: set[int], chapter: int | None = None
) -> list[LogicIssue]:
    """Issues fixed in a chapter that is not approved again yet (M20). `approved`: the
    numbers of the approved chapters."""
    return [
        i
        for i in list_issues(slug, "fixed", chapter)
        if i.fixed_chapter and i.fixed_chapter not in approved
    ]


def open_counts(conn) -> Counter[int]:
    """Number of open problems per chapter, for the chapter list. A row that cannot be read does
    not hide the chapters; `list_issues` still fails on it."""
    counts: Counter[int] = Counter()
    for row in conn.execute("SELECT id, chapters FROM chapter_issues WHERE status = 'open'"):
        try:
            counts.update(set(json.loads(row["chapters"])))
        except (ValueError, TypeError):
            log.warning("Row %s of chapter_issues cannot be read", row["id"])
    return counts


def get_issue(target: Target, issue_id: int) -> LogicIssue:
    return _issues.get(target, issue_id)


def require_open(slug: str, issue_id: int, number: int) -> LogicIssue:
    issue = get_issue(slug, issue_id)
    if issue.status != "open":
        raise conflict("issue.not_open", id=issue_id)
    if number not in issue.chapters:
        raise conflict("issue.other_chapter", id=issue_id, number=number)
    return issue


# Sources a new whole-book review replaces: its own findings and those of the verification
# after an accepted fix (M20)
REVIEW_SOURCES = ("review", "verify")

# Instead of the fingerprint of a closed finding whose other side was deleted with its
# chapter: it stays as history but matches no new finding and is not listed for the next
# review. An empty fingerprint has another meaning: findings from before the column existed.
OUTDATED = "outdated"


def remove_chapter(
    conn: sqlite3.Connection, number: int
) -> tuple[list[LogicIssue], list[LogicIssue]]:
    """Takes the deleted chapter `number` out of every finding that names it; returns the
    deleted findings and the changed ones. A finding without another chapter goes, and so
    does an open one of the whole-book review with only one left: a contradiction needs two
    sides. The others stay for their remaining chapters."""
    deleted, changed = [], []
    for issue in _issues.list(conn):
        if number not in issue.chapters:
            continue
        remaining = sorted({n for n in issue.chapters if n != number})
        reviewed = issue.source in REVIEW_SOURCES
        if not remaining or (reviewed and issue.status == "open" and len(remaining) == 1):
            _issues.delete(conn, issue.id)
            deleted.append(issue)
            continue
        changes = {
            "chapters": remaining,
            "quotes": [q for q in issue.quotes if q.chapter != number],
            "fixed_chapter": None if issue.fixed_chapter == number else issue.fixed_chapter,
        }
        if reviewed and len(remaining) == 1:
            changes["fingerprint"] = OUTDATED
        elif reviewed and issue.fingerprint:
            quote = issue.quote
            if not quote and fingerprint(issue.category, issue.chapters, "") != issue.fingerprint:
                # Lost to an earlier deletion (`drop_quote`): it must not match a finding that
                # was reported without a quote
                quote = issue.fingerprint
            changes["fingerprint"] = fingerprint(issue.category, remaining, quote)
        changed.append(_issues.update(conn, issue.id, changes))
    return deleted, changed


def drop_quote(conn: sqlite3.Connection, issue_id: int) -> None:
    """The main quote. The fingerprint still stands for the quote as reported."""
    _issues.update(conn, issue_id, {"quote": ""})


def replace_from_review(slug: str, findings, existing: set[int]) -> int:
    """Open problems of the previous whole-book check are replaced by the new findings.
    Fixed and dismissed problems stay as history, and so do open issues of other sources
    (threads, setups, state conflicts; M20). A finding the author dismissed before (same
    fingerprint) is not created again; one that is still open keeps its id, so its fix
    proposals stay attached. Findings without a known chapter are only part of the report."""
    now = now_iso()
    created = 0
    sources = ",".join("?" * len(REVIEW_SOURCES))
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT id, status, fingerprint FROM chapter_issues"
            f" WHERE source IN ({sources}) AND status IN ('open', 'dismissed')",
            REVIEW_SOURCES,
        ).fetchall()
        dismissed = {r["fingerprint"] for r in rows if r["status"] == "dismissed"}
        open_ids = [r["id"] for r in rows if r["status"] == "open"]
        previous = {r["fingerprint"]: r["id"] for r in rows if r["status"] == "open"}
        kept: set[int] = set()
        for finding in findings:
            numbers = sorted({n for n in finding.chapters if n in existing})
            if not numbers:
                continue
            fp = fingerprint(finding.category, numbers, finding.quote)
            if fp in dismissed:
                continue
            quotes = [
                q.model_dump() for q in finding.quotes if q.chapter in numbers and q.quote.strip()
            ]
            values = (
                json.dumps(numbers),
                finding.category,
                finding.severity,
                finding.quote,
                finding.explanation,
                finding.suggestion,
                json.dumps(quotes, ensure_ascii=False),
                json.dumps(_options(finding), ensure_ascii=False),
            )
            issue_id = previous.get(fp)
            if issue_id is not None and issue_id not in kept:
                conn.execute(
                    "UPDATE chapter_issues SET chapters = ?, category = ?, severity = ?,"
                    " quote = ?, explanation = ?, suggestion = ?, quotes = ?, options = ?,"
                    " source = 'review'"
                    " WHERE id = ?",
                    (*values, issue_id),
                )
                kept.add(issue_id)
            else:
                conn.execute(
                    "INSERT INTO chapter_issues (chapters, category, severity, quote,"
                    " explanation, suggestion, quotes, options, status, created_at, source,"
                    " fingerprint) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, 'review', ?)",
                    (*values, now, fp),
                )
            created += 1
        conn.executemany(
            "DELETE FROM chapter_issues WHERE id = ?",
            [(i,) for i in open_ids if i not in kept],
        )
    return created


def _options(finding) -> list[str]:
    """At most three distinct, non-empty resolution options of a finding."""
    seen: list[str] = []
    for option in (" ".join(o.split())[:300] for o in getattr(finding, "options", [])):
        if option and option.casefold() not in {s.casefold() for s in seen}:
            seen.append(option)
    return seen[:3]


def dismissed_findings(slug: str, limit: int = 30) -> list[LogicIssue]:
    """The latest findings the author dismissed (review, verification, state check), for
    the ignore list of the next review. Beta reader findings and voice
    findings are matters of taste and repetitions are counted locally, not errors the review
    would report, so they stay out, and so do findings whose other side was deleted."""
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT * FROM chapter_issues WHERE status = 'dismissed'"
            " AND source NOT IN ('thread', 'setup', 'beta_reader', 'repetition', 'voice')"
            " AND fingerprint != ? ORDER BY resolved_at DESC, id DESC LIMIT ?",
            (OUTDATED, limit),
        ).fetchall()
    return [_issue(r) for r in rows]


def add_issue(
    slug: str,
    source: str,
    chapters: list[int],
    category: str,
    severity: str,
    quote: str,
    explanation: str,
    suggestion: str,
    fingerprint: str,
) -> LogicIssue:
    """An open issue from another source than the review (M20), or the open issue of that
    source with the same fingerprint (updated to the new text and chapters)."""
    with connect(slug) as conn:
        row = conn.execute(
            "SELECT id FROM chapter_issues WHERE status = 'open' AND source = ?"
            " AND fingerprint = ?",
            (source, fingerprint),
        ).fetchone()
        values = (json.dumps(sorted(set(chapters))), category, severity, quote, explanation)
        if row:
            issue_id = row["id"]
            conn.execute(
                "UPDATE chapter_issues SET chapters = ?, category = ?, severity = ?, quote = ?,"
                " explanation = ?, suggestion = ? WHERE id = ?",
                (*values, suggestion, issue_id),
            )
        else:
            issue_id = conn.execute(
                "INSERT INTO chapter_issues (chapters, category, severity, quote, explanation,"
                " suggestion, status, created_at, quotes, source, fingerprint)"
                " VALUES (?, ?, ?, ?, ?, ?, 'open', ?, '[]', ?, ?)",
                (*values, suggestion, now_iso(), source, fingerprint),
            ).lastrowid
    return get_issue(slug, issue_id)


def fingerprints(slug: str, source: str, status: IssueStatus) -> dict[str, int]:
    """Issue id by fingerprint of one source and status."""
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT id, fingerprint FROM chapter_issues WHERE source = ? AND status = ?",
            (source, status),
        ).fetchall()
    return {row["fingerprint"]: row["id"] for row in rows}


def delete_open(slug: str, ids: list[int]) -> None:
    with connect(slug) as conn:
        conn.executemany(
            "DELETE FROM chapter_issues WHERE id = ? AND status = 'open'", [(i,) for i in ids]
        )


def set_status(
    slug: str, issue_id: int, status: IssueStatus, fixed_chapter: int | None = None
) -> LogicIssue:
    resolved = None if status == "open" else now_iso()
    changes = {"status": status, "fixed_chapter": fixed_chapter, "resolved_at": resolved}
    return _issues.update(slug, issue_id, changes)


def fix_feedback(issue: LogicIssue, lang: str, choice: str = "") -> str:
    """Revision instruction for Claude, stored as the feedback of the new version."""
    t = FIX_TEXT.get(lang, FIX_TEXT["en"])
    lines = [t["intro"], "", f"{t['category']}: {issue.category} ({issue.severity})"]
    if len(issue.chapters) > 1:
        lines.append(f"{t['chapters']}: {', '.join(map(str, issue.chapters))}")
    if issue.quote.strip():
        left, right = t["quotes"]
        lines.append(f"{t['quote']}: {left}{issue.quote.strip()}{right}")
    lines.append(f"{t['explanation']}: {issue.explanation.strip()}")
    if choice.strip():
        # M26: the author decided how to resolve it; this replaces the suggestion
        lines.append(f"{t['choice']}: {choice.strip()}")
    elif issue.suggestion.strip():
        lines.append(f"{t['suggestion']}: {issue.suggestion.strip()}")
    return "\n".join(lines)
