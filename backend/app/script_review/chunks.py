"""Long scripts are analysed in parts: split the files, summarise earlier parts, merge results.

A script under the budget stays one part, so the single analysis call is unchanged.
"""

from app.script_review.models import Contradiction, ExtractedEntity, ScriptExtraction

# About 50k input tokens at roughly 4 characters per token. Leaves room for the Story Bible
# in the context window and keeps the extraction of one part well under the output limit.
CHUNK_CHARS = 200_000

Files = list[tuple[str, str]]
Result = tuple[ScriptExtraction, list[Contradiction]]


def _size(name: str, content: str) -> int:
    return len(name) + len(content) + 8  # "### name\n\n" plus the separator


def _pieces(content: str, budget: int) -> list[str]:
    """Paragraph-aligned pieces of one file; a single overlong paragraph is cut hard."""
    pieces: list[str] = []
    current = ""
    for paragraph in content.split("\n\n"):
        while len(paragraph) > budget:
            if current:
                pieces.append(current)
                current = ""
            pieces.append(paragraph[:budget])
            paragraph = paragraph[budget:]
        if current and len(current) + 2 + len(paragraph) > budget:
            pieces.append(current)
            current = paragraph
        else:
            current = f"{current}\n\n{paragraph}" if current else paragraph
    if current.strip():
        pieces.append(current)
    return pieces


def split(files: Files, budget: int | None = None) -> list[Files]:
    """Parts at file and paragraph boundaries, each under the budget (in characters).

    Pieces of one file keep its name, so quoted passages still point to the right file.
    """
    budget = budget or CHUNK_CHARS
    if sum(_size(n, c) for n, c in files) <= budget:
        return [files]
    parts: list[Files] = []
    current: Files = []
    used = 0
    for name, content in files:
        for piece in _pieces(content, max(budget - _size(name, ""), 1)):
            size = _size(name, piece)
            if current and used + size > budget:
                parts.append(current)
                current, used = [], 0
            current.append((name, piece))
            used += size
    if current:
        parts.append(current)
    return parts


def digest(results: list[Result], labels: dict[str, str], also: str) -> str:
    """Compact summary of the parts analysed so far, so the next part can spot contradictions
    against them: entities with their stated traits, timeline, world rules, reported topics."""
    extraction, contradictions = merge(results)
    sections = []
    entities = []
    for e in extraction.entities:
        line = f"- {e.name}" + (f" ({also} {', '.join(e.aliases)})" if e.aliases else "")
        if e.attributes:
            line += ": " + "; ".join(f"{k}: {v}" for k, v in e.attributes.items())
        entities.append(line)
    for key, lines in (
        ("entities", entities),
        ("timeline", [f"- {s}" for s in extraction.timeline]),
        ("world_rules", [f"- {s}" for s in extraction.world_rules]),
        ("contradictions", [f"- {c.topic}" for c in contradictions]),
    ):
        if lines:
            sections.append(f"{labels[key]}:\n" + "\n".join(lines))
    return "\n\n".join(sections)


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for item in items:
        if item.casefold() not in seen:
            seen.add(item.casefold())
            out.append(item)
    return out


def _keys(entity: ExtractedEntity) -> set[str]:
    return {n.casefold() for n in (entity.name, *entity.aliases)}


def _merge_entity(target: ExtractedEntity, other: ExtractedEntity) -> None:
    target.aliases = [
        a
        for a in _unique([*target.aliases, other.name, *other.aliases])
        if a.casefold() != target.name.casefold()
    ]
    known = {k.casefold() for k in target.attributes}
    for key, value in other.attributes.items():
        if key.casefold() not in known:
            target.attributes[key] = value
            known.add(key.casefold())
    if other.description and other.description not in target.description:
        target.description = " ".join(filter(None, [target.description, other.description]))


def merge(results: list[Result]) -> Result:
    """One extraction from the parts' results, in script order."""
    entities: list[ExtractedEntity] = []
    contradictions: list[Contradiction] = []
    topics: set[str] = set()
    for extraction, found in results:
        for entity in extraction.entities:
            match = next((e for e in entities if _keys(e) & _keys(entity)), None)
            if match is None:
                entities.append(entity.model_copy(deep=True))
            else:
                _merge_entity(match, entity)
        for item in found:
            if item.topic.casefold() not in topics:
                topics.add(item.topic.casefold())
                contradictions.append(item)
    parts = [extraction for extraction, _ in results]
    extraction = ScriptExtraction(
        summary=" ".join(p.summary for p in parts if p.summary),
        entities=entities,
        plot_points=[s for p in parts for s in p.plot_points],
        timeline=[s for p in parts for s in p.timeline],
        world_rules=_unique([s for p in parts for s in p.world_rules]),
        open_questions=_unique([s for p in parts for s in p.open_questions]),
    )
    return extraction, contradictions
