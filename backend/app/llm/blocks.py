"""System prompt as cache blocks (used by llm/client.py)."""

from typing import Any

# A system prompt is one text or a list of cache blocks, stable ones first
# (generation/context.py system_blocks).
System = str | list[str]
# The API allows four cache markers per request. With a user prefix, split_changing
# moves the second block behind it, so prefix and changing block take the other two.
MAX_SYSTEM_MARKERS = 2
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
