from typing import Literal

from pydantic import BaseModel, Field

from app.chapters.models import Chapter

# The steps of a chapter as its step bar shows them (frontend: `ChapterSteps.tsx`)
ChapterStep = Literal["chapter_plan", "chapter_draft", "chapter_check", "chapter_approval"]
StepCode = (
    Literal[
        "finished",
        "writing",
        "upload_script",
        "analyze_script",
        "resolve_script",
        "create_outline",
        "add_script",
        "fill_bible",
        "fill_timeline",
        "plan_chapters",
        "adopt_variant",
        "review_book",
        "review_running",
        "fix_findings",
        "translate",
        "translation_running",
        "translation_failed",
        "unreadable",
        "original_unreadable",
        "export",
    ]
    | ChapterStep
)
# What the author has to look through, each with a page of its own
WaitingKind = Literal["bible", "import_review", "timeline", "findings", "book_info"]


class OtherBook(BaseModel):
    slug: str
    title: str  # The slug if the title cannot be read
    opens: bool = Field(description="False: its project.yaml is damaged, so no page of it opens.")


class NextStep(BaseModel):
    code: StepCode
    chapter: int | None = None
    count: int = 0  # Open points of the script, missing chapters or open findings
    by_hand: int | None = Field(
        default=None, description="Chapter the author may plan by hand instead of this step."
    )
    original: OtherBook | None = Field(
        default=None, description="The step leads to this book, the original, not to its own."
    )
    report_unreadable: bool = Field(
        default=False, description="A review is suggested as the last report cannot be read."
    )


class Waiting(BaseModel):
    kind: WaitingKind
    count: int | None = Field(description="None: this part of the book cannot be read.")


class Overview(BaseModel):
    step: NextStep
    waiting: list[Waiting]  # Only what has entries
    chapters: list[Chapter]
