"""Collect suggestions for the book info and the project description.

Matter found by heading (imprint, acknowledgements, about the author) and the file's author
metadata are taken as they are; one Claude call reads the title page, the story's start and
end and fills in what is still missing. Values that are empty or already in the project are
dropped. Nothing is written to the project until the author accepts a suggestion.
"""

from datetime import UTC, datetime
from typing import Literal

from pydantic import create_model

from app.book_import.split import Split, split_book
from app.llm import client as llm
from app.llm import profiles
from app.llm.schema import strict_schema
from app.llm.tasks import run_safely
from app.prefill import store
from app.prefill.models import FIELDS, PrefillField, PrefillSource, PrefillSuggestions
from app.projects import store as projects
from app.projects.models import Project, ProjectUpdate
from app.prompts import load_prompts

T = load_prompts("prefill")

HEAD_WORDS = 2000
TAIL_WORDS = 1000
SUMMARY_WORDS = 3000
MAX_CHARS = 6000  # per text field, guards against a whole chapter taken as matter

# Every field may be null (nothing found); the year last, as the schema always had it.
_Answer = create_model(
    "PrefillAnswer",
    **{
        f: (int | None if f == "copyright_year" else str | None, ...)
        for f in sorted(FIELDS, key=lambda f: f == "copyright_year")
    },
)
SCHEMA = strict_schema(_Answer)


def head_words(text: str, count: int) -> str:
    return " ".join(text.split()[:count]) if len(text.split()) > count else text


def tail_words(text: str, count: int) -> str:
    return " ".join(text.split()[-count:]) if len(text.split()) > count else text


def source_from_split(split: Split, meta_author: str = "") -> PrefillSource:
    """The source of a book or script split at its headings."""
    parts = split.parts
    head = "\n\n".join(x for x in (split.front, parts[0].text if parts else "") if x)
    back = {"acknowledgements", "about_author"} & split.matter.keys()
    return PrefillSource(
        head=head_words(head, HEAD_WORDS),
        tail=tail_words(parts[-1].text, TAIL_WORDS) if parts and not back else "",
        matter=split.matter,
        meta_author=meta_author.strip(),
    )


def _current(project: Project, field: PrefillField) -> str | int | None:
    if field == "description":
        return project.description
    return getattr(project.book, field)


def _clean(field: PrefillField, value: object) -> str | int | None:
    if value is None:
        return None
    if field == "copyright_year":
        try:
            year = int(value)  # type: ignore[call-overload]
        except (TypeError, ValueError):
            return None
        return year if 1900 <= year <= 2200 else None
    text = str(value).strip()
    if field in {"author", "subtitle"}:
        text = " ".join(text.split())[: 200 if field == "author" else 300]
    return text[:MAX_CHARS] or None


def _ask(project: Project, source: PrefillSource, missing: list[PrefillField]) -> dict:
    texts = T[project.language]
    sections = [
        (texts["head"], source.head),
        (texts["tail"], source.tail),
        (texts["summaries"], source.summaries),
    ]
    material = "\n\n".join(f"## {label}\n\n{text}" for label, text in sections if text.strip())
    prompt = texts["task"].format(title=project.title, fields=", ".join(missing), material=material)
    # Stays on complete_json: every field is cleaned alone (`_clean`), a bad one is just dropped.
    return llm.complete_json(
        system=texts["system"], prompt=prompt, schema=SCHEMA, **profiles.kwargs("prefill")
    )


def collect(
    slug: str, source: PrefillSource, origin: Literal["import", "script"]
) -> PrefillSuggestions | None:
    """Store the suggestions that add something to the project (None if there are none)."""
    project = projects.get_project(slug)
    found: dict[PrefillField, str | int] = {}
    given: dict[str, str] = {"author": source.meta_author, **source.matter}
    for field in FIELDS:
        if (clean := _clean(field, given.get(field))) is not None:
            found[field] = clean
    missing = [f for f in FIELDS if f not in found]
    if missing and (source.head.strip() or source.tail.strip() or source.summaries.strip()):
        answer: dict = {}
        # Without Claude the matter found by heading is still worth suggesting.
        run_safely(
            lambda: answer.update(_ask(project, source, missing)),
            f"Claude found no book info for {slug}",
        )
        for field in missing:
            if (clean := _clean(field, answer.get(field))) is not None:
                found[field] = clean
    current = {f: _current(project, f) for f in FIELDS}
    fields = {f: v for f, v in found.items() if str(v).strip() != str(current[f] or "").strip()}
    if not fields:
        store.clear(slug)
        return None
    suggestions = PrefillSuggestions(
        source=origin,
        created_at=datetime.now(UTC),
        fields=dict(sorted(fields.items(), key=lambda i: FIELDS.index(i[0]))),
    )
    store.save(slug, suggestions)
    return suggestions


def collect_safely(slug: str, source: PrefillSource, origin: Literal["import", "script"]) -> None:
    """collect() as a background step: translations are skipped, failures only logged."""
    if projects.get_project(slug).translation_of:
        return
    run_safely(
        lambda: collect(slug, source, origin), f"Book info suggestions for {slug} not collected"
    )


def collect_from_script(slug: str) -> None:
    """Suggestions from all script files of a project, after an upload."""
    texts = [projects.read_script_file(slug, f.name) for f in projects.list_script_files(slug)]
    text = "\n\n".join(t for t in texts if t.strip())
    if text:
        collect_safely(slug, source_from_split(split_book(text)), "script")


def get(slug: str) -> PrefillSuggestions | None:
    projects.get_project(slug)
    return store.get(slug)


def accept(slug: str, fields: list[PrefillField]) -> Project:
    """Write the chosen suggestions into the project and drop them from the list."""
    project = projects.get_project(slug)
    suggestions = store.get(slug)
    if suggestions is None:
        return project
    chosen = {f: suggestions.fields[f] for f in fields if f in suggestions.fields}
    book = project.book.model_copy(update={k: v for k, v in chosen.items() if k != "description"})
    update = ProjectUpdate(book=book)
    if "description" in chosen:
        update = ProjectUpdate(book=book, description=str(chosen["description"]))
    project = projects.update_project(slug, update)
    rest = {f: v for f, v in suggestions.fields.items() if f not in chosen}
    if rest:
        store.save(slug, suggestions.model_copy(update={"fields": rest}))
    else:
        store.clear(slug)
    return project


def dismiss(slug: str) -> None:
    projects.get_project(slug)
    store.clear(slug)
