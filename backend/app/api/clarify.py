from fastapi import APIRouter, Response

from app.clarify import service, store
from app.clarify.models import AnswerRequest, Question

router = APIRouter(prefix="/api/projects/{slug}/chapters/{number}/questions", tags=["clarify"])


@router.get("")
def list_questions(slug: str, number: int) -> list[Question]:
    return store.list_questions(slug, number)


@router.post("")
def ask_questions(slug: str, number: int) -> list[Question]:
    """Claude asks clarifying questions for the chapter plan (M26)."""
    return service.ask(slug, number)


@router.patch("/{question_id}")
def answer_question(slug: str, number: int, question_id: int, data: AnswerRequest) -> Question:
    return service.answer(slug, number, question_id, data)


@router.delete("/{question_id}", status_code=204)
def delete_question(slug: str, number: int, question_id: int) -> Response:
    service.delete(slug, number, question_id)
    return Response(status_code=204)
