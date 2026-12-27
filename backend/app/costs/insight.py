"""What the recorded calls say (M32): usage per call profile and unusually expensive calls."""

from datetime import UTC, datetime, timedelta
from statistics import median

from pydantic import BaseModel

from app.costs import pricing
from app.costs.tracker import SUMS, UsageRow
from app.db import connect

# A note needs a function that ran this often on this model, to know what is usual
MIN_CALLS = 8
# ... a call that is this many times the usual one
FACTOR = 3.0
# ... and dearer by at least this, so cents never make a note
MIN_EXTRA_USD = 0.25
RECENT = timedelta(days=30)
MAX_NOTES = 3


class ProfileUsage(UsageRow):
    """`key` is the call profile, empty for calls from before it was recorded."""

    duration_ms: int | None = None  # The usual (median) one; batch calls have none of their own


class UnusualCall(BaseModel):
    """Both amounts are as compared: without what writing a new cache entry cost extra."""

    profile: str
    chapter: int | None
    cost_usd: float
    usual_usd: float
    created_at: datetime
    variant: str | None = None  # The plot variant it was made in


def by_profile(where: str = "", params: tuple = ()) -> list[ProfileUsage]:
    """`where` as in the reports of the tracker."""
    with connect() as conn:
        rows = conn.execute(
            f"SELECT COALESCE(profile, '') AS key, {SUMS} FROM llm_usage {where}"
            " GROUP BY COALESCE(profile, '') ORDER BY cost_usd DESC",
            params,
        ).fetchall()
        times: dict[str, list[int]] = {}
        for row in conn.execute(
            "SELECT COALESCE(profile, '') AS key, duration_ms, batch, stop_reason"
            f" FROM llm_usage {where}",
            params,
        ):
            whole = not row["batch"] and row["stop_reason"] != "aborted"
            if whole and row["duration_ms"] is not None:
                times.setdefault(row["key"], []).append(row["duration_ms"])
    return [
        ProfileUsage(
            **dict(r), duration_ms=round(median(times[r["key"]])) if r["key"] in times else None
        )
        for r in rows
    ]


def _warm_cost(row, table: pricing.Pricing) -> float:
    """What the call would have cost had its cache entries been there already: the first call
    of a session writes them, which is normal and no reason for a note."""
    price, _known = pricing.price_for(row["model"], table)
    write_1h = row["cache_write_1h_tokens"] or 0
    extra = (row["cache_write_tokens"] - write_1h) * (price.cache_write - price.cache_read)
    extra += write_1h * (price.cache_write_1h - price.cache_read)
    factor = table.batch_discount if row["batch"] else 1
    return max(row["cost_usd"] - extra * factor / 1_000_000, 0)


def unusual_calls(where: str, params: tuple, slug: str) -> list[UnusualCall]:
    """The dearest recent calls of `slug` and its variants that are far above the usual ones of
    the same function and model (over all recorded calls; batch calls, at half price, are
    compared among themselves)."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT project, profile, model, batch, chapter, cost_usd, cache_write_tokens,"
            " cache_write_1h_tokens, created_at FROM llm_usage"
            f" {where} {'AND' if where else 'WHERE'} profile IS NOT NULL",
            params,
        ).fetchall()
    table = pricing.get_pricing()
    groups: dict[tuple[str, int, str], list] = {}
    for row in rows:
        key = row["profile"], row["batch"], row["model"]
        groups.setdefault(key, []).append((_warm_cost(row, table), row))
    since = (datetime.now(UTC) - RECENT).isoformat()
    found = []
    for group in groups.values():
        if len(group) < MIN_CALLS:
            continue
        warm = median(cost for cost, _row in group)
        limit = max(warm * FACTOR, warm + MIN_EXTRA_USD)
        found += [
            UnusualCall(
                profile=r["profile"],
                chapter=r["chapter"],
                cost_usd=cost,
                usual_usd=warm,
                created_at=r["created_at"],
                variant=r["project"] if r["project"] != slug else None,
            )
            for cost, r in group
            if cost > limit and r["created_at"] >= since
        ]
    return sorted(found, key=lambda c: c.cost_usd, reverse=True)[:MAX_NOTES]
