"""M26: Claude asks a few clarifying questions before a chapter is drafted.

Claude reads the book context and the chapter plan and asks at most four questions with
answer options where the plan leaves something open. Answers become a "clarifications"
part of the chapter context; an answer with target `bible` is also written into the Story
Bible as a confirmed entry (proposed entries would be replaced by the next draft).
"""

from pydantic import BaseModel

from app.bible import store as bible
from app.bible.models import EntityCreate, EntityType, EntityUpdate
from app.chapters import store as chapters
from app.clarify import store
from app.clarify.models import MAX_QUESTIONS, AnswerRequest, ProposedQuestion, Question
from app.errors import bad_request, conflict
from app.generation import context
from app.llm.schema import strict_schema
from app.llm.typed import complete_model
from app.projects import store as projects
from app.projects.models import Project
from app.prompts import load_prompts
from app.series import bible as series_bible

T = load_prompts("clarify")


class _Raw(BaseModel):
    question: str
    options: list[str]
    entity_name: str | None
    entity_type: EntityType | None


class _Answer(BaseModel):
    questions: list[_Raw]


class _Questions(BaseModel):
    """The answer as stored: invalid questions are dropped."""

    questions: list[ProposedQuestion]


SCHEMA = strict_schema(_Answer)


def require_no_text(slug: str, number: int) -> None:
    """Questions belong to the planning of a chapter; once it has text they are history."""
    chapters.get_chapter(slug, number)
    if chapters.current_content(slug, number).strip():
        raise conflict("clarify.has_text", number=number)


def _writing_project(slug: str) -> Project:
    project = projects.get_project(slug)
    if project.translation_of:
        raise bad_request("clarify.translation")
    return project


def ask(slug: str, number: int) -> list[Question]:
    """New questions for the chapter; they replace the unanswered ones."""
    project = _writing_project(slug)
    require_no_text(slug, number)
    t = T[project.language]
    # The chapter context already lists earlier answers, so Claude does not ask them again
    answer = complete_model(
        _Questions,
        profile="clarify",
        action="clarify",
        system=context.system_blocks(project, number),
        prefix=context.chapter_context(project, number, include_examples=False),
        prompt=t["task"].format(number=number, max=MAX_QUESTIONS),
        # A few questions with options; costs/estimate.py counts CLARIFY_OUTPUT of it
        max_tokens=6000,
        schema=SCHEMA,
    )
    return store.replace_open(slug, number, answer.questions[:MAX_QUESTIONS])


def answer(slug: str, number: int, question_id: int, data: AnswerRequest) -> Question:
    project = _writing_project(slug)
    require_no_text(slug, number)
    question = store.get_question(slug, number, question_id)
    if question.answer and question.target == "bible":
        raise conflict("clarify.answer_applied")
    entity_id = None
    if data.target == "bible":
        name = " ".join((data.entity_name or question.entity_name or "").split())
        if not name:
            raise bad_request("clarify.entity_required")
        # On one line, so the entry still reads as a list of notes
        text = {"question": question.question, "answer": data.answer}
        note = T[project.language]["bible_note"].format(
            number=number, **{key: " ".join(value.split()) for key, value in text.items()}
        )
        entity_id = _write_bible(slug, number, name, question.entity_type, note)
    return store.save_answer(slug, number, question_id, data, entity_id)


def _write_bible(
    slug: str, number: int, name: str, entity_type: EntityType | None, note: str
) -> int:
    key = name.casefold()
    for entity in bible.visible_entities(slug):
        if key in {n.casefold() for n in [entity.name, *entity.aliases]}:
            if entity.id < 0:
                series_bible.add_note(slug, -entity.id, note)
                return entity.id
            description = f"{entity.description.rstrip()}\n{note}".strip()
            update = EntityUpdate(description=description, status="confirmed")
            return bible.update_entity(slug, entity.id, update).id
    created = bible.create_entity(
        slug,
        EntityCreate(
            type=entity_type or "term",
            name=name,
            description=note,
            first_chapter=number,
            status="confirmed",
        ),
    )
    return created.id


def delete(slug: str, number: int, question_id: int) -> None:
    """Removes a question; an answer already written into the Bible stays there."""
    store.delete_question(slug, number, question_id)


def context_section(project: Project, number: int) -> str:
    """Answered questions as a part of the chapter context (empty when there are none)."""
    answered = [q for q in store.list_questions(project.slug, number) if q.answer]
    if not answered:
        return ""
    t = T[project.language]
    lines = "\n".join(f"- {q.question}\n  → {q.answer}" for q in answered)
    return f"## {t['section']}\n\n{lines}\n"
