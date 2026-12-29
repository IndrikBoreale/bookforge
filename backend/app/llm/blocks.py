"""System prompt as cache blocks (used by llm/client.py)."""

import re
from typing import Any

# A system prompt is one text or a list of cache blocks, stable ones first
# (generation/context.py system_blocks).
System = str | list[str]
# The API allows four cache markers per request. With a user prefix, split_changing
# moves the blocks after the first behind it, so prefix and changing block take two more.
# Without one, a feature's own instructions after the Bible would keep a marker of their own
# instead of joining its block, so the Bible block stays readable for other calls.
MAX_SYSTEM_MARKERS = 3
MARKER = {"type": "ephemeral"}
# The stable book block (role, style, script) stays cached for an hour: authors read between
# drafts, so a 5-minute entry would expire and the script be written again. A 1-hour write
# costs 2x input instead of 1.25x, so only the book prompt gets it; one-off calls keep 5 min.
# The API requires 1-hour markers before 5-minute ones (changing block, user prefix).
MARKER_1H = {"type": "ephemeral", "ttl": "1h"}


def system_text(system: System) -> str:
    """The system prompt as one text (tests, fakes, estimates)."""
    return system if isinstance(system, str) else "\n\n".join(system)


def cached_blocks(system: System) -> list[dict[str, Any]]:
    """One text block per entry, each with a cache marker: a change in a later block (the
    Bible) leaves the earlier ones (script, style) readable from the cache. Entries past
    MAX_SYSTEM_MARKERS join the last block. In a list (the book prompt), the first, stable
    block gets the 1-hour marker (MARKER_1H)."""
    long_first = not isinstance(system, str) and bool(system) and bool(system[0])
    blocks = [system] if isinstance(system, str) else [b for b in system if b]
    if len(blocks) > MAX_SYSTEM_MARKERS:
        keep = MAX_SYSTEM_MARKERS - 1
        blocks = [*blocks[:keep], "\n\n".join(blocks[keep:])]
    return [
        {"type": "text", "text": b, "cache_control": MARKER_1H if i == 0 and long_first else MARKER}
        for i, b in enumerate(blocks)
    ]


def split_changing(system: System, prefix: str | None) -> tuple[System, str]:
    """With a cached prefix, the system blocks after the first (learned rules, Bible) move
    behind it. The cache is read in order system, then messages, so a Bible change after a
    draft (entity extraction) would otherwise invalidate the cached chapter context too."""
    if not prefix or isinstance(system, str):
        return system, ""
    blocks = [b for b in system if b]
    if len(blocks) < 2:
        return system, ""
    return blocks[:1], "\n\n".join(blocks[1:])


# Shortest prefix (tokens) the API caches; a marker on a shorter prefix is ignored. Models
# not listed (the current ones) cache from 512 tokens.
MIN_CACHE_TOKENS = {
    "claude-opus-4-5": 4096,
    "claude-opus-4-6": 4096,
    "claude-haiku-4-5": 4096,
    "claude-opus-4-7": 2048,
    "claude-haiku-3-5": 2048,
    "claude-opus-4-8": 1024,
    "claude-sonnet-5": 1024,
    "claude-sonnet-4-6": 1024,
    "claude-sonnet-4-5": 1024,
    "claude-opus-4-1": 1024,
    "claude-opus-4": 1024,
    "claude-sonnet-4": 1024,
}
DEFAULT_MIN_CACHE_TOKENS = 512


def min_cache_tokens(model: str) -> int:
    base = re.sub(r"-\d{8}$", "", model)
    return MIN_CACHE_TOKENS.get(base, DEFAULT_MIN_CACHE_TOKENS)


def _blocks(params: dict[str, Any]) -> list[dict[str, Any]]:
    """The request's text blocks in the order the cache reads them: system, then messages."""
    system = params.get("system")
    blocks = [b for b in system if isinstance(b, dict)] if isinstance(system, list) else []
    for message in params.get("messages", []):
        content = message.get("content")
        if isinstance(content, list):
            blocks += [b for b in content if isinstance(b, dict)]
    return blocks


def short_markers(params: dict[str, Any]) -> list[dict[str, Any]]:
    """Marked blocks whose prefix (everything up to and including them) is shorter than the
    model caches: the marker would only use up one of the four."""
    # Here, as the costs package needs this one
    from app.costs import calibration, tracker

    minimum = min_cache_tokens(params["model"])
    fewest, most = calibration.BOUNDS
    chars, marked = 0, []
    for block in _blocks(params):
        chars += len(block.get("text", ""))
        if "cache_control" in block and chars / most < minimum:
            marked.append((chars, block))
    ratio = fewest
    # The measured value takes a read of the database, so only for a length it decides about
    if any(chars / fewest >= minimum for chars, _block in marked):
        project = tracker.current().project
        ratio = calibration.chars_per_token(params["model"], project).chars_per_token
    return [block for chars, block in marked if chars / ratio < minimum]


def drop_short_markers(params: dict[str, Any]) -> dict[str, Any]:
    for block in short_markers(params):
        del block["cache_control"]
    return params
