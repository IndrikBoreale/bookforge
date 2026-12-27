"""Stage 3: drafted scenes, rated blind by the owner (app/generation/pipeline.py)."""

from contextlib import closing

from app.errors import AppError
from app.generation import pipeline
from evals import cases as case_tools
from evals.arms import OPUS_55, OPUS_56, Arm
from evals.cases import Case
from evals.suites.blind_base import BlindSuite, Sheet

SCENE_WORDS = 1000


def draft_text(slug: str, number: int) -> str:
    """The drafted chapter. Stops where the app would store it and look for new names."""
    parts: list[str] = []
    with closing(pipeline.write_text(pipeline.Order(slug, number))) as events:
        for event in events:
            if event is None:
                continue
            if event["type"] == "error":
                raise AppError(502, event["code"])
            if event["type"] == "text":
                parts.append(event["text"])
            if event.get("phase") == "saving":
                break
    return "".join(parts).strip()


class DraftSuite(BlindSuite):
    name = "drafts"
    title = "Drafted scenes, rated blind"
    section = "draft"
    profile = "draft"
    arms = [
        Arm(OPUS_55, "high", output=7000),
        Arm(OPUS_55, "medium", output=5000),
        Arm(OPUS_56, "medium", output=5000),
    ]
    limit_usd = 4.0
    ceiling = 20000
    pass_marks = [
        "rated as good or better in at least 6 of 8 cases",
        "no factual error",
    ]

    def create(self, case: Case) -> str:
        slug = case_tools.create_project(case, words=SCENE_WORDS)
        case_tools.set_scene_plan(slug, case.number, case.book.draft)
        return slug

    def call(self, slug: str, case: Case) -> str:
        return draft_text(slug, case.number)

    def sheet(self, case: Case) -> Sheet:
        book = case.book
        entries = "\n".join(f"{e.name}: {e.description}" for e in book.bible)
        earlier = "\n\n".join(e.summary.strip() for e in book.earlier)
        return Sheet(
            task=[
                ("Notes", book.brief),
                ("Scene plan", book.draft),
                ("Story Bible", entries),
                ("So far", earlier),
            ]
        )
