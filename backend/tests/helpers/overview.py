"""A book at any point of its way, for the tests of the overview (M33)."""

from datetime import UTC, datetime

import pytest

from app.book.review import BookReport
from app.chapters import issues
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.llm import client as llm
from app.outline import store as outline
from app.outline.models import OutlineEntryInput
from app.projects.db import connect
from tests.helpers.chapters import FakeClaude

TEXT = "Mara hielt das Licht am Brennen."


@pytest.fixture
def slug(project) -> str:
    return project["slug"]


@pytest.fixture
def translation(client, slug) -> str:
    add_script(client, slug)
    add_chapter(slug)
    response = client.post(f"/api/projects/{slug}/translations")
    assert response.status_code == 201, response.text
    return response.json()["slug"]


def overview(client, slug: str) -> dict:
    response = client.get(f"/api/projects/{slug}/overview")
    assert response.status_code == 200, response.text
    return response.json()


def step(client, slug: str) -> tuple:
    found = overview(client, slug)["step"]
    return found["code"], found["chapter"]


def add_script(client, slug: str, text: str = "# Plot\nMara hütet den Leuchtturm.") -> None:
    data = [("files", ("plot.md", text.encode()))]
    assert client.post(f"/api/projects/{slug}/script", files=data).status_code == 201


def analyze(client, slug: str) -> None:
    llm.set_llm(FakeClaude())
    assert client.post(f"/api/projects/{slug}/script-review/analyze").status_code == 200


def add_chapter(slug: str, status: str = "approved") -> int:
    """The next chapter, taken through the real steps up to `status`."""
    number = len(chapters.list_chapters(slug)) + 1
    chapters.create_chapter(slug, ChapterCreate(title=f"Kapitel {number}", brief="Notiz"))
    if status == "planned":
        return number
    chapters.approve_plan(slug, number)
    if status == "plan_approved":
        return number
    chapters.add_version(slug, number, TEXT, "generated")
    if status == "review_pending":
        return number
    chapters.mark_auto_checked(slug, number)
    if status == "approved":
        chapters.mark_approved(slug, number, "Zusammenfassung")
    return number


def approve_again(slug: str, number: int) -> None:
    """An approved chapter gets another text and its approval back."""
    chapters.unlock_for_fix(slug, number)
    chapters.add_version(slug, number, f"{TEXT} Dann kam der Sturm.", "edited")
    chapters.mark_approved(slug, number, "Zusammenfassung")


def add_outline(slug: str, count: int) -> None:
    outline.save_outline(slug, [OutlineEntryInput(title=f"Teil {n + 1}") for n in range(count)])


def add_report(slug: str, *numbers: int) -> None:
    report = BookReport(
        created_at=datetime.now(UTC),
        chapters=list(numbers),
        continuity=[],
        languagetool="ok",
        checks=[],
        drift=[],
        book_means={},
        repetitions=[],
    )
    with connect(slug) as conn:
        conn.execute(
            "INSERT INTO book_reports (data, created_at) VALUES (?, ?)",
            (report.model_dump_json(), report.created_at.isoformat()),
        )


def add_finding(slug: str, *numbers: int) -> None:
    issues.add_issue(
        slug, "review", list(numbers), "logic", "medium", "", "Mara ist zweimal da.", "",
        f"finding-{numbers}",
    )  # fmt: skip
