"""Records every Claude call with tokens, cost and purpose; per-project budgets.

What a call was for (project, chapter, action) comes from a context variable. The
UsageMiddleware sets it per HTTP request from the URL, so feature code does not need to pass
it through; code can refine it with usage_context(action=...).
"""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel

from app.costs import pricing
from app.db import connect
from app.errors import AppError

# Share of the budget from which the UI shows a warning.
WARN_RATIO = 0.8
CONFIRM_HEADER = "x-bookforge-budget-confirmed"


# --- Context -------------------------------------------------------------------------


@dataclass(frozen=True)
class UsageContext:
    project: str | None = None
    chapter: int | None = None
    action: str = "other"
    budget_confirmed: bool = False


_ctx: ContextVar[UsageContext] = ContextVar("bookforge_usage", default=UsageContext())  # noqa: B039


def current() -> UsageContext:
    return _ctx.get()


@contextmanager
def usage_context(ctx: UsageContext | None = None, **changes: Any) -> Iterator[UsageContext]:
    """Set the context (or change single fields of the current one) for a block."""
    new = replace(ctx or _ctx.get(), **changes)
    token = _ctx.set(new)
    try:
        yield new
    finally:
        _ctx.reset(token)


# URL segment -> action. Unknown routes use their last non-numeric segment. A generic last
# segment (GENERIC) says nothing by itself: it is looked up as "<previous>/<last>", and an
# unknown pair is booked to the previous segment (e.g. beta-readers/run -> beta_readers).
ACTIONS = {
    "beats": "beats",
    "draft": "draft",
    "extract-entities": "entities",
    "approve": "approval",
    "retranslate": "retranslation",
    "glossary": "glossary",
    "translation/start": "translation",
    "translation/job": "translation",
    "autofix/job": "autofix_propose",
    "craft/review": "craft",
    "marketing/generate": "marketing",
    "review": "review",
    "guideline": "style",
    "neutralize": "style_model",
}
GENERIC = {"start", "job", "run", "status", "cancel"}

_PROJECT_PATH = re.compile(r"^/api/projects/(?P<slug>[^/]+)(?P<rest>/.*)?$")
_CHAPTER = re.compile(r"/chapters/(\d+)(?:/|$)")


def context_for_path(path: str) -> UsageContext:
    project = None
    chapter = None
    rest = path
    match = _PROJECT_PATH.match(path)
    if match:
        project = match["slug"]
        rest = match["rest"] or ""
        chapter_match = _CHAPTER.search(rest)
        if chapter_match:
            chapter = int(chapter_match[1])
    segments = [s for s in rest.split("/") if s and not s.isdigit()]
    action = "other"
    if segments:
        last = segments[-1]
        pair = "/".join(segments[-2:])
        if path.startswith("/api/style-model/"):
            last = "neutralize"
        elif pair in ACTIONS:
            last = ACTIONS[pair]
        elif last in GENERIC and len(segments) > 1:
            last = segments[-2]
        action = ACTIONS.get(last, last.replace("-", "_"))
    return UsageContext(project=project, chapter=chapter, action=action)


class UsageMiddleware:
    """Pure ASGI middleware, so the context reaches threadpool endpoints, streaming
    responses and background tasks."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        ctx = context_for_path(scope.get("path", ""))
        headers = dict(scope.get("headers") or [])
        confirmed = headers.get(CONFIRM_HEADER.encode(), b"").decode() in ("1", "true")
        token = _ctx.set(replace(ctx, budget_confirmed=confirmed))
        try:
            await self.app(scope, receive, send)
        finally:
            _ctx.reset(token)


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


def record(
    model: str,
    usage: Any,
    *,
    batch: bool = False,
    chapter: int | None = None,
    ctx: UsageContext | None = None,
) -> float:
    """Store one call. Returns its cost in USD. The table keeps the total of cache writes;
    the 1-hour part only changes the cost, which is computed here."""
    ctx = ctx or current()
    tokens = usage_dict(usage)
    cost = pricing.cost_usd(model, batch=batch, **tokens)
    with connect() as conn:
        conn.execute(
            "INSERT INTO llm_usage (project, chapter, action, model, batch, input_tokens,"
            " output_tokens, cache_read_tokens, cache_write_tokens, cost_usd, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                ctx.project,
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


def project_usage(slug: str) -> ProjectUsage:
    where, params = "WHERE project = ?", (slug,)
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
            budget=_budget(conn, slug, total.cost_usd),
        )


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
            by_project=_grouped(conn, "project", where, params),
        )


# --- Budget --------------------------------------------------------------------------


class Budget(BaseModel):
    limit_usd: float | None
    spent_usd: float
    remaining_usd: float | None
    state: Literal["none", "ok", "warning", "exceeded"]


ProjectUsage.model_rebuild()


def _budget(conn, slug: str, spent: float) -> Budget:
    row = conn.execute(
        "SELECT limit_usd FROM project_budgets WHERE project = ?", (slug,)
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
        spent = _totals(conn, "WHERE project = ?", (slug,)).cost_usd
        return _budget(conn, slug, spent)


def set_budget(slug: str, limit_usd: float | None) -> Budget:
    with connect() as conn:
        if limit_usd is None:
            conn.execute("DELETE FROM project_budgets WHERE project = ?", (slug,))
        else:
            conn.execute(
                "INSERT OR REPLACE INTO project_budgets (project, limit_usd, updated_at)"
                " VALUES (?, ?, ?)",
                (slug, limit_usd, datetime.now(UTC).isoformat()),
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
