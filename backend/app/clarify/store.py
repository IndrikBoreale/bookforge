"""Clarifying questions per chapter in project.db (table chapter_questions)."""

from app.clarify.models import AnswerRequest, ProposedQuestion, Question
from app.clock import now_iso
from app.hooks import on_chapter_deleted
from app.projects.db import connect
from app.table import Table

questions = Table(
    "chapter_questions",
    Question,
    json_fields=("options",),
    not_found_code="clarify.question_not_found",
)


def list_questions(slug: str, chapter: int) -> list[Question]:
    return questions.list(slug, "chapter = ?", (chapter,))


def get_question(slug: str, chapter: int, question_id: int) -> Question:
    return questions.get(slug, question_id, chapter=chapter)


def replace_open(slug: str, chapter: int, items: list[ProposedQuestion]) -> list[Question]:
    """New questions replace the unanswered ones; answered questions stay."""
    with connect(slug) as conn:
        conn.execute(
            "DELETE FROM chapter_questions WHERE chapter = ? AND answer IS NULL", (chapter,)
        )
        for q in items:
            questions.insert(conn, {"chapter": chapter, **q.model_dump()})
    return list_questions(slug, chapter)


def save_answer(
    slug: str, chapter: int, question_id: int, data: AnswerRequest, entity_id: int | None
) -> Question:
    changes = {
        "answer": data.answer,
        "target": data.target,
        "entity_id": entity_id,
        "answered_at": now_iso(),
    }
    if data.entity_name is not None:
        changes["entity_name"] = data.entity_name
    return questions.update(slug, question_id, changes, chapter=chapter)


def remap(slug: str, old_id: int, new_id: int) -> None:
    """An entry moved to another Bible (series promotion or back) and has a new ID."""
    with connect(slug) as conn:
        conn.execute(
            "UPDATE chapter_questions SET entity_id = ? WHERE entity_id = ?", (new_id, old_id)
        )


def forget_series(slug: str) -> None:
    """Before a standalone book joins a series: an answer about an entry of a former series
    stays, without its entry."""
    with connect(slug) as conn:
        conn.execute("UPDATE chapter_questions SET entity_id = NULL WHERE entity_id < 0")


def delete_question(slug: str, chapter: int, question_id: int) -> None:
    questions.delete(slug, question_id, chapter=chapter)


@on_chapter_deleted
def delete_for_chapter(slug: str, number: int) -> None:
    with connect(slug) as conn:
        conn.execute("DELETE FROM chapter_questions WHERE chapter = ?", (number,))
