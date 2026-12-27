"""What the recorded calls say (M32): usage per call profile and unusually expensive calls."""

from datetime import UTC, datetime, timedelta
from statistics import median

from pydantic import BaseModel

from app.costs.tracker import SUMS, UsageRow
from app.db import connect

# A note needs a function that ran this often, to know what is usual
MIN_CALLS = 8
# ... a call that is this many times the usual one, and also far from the usual spread
FACTOR = 3.0
SPREADS = 4.0
# ... and dearer by at least this, so cents never make a note
MIN_EXTRA_USD = 0.25
RECENT = timedelta(days=30)
MAX_NOTES = 3


class ProfileUsage(UsageRow):
    """`key` is the call profile, empty for calls from before it was recorded."""

    duration_ms: int | None = None  # The usual (median) one; batch calls have none of their own


class UnusualCall(BaseModel):
    profile: str
    chapter: int | None
    cost_usd: float
    usual_usd: float
    created_at: datetime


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


def _threshold(costs: list[float]) -> tuple[float, float]:
    """The usual cost and what is unusual above it. Median and median deviation, so the outliers
    looked for hardly move them."""
    usual = median(costs)
    spread = 1.4826 * median(abs(c - usual) for c in costs)
    return usual, max(usual * FACTOR, usual + SPREADS * spread, usual + MIN_EXTRA_USD)


def unusual_calls(where: str, params: tuple) -> list[UnusualCall]:
    """The dearest recent calls that are far above this project's usual ones of the same
    function; batch calls (half price) are compared among themselves."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT profile, batch, chapter, cost_usd, created_at FROM llm_usage"
            f" {where} {'AND' if where else 'WHERE'} profile IS NOT NULL",
            params,
        ).fetchall()
    groups: dict[tuple[str, int], list] = {}
    for row in rows:
        groups.setdefault((row["profile"], row["batch"]), []).append(row)
    since = (datetime.now(UTC) - RECENT).isoformat()
    found = []
    for group in groups.values():
        if len(group) < MIN_CALLS:
            continue
        usual, limit = _threshold([r["cost_usd"] for r in group])
        found += [
            UnusualCall(
                profile=r["profile"],
                chapter=r["chapter"],
                cost_usd=r["cost_usd"],
                usual_usd=usual,
                created_at=r["created_at"],
            )
            for r in group
            if r["cost_usd"] > limit and r["created_at"] >= since
        ]
    return sorted(found, key=lambda c: c.cost_usd, reverse=True)[:MAX_NOTES]
