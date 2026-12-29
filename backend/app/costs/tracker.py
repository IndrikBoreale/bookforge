"""Records every Claude call with tokens, cost and purpose; per-project budgets.

What a call was for (project, chapter, action) comes from a context variable. The
UsageMiddleware sets it per HTTP request from the URL, so feature code does not need to pass
it through; code can refine it with usage_context(action=...).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from sqlite3 import Connection
from typing import Any, Literal

from pydantic import BaseModel

from app.costs import pricing
from app.costs.context import (  # noqa: F401 (re-exported)
    ACTIONS,
    CONFIRM_HEADER,
    GENERIC,
    UsageContext,
    UsageMiddleware,
    context_for_path,
    current,
    usage_context,
)
from app.db import connect
from app.errors import AppError

# Share of the budget from which the UI shows a warning.
WARN_RATIO = 0.8


# --- Recording -----------------------------------------------------------------------


def _get(usage: Any, name: str) -> int:
    value = usage.get(name) if isinstance(usage, dict) else getattr(usage, name, None)
    return int(value or 0)


def _write_1h(usage: Any) -> int:
    """Cache writes with the 1-hour TTL. The API breaks writes down by TTL in
    usage.cache_creation; without it (fakes, older dicts) all writes count as 5-minute."""
    breakdown = (
        usage.get("cache_creation")
        if isinstance(usage, dict)
        else getattr(usage, "cache_creation", None)
    )
    if breakdown is not None:
        return _get(breakdown, "ephemeral_1h_input_tokens")
    return _get(usage, "cache_write_1h_tokens")


def usage_dict(usage: Any) -> dict[str, int]:
    """Normalize an SDK usage object (or dict) to the billed token counts. cache_write_tokens
    is the total of all writes, cache_write_1h_tokens the 1-hour part of it."""
    return {
        "input_tokens": _get(usage, "input_tokens"),
        "output_tokens": _get(usage, "output_tokens"),
        "cache_read_tokens": _get(usage, "cache_read_input_tokens")
        or _get(usage, "cache_read_tokens"),
        "cache_write_tokens": _get(usage, "cache_creation_input_tokens")
        or _get(usage, "cache_write_tokens"),
        "cache_write_1h_tokens": _write_1h(usage),
    }


@dataclass(frozen=True)
class CallInfo:
    """What a call was beyond its tokens (M32); whatever is not known stays None."""

    profile: str | None = None
    effort: str | None = None
    duration_ms: int | None = None
    stop_reason: str | None = None
    prompt_chars: int | None = None


def _book(slug: str) -> str:
    """The book whose budget a project spends: a plot variant (M31) that of its original."""
    from app.projects.store import book_of

    return book_of(slug)


def _belongs(slug: str | None) -> tuple[str | None, str | None]:
    """The book a call counts towards, and the original if that is a translation."""
    from app.projects import store as projects

    project = projects.stored(slug) if slug else None
    if project is None:
        return slug, None
    return project.variant_of or slug, project.translation_of


def record(
    model: str,
    usage: Any,
    *,
    batch: bool = False,
    chapter: int | None = None,
    ctx: UsageContext | None = None,
    info: CallInfo | None = None,
    once: Callable[[Connection], bool] | None = None,
) -> float:
    """Store one call. Returns its cost in USD. cache_write_tokens is the total of cache
    writes, cache_write_1h_tokens the 1-hour part of it. `once` runs in the same transaction and
    says whether the call is still to be stored (the results of a batch are read repeatedly)."""
    info = info or CallInfo()
    ctx = ctx or current()
    tokens = usage_dict(usage)
    cost = pricing.cost_usd(model, batch=batch, **tokens)
    pricing.warn_if_unknown(model)
    book, original = _belongs(ctx.project)
    with connect() as conn:
        if once is not None and not once(conn):
            return 0.0
        conn.execute(
            "INSERT INTO llm_usage (project, book, chapter, action, model, batch, input_tokens,"
            " output_tokens, cache_read_tokens, cache_write_tokens, cost_usd, created_at, profile,"
            " effort, duration_ms, stop_reason, cache_write_1h_tokens, prompt_chars, original)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                ctx.project,
                book,
                chapter if chapter is not None else ctx.chapter,
                ctx.action,
                model,
                int(batch),
                tokens["input_tokens"],
                tokens["output_tokens"],
                tokens["cache_read_tokens"],
                tokens["cache_write_tokens"],
                cost,
                datetime.now(UTC).isoformat(),
                info.profile,
                info.effort,
                info.duration_ms,
                info.stop_reason,
                tokens["cache_write_1h_tokens"],
                info.prompt_chars,
                original,
            ),
        )
    return cost


# --- Reports -------------------------------------------------------------------------


class UsageTotals(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float = 0.0


class UsageRow(UsageTotals):
    key: str


class ChapterUsage(UsageTotals):
    chapter: int
    by_action: list[UsageRow]


class ProjectUsage(BaseModel):
    project: str
    total: UsageTotals
    by_action: list[UsageRow]
    by_model: list[UsageRow]
    chapters: list[ChapterUsage]
    variants: list[UsageRow]
    budget: "Budget"


class OverallUsage(BaseModel):
    total: UsageTotals
    by_action: list[UsageRow]
    by_model: list[UsageRow]
    by_project: list[UsageRow]


SUMS = (
    "COUNT(*) AS calls, COALESCE(SUM(input_tokens), 0) AS input_tokens,"
    " COALESCE(SUM(output_tokens), 0) AS output_tokens,"
    " COALESCE(SUM(cache_read_tokens), 0) AS cache_read_tokens,"
    " COALESCE(SUM(cache_write_tokens), 0) AS cache_write_tokens,"
    " COALESCE(SUM(cost_usd), 0) AS cost_usd"
)


def _totals(conn, where: str, params: tuple) -> UsageTotals:
    row = conn.execute(f"SELECT {SUMS} FROM llm_usage {where}", params).fetchone()
    return UsageTotals.model_validate(dict(row))


def _grouped(conn, column: str, where: str, params: tuple) -> list[UsageRow]:
    rows = conn.execute(
        f"SELECT COALESCE({column}, '') AS key, {SUMS} FROM llm_usage {where}"
        f" GROUP BY {column} ORDER BY cost_usd DESC",
        params,
    ).fetchall()
    return [UsageRow.model_validate(dict(r)) for r in rows]


def usage_since(slug: str, chapter: int, since: str) -> UsageTotals:
    """All calls of one chapter since a timestamp (M25: live usage after a draft)."""
    with connect() as conn:
        return _totals(
            conn, "WHERE project = ? AND chapter = ? AND created_at >= ?", (slug, chapter, since)
        )


def spent_since(slug: str, chapter: int, since: str, action_prefix: str) -> float:
    """Cost of one chapter's calls of one feature since a timestamp (e.g. an autopilot run)."""
    with connect() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM llm_usage"
            " WHERE project = ? AND chapter = ? AND created_at >= ? AND action LIKE ?",
            (slug, chapter, since, f"{action_prefix}%"),
        ).fetchone()
    return float(row[0])


def last_call_at(
    slug: str,
    chapter: int | None = None,
    actions: tuple[str, ...] = (),
    profiles: tuple[str, ...] = (),
    model: str | None = None,
) -> datetime | None:
    """When the project's (or chapter's) last call, of one of `actions` or `profiles` and on
    `model` if given, was made: whether its cache entries may still be alive (costs/estimate.py)."""
    where, params = "WHERE project = ?", [slug]
    if chapter is not None:
        where += " AND chapter = ?"
        params.append(chapter)
    for column, allowed in (("action", actions), ("profile", profiles)):
        if allowed:
            where += f" AND {column} IN ({', '.join('?' for _ in allowed)})"
            params += allowed
    if model is not None:
        where += " AND model = ?"
        params.append(model)
    with connect() as conn:
        row = conn.execute(f"SELECT MAX(created_at) FROM llm_usage {where}", params).fetchone()
    return datetime.fromisoformat(row[0]) if row and row[0] else None


def project_usage(slug: str) -> ProjectUsage:
    """A book's totals include its plot variants, also discarded ones (`variants` has a row
    for each); `chapters` are only its own. A variant's usage is its own, on the book's budget."""
    book = _book(slug)
    where, params = "WHERE book = ?" if book == slug else "WHERE project = ?", (slug,)
    with connect() as conn:
        total = _totals(conn, where, params)
        numbers = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT chapter FROM llm_usage WHERE project = ?"
                " AND chapter IS NOT NULL ORDER BY chapter",
                params,
            )
        ]
        chapter_rows = []
        for n in numbers:
            cw, cp = "WHERE project = ? AND chapter = ?", (slug, n)
            chapter_rows.append(
                ChapterUsage(
                    chapter=n,
                    by_action=_grouped(conn, "action", cw, cp),
                    **_totals(conn, cw, cp).model_dump(),
                )
            )
        return ProjectUsage(
            project=slug,
            total=total,
            by_action=_grouped(conn, "action", where, params),
            by_model=_grouped(conn, "model", where, params),
            chapters=chapter_rows,
            variants=_grouped(conn, "project", "WHERE book = ? AND project != book", params),
            budget=_budget(conn, book),
        )


def spent_by_book() -> list[tuple[str, str | None, float]]:
    """What each book has cost so far, with its plot variants; next to the book the original its
    calls were recorded with, if it was a translation then."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT book, original, SUM(cost_usd) FROM llm_usage WHERE book IS NOT NULL"
            " GROUP BY book, original"
        )
        return [tuple(row) for row in rows]


def last_call() -> int:
    """The number of the last recorded call, 0 before the first one."""
    with connect() as conn:
        return conn.execute("SELECT COALESCE(MAX(id), 0) FROM llm_usage").fetchone()[0]


def overall_usage(since: datetime | None = None) -> OverallUsage:
    """All calls, or only those from `since` on. created_at is stored as UTC ISO text
    (+00:00), so `since` is normalised to that form before the string comparison."""
    where, params = "", ()
    if since is not None:
        if since.tzinfo is None:
            since = since.replace(tzinfo=UTC)
        where, params = "WHERE created_at >= ?", (since.astimezone(UTC).isoformat(),)
    with connect() as conn:
        return OverallUsage(
            total=_totals(conn, where, params),
            by_action=_grouped(conn, "action", where, params),
            by_model=_grouped(conn, "model", where, params),
            by_project=_grouped(conn, "book", where, params),
        )


# --- Budget --------------------------------------------------------------------------


class Budget(BaseModel):
    limit_usd: float | None
    spent_usd: float
    remaining_usd: float | None
    state: Literal["none", "ok", "warning", "exceeded"]


ProjectUsage.model_rebuild()


def _budget(conn, book: str) -> Budget:
    spent = _totals(conn, "WHERE book = ?", (book,)).cost_usd
    row = conn.execute(
        "SELECT limit_usd FROM project_budgets WHERE project = ?", (book,)
    ).fetchone()
    limit = row["limit_usd"] if row else None
    if limit is None:
        state = "none"
    elif spent >= limit:
        state = "exceeded"
    elif spent >= limit * WARN_RATIO:
        state = "warning"
    else:
        state = "ok"
    return Budget(
        limit_usd=limit,
        spent_usd=spent,
        remaining_usd=None if limit is None else limit - spent,
        state=state,
    )


def get_budget(slug: str) -> Budget:
    with connect() as conn:
        return _budget(conn, _book(slug))


def set_budget(slug: str, limit_usd: float | None) -> Budget:
    """A plot variant shares its original's limit, so setting it there sets it for both."""
    book = _book(slug)
    with connect() as conn:
        if limit_usd is None:
            conn.execute("DELETE FROM project_budgets WHERE project = ?", (book,))
        else:
            conn.execute(
                "INSERT OR REPLACE INTO project_budgets (project, limit_usd, updated_at)"
                " VALUES (?, ?, ?)",
                (book, limit_usd, datetime.now(UTC).isoformat()),
            )
    return get_budget(slug)


def check_budget(ctx: UsageContext | None = None) -> None:
    """Block a new Claude call if the project's budget is used up and the author has not
    confirmed it for this request (header X-BookForge-Budget-Confirmed)."""
    ctx = ctx or current()
    if not ctx.project or ctx.budget_confirmed:
        return
    budget = get_budget(ctx.project)
    if budget.state == "exceeded":
        raise AppError(
            409,
            "costs.budget_exceeded",
            spent=round(budget.spent_usd, 2),
            limit=round(budget.limit_usd or 0, 2),
        )
