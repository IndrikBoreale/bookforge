"""Who wrote what: splits a chapter's version history into Claude's and the author's changes.

Full drafts (generated, regenerated, translated) and passage rewrites are written by
Claude, edited versions by the author. Learning (M7) and the fine-tuning dataset (M8)
must only learn from the author's changes, never from Claude's own passage rewrites.
"""

from app.chapters import store

# Claude wrote the whole chapter text: the history before this version no longer matters
FULL_AI_KINDS = {"generated", "regenerated", "translated"}
# Claude rewrote one passage, or a book-wide replace changed words mechanically; the rest
# of the text stays the author's
PASSAGE_KINDS = {"passage", "autopilot", "fix", "replace"}
AI_KINDS = FULL_AI_KINDS | PASSAGE_KINDS


def author_segments(slug: str, number: int) -> list[tuple[str, str]]:
    """(Claude's text, the author's text) pairs since the last full draft.

    Every passage rewrite closes the current segment and opens a new one, so the changes
    Claude made in the passage rewrite never appear as the author's corrections, while the
    author's edits before and after it still do.
    """
    versions = list(reversed(store.list_versions(slug, number)))  # oldest first
    start = next(
        (i for i in range(len(versions) - 1, -1, -1) if versions[i].kind in FULL_AI_KINDS), None
    )
    if start is None:
        return []

    def text(i: int) -> str:
        return store.get_version(slug, number, versions[i].version).content

    segments: list[tuple[str, str]] = []
    base = text(start)
    end = base
    for i in range(start + 1, len(versions)):
        if versions[i].kind in PASSAGE_KINDS:
            if end != base:
                segments.append((base, end))
            base = end = text(i)
        else:
            end = text(i)
    if end != base:
        segments.append((base, end))
    return segments
