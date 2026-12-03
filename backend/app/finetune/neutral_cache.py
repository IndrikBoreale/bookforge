"""M22: neutral versions cached per passage, so a passage is never neutralized twice.

Also picks the passages for training when there are more than the cap: passages without
a cached neutral version ("new") first, then a seeded sample of the cached ones."""

import hashlib
import random
from collections.abc import Iterable
from datetime import UTC, datetime

from app.db import connect

SAMPLE_SEED = 42


def key(language: str, genre: str, passage: str) -> str:
    return hashlib.sha1(f"{language}\0{genre}\0{passage}".encode()).hexdigest()


def lookup(language: str, genre: str, passages: Iterable[str]) -> dict[str, str]:
    """Cached neutral versions of the given passages, by passage text."""
    by_key = {key(language, genre, p): p for p in passages}
    if not by_key:
        return {}
    found: dict[str, str] = {}
    keys = list(by_key)
    with connect() as conn:
        # Stay below SQLite's limit for host parameters
        for start in range(0, len(keys), 500):
            chunk = keys[start : start + 500]
            marks = ",".join("?" * len(chunk))
            rows = conn.execute(
                f"SELECT key, neutral FROM neutral_cache WHERE key IN ({marks})", chunk
            ).fetchall()
            found.update({by_key[r["key"]]: r["neutral"] for r in rows})
    return found


def store(language: str, genre: str, pairs: Iterable[tuple[str, str]]) -> None:
    """Save (passage, neutral) pairs; an existing entry is kept."""
    now = datetime.now(UTC).isoformat()
    rows = [(key(language, genre, p), language, genre, n, now) for p, n in pairs if n.strip()]
    if not rows:
        return
    with connect() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO neutral_cache (key, language, genre, neutral, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            rows,
        )


def uncached(language: str, genre: str, passages: list[str]) -> list[str]:
    cached = lookup(language, genre, passages)
    return [p for p in passages if p not in cached]


def cap(language: str, genre: str, passages: list[str], limit: int) -> list[str]:
    """At most `limit` passages: all uncached ones first (up to the limit), the rest a
    seeded sample of cached ones. The result keeps the original order."""
    if len(passages) <= limit:
        return passages
    cached = lookup(language, genre, passages)
    new = [i for i, p in enumerate(passages) if p not in cached][:limit]
    old = [i for i, p in enumerate(passages) if p in cached]
    sample = random.Random(SAMPLE_SEED).sample(old, min(len(old), limit - len(new)))
    return [passages[i] for i in sorted(new + sample)]
