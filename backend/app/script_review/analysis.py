"""The analysis call: prompt, the Claude call and parsing its answer into the stored models.

A long script is analysed part by part (see chunks.py)."""

import uuid

from app.generation.prompts import T
from app.llm.typed import complete_model
from app.prompts import load_prompts
from app.script_review import chunks
from app.script_review.models import (
    Contradiction,
    Decision,
    ExtractedEntity,
    ScriptExtraction,
    ScriptPassage,
)
from app.script_review.schema import _Analysis, _Attribute

R = load_prompts("script_review")


def _script(files: list[tuple[str, str]]) -> str:
    return "\n\n".join(f"### {name}\n\n{content.strip()}" for name, content in files)


def _context(slug: str, lang: str, decisions: list[Decision]) -> list[str]:
    """Story Bible and the author's decisions: stable across the parts of a long script."""
    from app.generation.context import bible_text

    t = T[lang]
    parts = [f"## {t['bible']}\n\n{bible_text(slug, lang)}"]
    if decisions:
        lines = "\n".join(f"- {d.topic}: {d.resolution}" for d in decisions)
        parts.append(f"## {t['script_decisions']}\n\n{lines}")
    return parts


def _prompt(slug: str, lang: str, files: list[tuple[str, str]], decisions: list[Decision]) -> str:
    t = T[lang]
    parts = [f"## {t['script']}\n\n{_script(files)}", *_context(slug, lang, decisions)]
    parts.append(R[lang]["task"])
    return "\n\n".join(parts)


def _clean(items: list[str]) -> list[str]:
    return [s.strip() for s in items if s.strip()]


def _attributes(items: list[_Attribute]) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in items:
        key = " ".join(item.key.split())[:60]
        value = " ".join(item.value.split())
        if key and value and key.casefold() not in {k.casefold() for k in result}:
            result[key] = value
    return result


def _parse(raw: _Analysis, file_names: set[str]) -> tuple[ScriptExtraction, list[Contradiction]]:
    entities = []
    seen: set[str] = set()
    for item in raw.entities:
        entity = ExtractedEntity(
            type=item.type,
            name=" ".join(item.name.split()),
            aliases=_clean(item.aliases),
            description=item.description.strip(),
            attributes=_attributes(item.attributes),
        )
        if entity.name and entity.name.casefold() not in seen:
            seen.add(entity.name.casefold())
            entities.append(entity)
    extraction = ScriptExtraction(
        summary=raw.summary.strip(),
        entities=entities,
        plot_points=_clean(raw.plot_points),
        timeline=_clean(raw.timeline),
        world_rules=_clean(raw.world_rules),
        open_questions=_clean(raw.open_questions),
    )
    contradictions = []
    for item in raw.contradictions:
        topic = item.topic.strip()
        if not topic:
            continue
        passages = [
            ScriptPassage(file=p.file if p.file in file_names else "", quote=p.quote.strip())
            for p in item.passages
            if p.quote.strip()
        ]
        contradictions.append(
            Contradiction(
                id=uuid.uuid4().hex[:12],
                topic=topic,
                explanation=item.explanation.strip(),
                passages=passages,
                options=_clean(item.options),
            )
        )
    return extraction, contradictions


def _call(lang: str, prompt: str, file_names: set[str], prefix: str | None = None):
    raw = complete_model(
        _Analysis,
        profile="script_review",
        system=R[lang]["system"],
        prompt=prompt,
        max_tokens=32000,
        prefix=prefix,
    )
    return _parse(raw, file_names)


def run_analysis(
    slug: str, lang: str, files: list[tuple[str, str]], decisions: list[Decision]
) -> tuple[ScriptExtraction, list[Contradiction]]:
    """One call for a normal script; a long one is analysed part by part (see chunks.py).
    Every part gets the same system prompt and cached Bible prefix plus a digest of the
    parts before it, so contradictions across parts are still found."""
    file_names = {name for name, _ in files}
    parts = chunks.split(files)
    if len(parts) == 1:
        return _call(lang, _prompt(slug, lang, files, decisions), file_names)
    t = T[lang]
    prefix = "\n\n".join(_context(slug, lang, decisions))
    results: list[tuple[ScriptExtraction, list[Contradiction]]] = []
    for number, part in enumerate(parts, 1):
        heading = R[lang]["part"].format(number=number, total=len(parts))
        sections = [f"## {t['script']} ({heading})\n\n{_script(part)}"]
        if results:
            labels = R[lang]["digest"]
            summary = chunks.digest(results, labels, t["aliases"])
            sections.append(f"## {labels['title']}\n\n{summary}")
        sections += [R[lang]["task"], R[lang]["part_task"]]
        results.append(_call(lang, "\n\n".join(sections), file_names, prefix=prefix))
    return chunks.merge(results)
