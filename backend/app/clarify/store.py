"""Clarifying questions per chapter in project.db (table chapter_questions)."""

import json
from datetime import UTC, datetime

from app.clarify.models import AnswerRequest, ProposedQuestion, Question
from app.db import row_to_dict
from app.errors import not_found
from app.projects.db import connect


def _question(row) -> Question:
    return Question.model_validate(row_to_dict(row, json_fields=("options",)))


def list_questions(slug: str, chapter: int) -> list[Question]:
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT * FROM chapter_questions WHERE chapter = ? ORDER BY id", (chapter,)
        ).fetchall()
    return [_question(r) for r in rows]


def get_question(slug: str, chapter: int, question_id: int) -> Question:
    with connect(slug) as conn:
        row = conn.execute(
            "SELECT * FROM chapter_questions WHERE id = ? AND chapter = ?", (question_id, chapter)
        ).fetchone()
    if row is None:
        raise not_found("clarify.question_not_found", id=question_id)
    return _question(row)


def replace_open(slug: str, chapter: int, items: list[ProposedQuestion]) -> list[Question]:
    """New questions replace the unanswered ones; answered questions stay."""
    now = datetime.now(UTC).isoformat()
    with connect(slug) as conn:
        conn.execute(
            "DELETE FROM chapter_questions WHERE chapter = ? AND answer IS NULL", (chapter,)
        )
        conn.executemany(
            "INSERT INTO chapter_questions (chapter, question, options, entity_name,"
            " entity_type, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    chapter,
                    q.question,
                    json.dumps(q.options, ensure_ascii=False),
                    q.entity_name,
                    q.entity_type,
                    now,
                )
                for q in items
            ],
        )
    return list_questions(slug, chapter)


def save_answer(
    slug: str, chapter: int, question_id: int, data: AnswerRequest, entity_id: int | None
) -> Question:
    with connect(slug) as conn:
        conn.execute(
            "UPDATE chapter_questions SET answer = ?, target = ?, entity_id = ?,"
            " entity_name = COALESCE(?, entity_name), answered_at = ? WHERE id = ? AND chapter = ?",
            (
                data.answer,
                data.target,
                entity_id,
                data.entity_name,
                datetime.now(UTC).isoformat(),
                question_id,
                chapter,
            ),
        )
    return get_question(slug, chapter, question_id)


def delete_question(slug: str, chapter: int, question_id: int) -> None:
    get_question(slug, chapter, question_id)
    with connect(slug) as conn:
        conn.execute("DELETE FROM chapter_questions WHERE id = ?", (question_id,))
