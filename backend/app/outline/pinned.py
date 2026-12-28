"""Chapters that stay when the outline is generated again: pinned by the author, already approved,
or shared with the original of a variant. Claude plans around them and writes only the others."""

from app.chapters import store as chapters
from app.errors import conflict
from app.outline import store
from app.outline.models import Outline, OutlineEntry, OutlineEntryInput
from app.outline.sections import entry_text, section
from app.projects.models import Project
from app.variants import guards as variants

Held = dict[int, OutlineEntry]


def fixed_numbers(slug: str) -> set[int]:
    """The chapters that stay without being pinned."""
    approved = {c.number for c in chapters.list_chapters(slug) if c.status == "approved"}
    return approved | set(range(1, variants.first_open(slug)))


def with_fixed(slug: str, outline: Outline) -> Outline:
    fixed = fixed_numbers(slug)
    return outline.model_copy(
        update={"fixed": [e.number for e in outline.entries if e.number in fixed]}
    )


def held(slug: str, outline: Outline) -> Held:
    fixed = fixed_numbers(slug)
    return {e.number: e for e in outline.entries if e.pinned or e.number in fixed}


def check(kept: Held, outline: Outline, target: int | None, project: Project) -> None:
    """Refuses, before Claude is paid, what cannot give a new outline."""
    if not kept:
        return
    if target and max(kept) > target:
        raise conflict("outline.pinned_beyond_target", number=max(kept), target=target)
    if target is None and not any(e.pinned for e in kept.values()):
        return  # Everything planned is approved: Claude may continue the outline
    wanted = target or max(len(outline.entries), project.length.chapters_min or 0)
    if wanted <= len(kept):
        raise conflict("outline.nothing_to_plan")


def check_unchanged(slug: str, before: Outline) -> None:
    """Claude takes minutes: what the author saved or pinned meanwhile must not be overwritten."""
    now = store.get_outline(slug)
    pins = any(e.pinned for e in [*before.entries, *now.entries])
    if pins and now.entries != before.entries:
        raise conflict("outline.changed")


def outline_sections(kept: Held, outline: Outline, t: dict) -> list[str]:
    """The current outline for the prompt: what is fixed and what may change."""

    def text(entries: list[OutlineEntry]) -> str:
        blocks = []
        for e in entries:
            title = f"### {e.number}. {e.title}".rstrip(". ")
            if e.number in kept and e.target_words:
                title += f" ({t['pinned_words'].format(n=e.target_words)})"
            blocks.append(f"{title}\n\n{entry_text(e, t)}")
        return "\n\n".join(blocks)

    others = [e for e in outline.entries if e.number not in kept]
    parts = [section(t["pinned"], text(list(kept.values())))] if kept else []
    if others:
        parts.append(section(t["current_outline"], text(others)))
    return parts


def merge(kept: Held, new: list[tuple[int, OutlineEntryInput]]) -> list[OutlineEntryInput]:
    """The kept entries at their number, the new ones (with the number Claude gave them) in the
    places between and after them. The numbers must fit these places: threads and setups refer to
    them, and a chapter written to follow a kept one must not end up before it."""
    if not kept:
        return [entry for _, entry in new]
    # An answer for a kept chapter is ignored
    new = [(number, entry) for number, entry in new if number not in kept]
    if not new:
        raise conflict("outline.empty")
    total = len(kept) + len(new)
    if any(number for number, _ in new):  # Without any number their order counts
        new.sort(key=lambda item: item[0])
        fits = [number for number, _ in new] == [n for n in range(1, total + 1) if n not in kept]
    else:
        fits = max(kept) <= total
    if not fits:
        raise conflict("outline.incomplete")
    rest = iter(entry for _, entry in new)
    return [
        OutlineEntryInput(**kept[n].model_dump()) if n in kept else next(rest)
        for n in range(1, total + 1)
    ]
