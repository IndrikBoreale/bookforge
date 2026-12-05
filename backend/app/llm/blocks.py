"""System prompt as cache blocks (used by llm/client.py)."""

from typing import Any

# A system prompt is one text or a list of cache blocks, stable ones first
# (generation/context.py system_blocks).
System = str | list[str]
# The API allows four cache markers per request; the user prefix of client._content takes one.
MAX_SYSTEM_MARKERS = 2
MARKER = {"type": "ephemeral"}


def system_text(system: System) -> str:
    """The system prompt as one text (tests, fakes, estimates)."""
    return system if isinstance(system, str) else "\n\n".join(system)


def cached_blocks(system: System) -> list[dict[str, Any]]:
    """One text block per entry, each with a cache marker: a change in a later block (the
    Bible) leaves the earlier ones (script, style) readable from the cache. Entries past
    MAX_SYSTEM_MARKERS join the last block."""
    blocks = [system] if isinstance(system, str) else [b for b in system if b]
    if len(blocks) > MAX_SYSTEM_MARKERS:
        keep = MAX_SYSTEM_MARKERS - 1
        blocks = [*blocks[:keep], "\n\n".join(blocks[keep:])]
    return [{"type": "text", "text": b, "cache_control": MARKER} for b in blocks]
