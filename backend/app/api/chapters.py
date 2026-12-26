from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query, Response

from app import hooks
from app.activity import service as activity
from app.api._stream import EventStream
from app.backup.auto import auto_backup_safely
from app.chapters import briefing, diff, issues, planning, store
from app.chapters.models import (
    Chapter,
    ChapterCreate,
    ChapterDetail,
    ChapterUpdate,
    ContentUpdate,
    ContextPart,
    DiffRequest,
    DiffResult,
    DraftRequest,
    FixRequest,
    IssueStatus,
    LogicIssue,
    PassageAccept,
    PassageRequest,
    PlanningStatus,
    Version,
)
from app.checks import runner
from app.checks.models import CheckReport
from app.errors import conflict
from app.generation import insight, passage, pipeline, writing
from app.jobs import runner as jobs
from app.jobs import server
from app.jobs.runner import ServerJob

router = APIRouter(prefix="/api/projects/{slug}/chapters", tags=["chapters"])


@router.get("")
def list_chapters(slug: str) -> list[Chapter]:
    return store.list_chapters(slug)


@router.post("", status_code=201)
def create_chapter(slug: str, data: ChapterCreate) -> Chapter:
    return store.create_chapter(slug, data)


# Fixed paths before /{number}, otherwise they would be read as a chapter number.


@router.get("/planning")
def planning_status(slug: str) -> PlanningStatus:
    return planning.status(slug)


@router.post("/planning")
def plan_chapters(slug: str) -> list[Chapter]:
    """Creates planned chapters for all outline entries without a chapter."""
    return planning.plan_from_outline(slug)


@router.post("/planning/beats")
def start_scene_plans(slug: str) -> ServerJob:
    """M27: scene plans for every planned chapter without one, as a background job."""
    return server.start_scene_plans(slug)


@router.get("/planning/beats")
def scene_plans_job(slug: str) -> ServerJob | None:
    return jobs.get("scene_plans", slug)


@router.post("/planning/beats/cancel")
def cancel_scene_plans(slug: str) -> ServerJob:
    return jobs.cancel("scene_plans", slug)


@router.get("/issues")
def list_issues(slug: str, status: IssueStatus | None = None) -> list[LogicIssue]:
    store.list_chapters(slug)  # 404 for unknown projects
    return issues.list_issues(slug, status=status)


@router.post("/issues/{issue_id}/dismiss")
def dismiss_issue(slug: str, issue_id: int) -> LogicIssue:
    """The author keeps the passage as it is (intended or not an error)."""
    return issues.set_status(slug, issue_id, "dismissed")


@router.post("/issues/{issue_id}/reopen")
def reopen_issue(slug: str, issue_id: int) -> LogicIssue:
    return issues.set_status(slug, issue_id, "open")


@router.get("/{number}")
def get_chapter(slug: str, number: int) -> ChapterDetail:
    return store.get_detail(slug, number)


@router.get("/{number}/briefing")
def chapter_briefing(slug: str, number: int) -> briefing.Briefing:
    """M29: what to know before writing the chapter (no Claude call)."""
    return briefing.build(slug, number)


@router.patch("/{number}")
def update_chapter(slug: str, number: int, data: ChapterUpdate) -> ChapterDetail:
    # Claude's plan would replace this one, and a scene plan has no versions
    if data.beats is not None and pipeline.running_request(slug, number) == "beats":
        raise conflict("chapter.busy", number=number)
    store.update_chapter(slug, number, data)
    return store.get_detail(slug, number)


@router.delete("/{number}", status_code=204)
def delete_chapter(slug: str, number: int) -> Response:
    with writing.none_running(slug, number):
        store.delete_chapter(slug, number)
    return Response(status_code=204)


@router.post("/{number}/beats")
def generate_beats(slug: str, number: int) -> ChapterDetail:
    pipeline.generate_beats(slug, number)
    return store.get_detail(slug, number)


@router.post("/{number}/plan/approve")
def approve_plan(slug: str, number: int) -> ChapterDetail:
    store.approve_plan(slug, number)
    return store.get_detail(slug, number)


@router.post("/{number}/plan/reopen")
def reopen_plan(slug: str, number: int) -> ChapterDetail:
    with writing.none_running(slug, number):
        store.reopen_plan(slug, number)
    return store.get_detail(slug, number)


@router.post("/{number}/issues/{issue_id}/fix")
def stream_fix(
    slug: str, number: int, issue_id: int, data: FixRequest | None = None
) -> EventStream:
    store.get_chapter(slug, number)  # 404 before streaming
    return EventStream(writing.stream_fix(slug, number, issue_id, data.choice if data else ""))


@router.post("/{number}/expand")
def stream_expand(slug: str, number: int) -> EventStream:
    store.get_chapter(slug, number)  # 404 before streaming
    return EventStream(writing.stream_expand(slug, number))


@router.get("/{number}/context")
def draft_context(
    slug: str, number: int, exclude: Annotated[list[ContextPart] | None, Query()] = None
) -> insight.ContextReport:
    """M25: the parts of the draft prompt with size and estimated cost."""
    return insight.report(slug, number, exclude or ())


@router.post("/{number}/draft")
def stream_draft(slug: str, number: int, data: DraftRequest) -> EventStream:
    store.get_chapter(slug, number)  # 404 before streaming
    return EventStream(writing.stream_draft(slug, number, data.feedback, data.exclude))


@router.get("/{number}/writing")
def join_writing(slug: str, number: int) -> EventStream:
    """Follows the draft, rewrite, fix or expansion that runs: everything so far, then live."""
    return EventStream(writing.join(slug, number))


@router.post("/{number}/writing/cancel", status_code=204)
def cancel_writing(slug: str, number: int) -> Response:
    writing.cancel(slug, number)
    return Response(status_code=204)


@router.delete("/{number}/writing", status_code=204)
def forget_unfinished(slug: str, number: int) -> Response:
    """The author has seen that the last attempt failed or was interrupted."""
    writing.forget(slug, number)
    return Response(status_code=204)


@router.put("/{number}/content")
def save_content(slug: str, number: int, data: ContentUpdate) -> ChapterDetail:
    if data.content.strip() != store.current_content(slug, number).strip():
        store.add_version(slug, number, data.content, "edited")
    return store.get_detail(slug, number)


@router.get("/{number}/versions/{version}")
def get_version(slug: str, number: int, version: int) -> Version:
    return store.get_version(slug, number, version)


@router.post("/{number}/diff")
def diff_versions(slug: str, number: int, data: DiffRequest) -> DiffResult:
    store.get_chapter(slug, number)
    return diff.chapter_diff(slug, number, data)


@router.post("/{number}/passage")
def stream_passage(slug: str, number: int, data: PassageRequest) -> EventStream:
    store.get_chapter(slug, number)  # 404 before streaming
    return EventStream(passage.stream_passage(slug, number, data))


@router.post("/{number}/passage/accept")
def accept_passage(slug: str, number: int, data: PassageAccept) -> ChapterDetail:
    return passage.accept_passage(slug, number, data)


@router.post("/{number}/extract-entities")
def extract_entities(slug: str, number: int) -> ChapterDetail:
    store.require_editable(slug, number)
    pipeline.extract_entities(slug, number)
    return store.get_detail(slug, number)


@router.post("/{number}/approve")
def approve(slug: str, number: int, background: BackgroundTasks) -> ChapterDetail:
    with hooks.approving(slug, number):
        pipeline.approve(slug, number)
        activity.record(slug, "chapter_approved", number)
        detail = store.get_detail(slug, number)
        # After the response: the automatic project backup (M14) first, it is fast and must not wait
        # for learning, then every feature's approval hook (learning, tracking, ...)
        background.add_task(hooks.follow_up(slug, number, auto_backup_safely))
    return detail


@router.post("/{number}/reopen")
def reopen(slug: str, number: int) -> ChapterDetail:
    with writing.none_running(slug, number):
        store.reopen(slug, number)
    return store.get_detail(slug, number)


@router.post("/{number}/check")
def check(slug: str, number: int) -> CheckReport:
    """The automatic check. Afterwards the chapter waits for the author's own review."""
    report = runner.check_chapter(slug, number)
    if report.content_hash == runner.content_hash(store.current_content(slug, number)):
        store.mark_auto_checked(slug, number)
    activity.record(slug, "check_done", number, count=len(report.issues))
    return report
