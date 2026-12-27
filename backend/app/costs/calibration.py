"""Characters per token, measured from the recorded calls (M32).

`llm_usage.prompt_chars` is the length of the system blocks, the cached prefix and the prompt;
input, cache-read and cache-write tokens are what Claude counted for the same call. Only plain
text calls with a long prompt count: the answer schema of a structured call is billed as input
but is not part of `prompt_chars`.
"""

import re
from statistics import median

from pydantic import BaseModel

from app.db import connect

# Until enough calls are recorded
DEFAULT = 3.5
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
# Claude 4.7 and later count the same text as about 30 % more tokens than these
_OLDER = re.compile(r"claude-(3.*|(opus|sonnet|haiku)-4(-[0-6])?(-\d{8})?)")


class Calibration(BaseModel):
    chars_per_token: float = DEFAULT
    calls: int = 0  # Calls it rests on, or those there are while it is the standard value
    measured: bool = False

    @property
    def value(self) -> float:
        return self.chars_per_token


def older_tokenizer(model: str) -> bool:
    return bool(_OLDER.fullmatch(model))


def chars_per_token(model: str | None = None, project: str | None = None) -> Calibration:
    """For the tokenizer of `model` (none: the current one), from the project's own calls if
    there are enough of them, so its language counts, else from those of all projects."""
    marks = ", ".join("?" for _ in TEXT_PROFILES)
    with connect() as conn:
        rows = conn.execute(
            "SELECT project, model, prompt_chars,"
            " input_tokens + cache_read_tokens + cache_write_tokens AS tokens FROM llm_usage"
            f" WHERE profile IN ({marks}) AND prompt_chars >= ?"
            " AND input_tokens + cache_read_tokens + cache_write_tokens > 0"
            " ORDER BY created_at DESC LIMIT ?",
            (*TEXT_PROFILES, MIN_CHARS, SAMPLE),
        ).fetchall()
    older = older_tokenizer(model or "")
    rows = [r for r in rows if older_tokenizer(r["model"]) == older]
    own = [r for r in rows if project and r["project"] == project]
    found = own if len(own) >= MIN_CALLS else rows
    if len(found) < MIN_CALLS:
        return Calibration(calls=len(found))
    ratio = median(r["prompt_chars"] / r["tokens"] for r in found)
    low, high = BOUNDS
    return Calibration(
        chars_per_token=round(min(max(ratio, low), high), 2), calls=len(found), measured=True
    )
