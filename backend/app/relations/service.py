"""Relationship graph and places (feature 5): the overview, and Claude's proposals.

A chapter's relationships are part of the approval's shared call (generation/approval.py), so
they cost no call of their own. For a book that is already written, `suggest` reads the
chapter summaries in one call when the author asks for it. Both only propose.
"""

from app.chapters import reading
from app.chapters import store as chapters
from app.costs import tracker
from app.errors import bad_request
from app.generation import approval
from app.hooks import on_chapter_approved, on_chapter_deleted
from app.llm.tasks import run_safely
from app.llm.typed import complete_model
from app.outline.matrix import name_pattern
from app.projects import store as projects
from app.projects.db import connect, writing
from app.prompts import load_prompts
from app.relations import store
from app.relations.models import (
    BookRelations,
    Place,
    ProposedRelation,
    ProposedRelations,
    RelationChapter,
    RelationCharacter,
    RelationInput,
    RelationOverview,
)

T = load_prompts("relations")


def overview(slug: str) -> RelationOverview:
    german = projects.get_project(slug).language == "de"
    chapter_list = chapters.list_chapters(slug)
    texts = {c.number: chapters.current_content(slug, c.number) for c in chapter_list}
    places = []
    for entity in store.entities(slug, "place"):
        if entity.status != "confirmed":
            continue
        pattern = name_pattern([entity.name, *entity.aliases], german)
        counts = {n: len(pattern.findall(text)) for n, text in texts.items()} if pattern else {}
        places.append(
            Place(
                id=entity.id,
                name=entity.name,
                description=entity.description,
                mentions={n: count for n, count in counts.items() if count},
            )
        )
    # In the order the book visits them; places it never names come last
    places.sort(key=lambda p: (min(p.mentions, default=10**6), p.name.casefold()))
    return RelationOverview(
        chapters=[RelationChapter(number=c.number, title=c.title) for c in chapter_list],
        characters=[
            RelationCharacter(id=e.id, name=e.name)
            for e in sorted(store.entities(slug, "character"), key=lambda e: e.name.casefold())
        ],
        relations=store.list_relations(slug),
        places=places,
    )


# --- Proposals ----------------------------------------------------------------------


def _inputs(slug: str, found: list[tuple[ProposedRelation, int]]) -> list[RelationInput]:
    """Claude's names as Bible entries; unknown names and pairs of one character drop out."""
    ids = {
        name.casefold(): e.id
        for e in store.entities(slug, "character")
        for name in [e.name, *e.aliases]
    }
    result = []
    for raw, chapter in found:
        a, b = (ids.get(name.strip().casefold()) for name in (raw.a, raw.b))
        if a is None or b is None or a == b:
            continue
        result.append(
            RelationInput(
                a_id=a,
                b_id=b,
                kind=raw.kind,
                label=raw.label.strip()[:200],
                chapter=chapter,
                proposed=True,
            )
        )
    return result


def _known(slug: str, before: int, none: str) -> str:
    """The relationships as the chapter `before` finds them, one line per pair."""
    names = {e.id: e.name for e in store.entities(slug, "character")}
    current = {
        store.pair(r.a_id, r.b_id): r for r in store.list_relations(slug) if r.chapter < before
    }
    lines = [
        f"- {names[r.a_id]} / {names[r.b_id]}: {r.kind}" + (f" ({r.label})" if r.label else "")
        for r in current.values()
    ]
    return "\n".join(lines) or none


def _chapter_prompt(slug: str, number: int) -> approval.Prompt | None:
    """Relationship share of the approval call: known relationships, then the task."""
    project = projects.get_project(slug)
    characters = store.entities(slug, "character")
    if project.translation_of or len(characters) < 2:
        return None
    t = T[project.language]
    return approval.Prompt(
        t["chapter_system"],
        [
            f"## {t['characters']}\n\n" + ", ".join(e.name for e in characters),
            f"## {t['known']}\n\n{_known(slug, number, t['none'])}",
        ],
        t["chapter_task"].format(number=number),
    )


approval.register(approval.ApprovalPart("relations", ProposedRelations, _chapter_prompt))


def propose(slug: str, number: int) -> None:
    """Stores the approved chapter's new or changed relationships as proposals: the approval
    call's answer if one waits, else Claude is asked here."""
    if projects.get_project(slug).translation_of:
        return
    text = reading.read(slug, number)
    answer = approval.take(slug, number, "relations")
    if not isinstance(answer, ProposedRelations):
        part = _chapter_prompt(slug, number)
        if part is None:
            return
        t = T[projects.get_project(slug).language]
        chapter = f"## {t['chapter'].format(number=number)}\n\n{text.content}"
        answer = complete_model(
            ProposedRelations,
            profile="relations_chapter",
            system=part.system,
            prompt="\n\n".join([*part.context, chapter, part.task]),
            # Booked to the approval, like the other parts' own calls
            action=tracker.current().action,
        )
    items = _inputs(slug, [(r, number) for r in answer.relations])
    with reading.storing(slug, text) as conn:
        store.replace_proposals(slug, items, chapter=number, conn=conn)


@on_chapter_approved
def propose_safely(slug: str, number: int) -> None:
    """Background task after approval: errors must not affect the approval."""
    run_safely(lambda: propose(slug, number), f"Relationship proposals failed for chapter {number}")


@on_chapter_deleted
def forget_chapter(slug: str, number: int) -> None:
    store.replace_proposals(slug, [], chapter=number)


def suggest(slug: str) -> RelationOverview:
    """Proposals for the whole book from the summaries of its approved chapters."""
    project = projects.require_original(projects.get_project(slug), "relations.translation")
    with connect(slug) as conn:
        read = reading.latest_versions(conn)
    summaries = [c for c in chapters.list_chapters(slug) if c.summary.strip()]
    characters = [e for e in store.entities(slug, "character") if e.status == "confirmed"]
    if not summaries:
        raise bad_request("relations.no_summaries")
    if len(characters) < 2:
        raise bad_request("relations.two_characters")
    t = T[project.language]
    numbers = {c.number for c in summaries}
    result = complete_model(
        BookRelations,
        profile="relations_book",
        action="relations_book",
        system=t["chapter_system"],
        prompt="\n\n".join(
            [
                f"## {t['characters']}\n\n"
                + "\n".join(
                    f"- {e.name}" + (f": {e.description}" if e.description else "")
                    for e in characters
                ),
                f"## {t['summaries']}\n\n"
                + "\n\n".join(
                    f"### {t['chapter'].format(number=c.number)}\n\n{c.summary.strip()}"
                    for c in summaries
                ),
                t["book_task"],
            ]
        ),
    )
    items = _inputs(slug, [(r, r.chapter) for r in result.relations])
    with writing(slug) as conn:
        # The author may have deleted, rewritten or added chapters during the call (#456)
        now = reading.latest_versions(conn)
        judged = {n for n in numbers if n in now and now[n] == read.get(n)}
        items = [i for i in items if i.chapter in judged]
        store.replace_proposals(slug, items, conn=conn, keep=now.keys() - judged)
    return overview(slug)
