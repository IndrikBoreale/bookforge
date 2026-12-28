"""Characters per token, measured from the recorded calls (M32).

`llm_usage.prompt_chars` is the length of the system blocks, the cached prefix and the prompt;
input, cache-read and cache-write tokens are what Claude counted for the same call. Only plain
text calls with a long prompt count: the answer schema of a structured call is billed as input
but is not part of `prompt_chars`.
"""

import re
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from contextvars import ContextVar
from statistics import median

from pydantic import BaseModel

from app.config import get_settings
from app.db import connect
from app.errors import AppError
from app.projects import store as projects

# Until enough calls are recorded, by book language. German: measured on 2026-12-27 with 16
# prompts on Claude Opus 5.5 (1.97 to 2.05); English is not measured yet. The models before
# Claude 4.7 count about 30 % fewer tokens (docs, "Token counting"), so their value is higher.
DEFAULT = {"de": 2.0, "en": 2.5}
DEFAULT_OLDER = 3.5
# Values outside are a mistake in the data, not a language
BOUNDS = (1.8, 4.5)
MIN_CALLS = 10
MIN_CHARS = 5000  # Below this the few tokens of the request itself weigh too much
SAMPLE = 500  # The newest calls
# Writing calls: long prompts, answered as text without a schema
TEXT_PROFILES = (
    "draft",
    "autopilot_draft",
    "passage_variant",
    "autopilot_passage",
    "rewrite_passage",
)
_OLDER = re.compile(r"claude-(3.*|(opus|sonnet|haiku)-4(-[0-6])?(-\d{8})?)")


class Calibration(BaseModel):
    chars_per_token: float
    calls: int = 0  # Calls it rests on, or those there are while it is the standard value
    measured: bool = False


# Values already read within `once`
_cache: ContextVar[dict | None] = ContextVar("bookforge_calibration", default=None)


@contextmanager
def once() -> Iterator[None]:
    """Read each value once within, e.g. for one estimate that counts many texts."""
    if _cache.get() is not None:
        yield
        return
    token = _cache.set({})
    try:
        yield
    finally:
        _cache.reset(token)


def _rows(older: bool, project: str | None) -> list:
    marks = ", ".join("?" for _ in TEXT_PROFILES)
    own, params = ("AND project = ?", (project,)) if project else ("", ())
    with connect() as conn:
        rows = conn.execute(
            "SELECT model, prompt_chars,"
            " input_tokens + cache_read_tokens + cache_write_tokens AS tokens FROM llm_usage"
            f" WHERE profile IN ({marks}) AND prompt_chars >= ? {own}"
            " AND input_tokens + cache_read_tokens + cache_write_tokens > 0"
            " ORDER BY created_at DESC LIMIT ?",
            (*TEXT_PROFILES, MIN_CHARS, *params, SAMPLE),
        ).fetchall()
    return [r for r in rows if bool(_OLDER.fullmatch(r["model"])) == older]


def _start(older: bool, slug: str | None) -> float:
    if older:
        return DEFAULT_OLDER
    language = get_settings().default_book_language
    with suppress(AppError):  # No project, or one that is gone
        language = projects.get_project(slug).language if slug else language
    return DEFAULT.get(language, min(DEFAULT.values()))


def _measure(older: bool, project: str | None) -> Calibration:
    rows = _rows(older, project) if project else []
    if len(rows) < MIN_CALLS:
        rows = _rows(older, None)
    if len(rows) < MIN_CALLS:
        return Calibration(chars_per_token=_start(older, project), calls=len(rows))
    ratio = median(r["prompt_chars"] / r["tokens"] for r in rows)
    low, high = BOUNDS
    return Calibration(
        chars_per_token=round(min(max(ratio, low), high), 2), calls=len(rows), measured=True
    )


def chars_per_token(model: str | None = None, project: str | None = None) -> Calibration:
    """For the tokenizer of `model` (none: the current one), from the project's own calls if
    there are enough of them, so its language counts, else from those of all projects."""
    older = bool(_OLDER.fullmatch(model or ""))
    cache = _cache.get()
    if cache is None:
        return _measure(older, project)
    if (older, project) not in cache:
        cache[older, project] = _measure(older, project)
    return cache[older, project]
