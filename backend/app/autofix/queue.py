"""The whole-book page's fix queue and "Propose all" (M20 slice 3).

Below `BATCH_FROM` findings the proposals are made right away; from there on they go to the
Batch API at half price. Locating stays immediate in both cases (local, at most one Haiku
call per chapter). All proposal calls share one book-wide prefix (Story Bible and chapter
summaries) that the prompt cache reuses. Rejected findings are not proposed again.
"""

import sqlite3

from app import batch_jobs
from app.autofix import store
from app.autofix.models import (
    FixJob,
    FixQueue,
    JobState,
    Passage,
    ProposeAllResult,
    QueueItem,
)
from app.autofix.propose import (
    book_prefix,
    call_args,
    prepare,
    propose,
    require_current,
    store_result,
)
from app.chapters import issues as chapter_issues
from app.costs.tracker import usage_context
from app.errors import AppError, bad_request
from app.jobs.registry import Entry, register_kind
from app.jobs.sources import batch_entry, polled
from app.llm import batch_calls
from app.llm import client as llm
from app.llm.tasks import error_code
from app.llm.typed import batch_result
from app.projects import store as projects
from app.projects.db import connect, writing
from app.projects.models import Project
from app.variants import guards as variants

TABLE = "autofix_jobs"
BATCH_FROM = 5
BUDGET_EXCEEDED = "costs.budget_exceeded"
# Proposals worth (re)proposing: none yet, or one the text has moved past
_PROPOSABLE = (None, "stale")


# `items`: the located passages per finding, only needed internally
JOBS = batch_jobs.BatchJob(TABLE, FixJob, ("items", "states", "errors", "counts"))


def latest_job(slug: str) -> FixJob | None:
    return JOBS.latest(slug)


def _running(job: FixJob | None) -> set[int]:
    if job is None or job.status != "in_progress":
        return set()
    return {i for i, state in job.states.items() if state == "pending"}


def get_queue(slug: str) -> FixQueue:
    job = latest_job(slug)
    queued = _running(job)
    latest = store.latest_by_issue(slug)
    items = [
        QueueItem(
            issue_id=issue.id,
            source=issue.source,
            chapters=issue.chapters,
            category=issue.category,
            severity=issue.severity,
            explanation=issue.explanation,
            fix_status=latest[issue.id][0] if issue.id in latest else None,
            queued=issue.id in queued,
        )
        for issue in chapter_issues.list_issues(slug, status="open")
    ]
    start = variants.first_open(slug)  # Findings of shared chapters only are not fixed here
    candidates = [
        i.issue_id
        for i in items
        if i.fix_status in _PROPOSABLE and not i.queued and max(i.chapters, default=start) >= start
    ]
    return FixQueue(items=items, candidates=candidates, batch_from=BATCH_FROM, job=job)


def candidates(slug: str) -> list[int]:
    return get_queue(slug).candidates


def propose_all(slug: str) -> ProposeAllResult:
    project = projects.get_project(slug)
    projects.require_original(project, "autofix.translation")
    with JOBS.starting(slug, "autofix.job_running"):
        return _propose_all(slug, project)


def _propose_all(slug: str, project: Project) -> ProposeAllResult:
    queue = get_queue(slug)
    if not queue.candidates:
        raise bad_request("autofix.nothing_to_propose")
    if _resumed(slug, queue):
        return ProposeAllResult(mode="batch", proposed=[], failed={}, job=latest_job(slug))
    prefix = book_prefix(slug, project.language)
    if len(queue.candidates) < BATCH_FROM:
        return _immediate(slug, queue.candidates, prefix)
    return _batch(slug, queue.candidates, prefix)


def _resumed(slug: str, queue: FixQueue) -> bool:
    """Whether the last job had lost its batch, but goes on as the API has it now. Its proposals
    are paid; other findings can be proposed after it."""
    job = queue.job
    if job is None or job.status != "failed":
        return False
    lost = [i for i in queue.candidates if job.errors.get(i) in batch_calls.LOST]
    if not lost or not JOBS.resume(slug, job.id, job.batch_id):
        return False
    with writing(slug) as conn:
        store.wait_again(conn, job.id, lost)
    return True


def _failed(exc: AppError) -> str:
    """The error code of one finding; a blocked budget stops the whole run instead, so the
    author can confirm it and start again (already proposed findings are skipped then)."""
    code = error_code(exc)
    if code == BUDGET_EXCEEDED:
        raise exc
    return code


def _immediate(slug: str, ids: list[int], prefix: str) -> ProposeAllResult:
    proposed, failed = [], {}
    for issue_id in ids:
        try:
            propose(slug, issue_id, prefix=prefix)
            proposed.append(issue_id)
        except AppError as exc:
            failed[issue_id] = _failed(exc)
    return ProposeAllResult(mode="immediate", proposed=proposed, failed=failed, job=None)


def _request(slug, project, issue, passages: list[Passage], prefix: str) -> dict:
    return llm.batch_request(
        f"issue-{issue.id}",
        max_tokens=16000,
        **call_args(slug, project, issue, passages, prefix=prefix),
    )


def _request_now(slug: str, row: dict, custom_id: str) -> dict | None:
    """The finding's request from its stored passages; None if it needs no proposal any more."""
    issue_id = int(custom_id.removeprefix("issue-"))
    passages = [Passage.model_validate(p) for p in row["items"][str(issue_id)]["passages"]]
    with connect(slug) as conn:
        if not store.waits_in_job(conn, row["id"], issue_id):
            return None
        require_current(conn, issue_id, passages)  # Raises for a finding that is closed
    project = projects.get_project(slug)
    issue = chapter_issues.get_issue(slug, issue_id)
    return _request(slug, project, issue, passages, book_prefix(slug, project.language))


def _batch(slug: str, ids: list[int], prefix: str) -> ProposeAllResult:
    requests, items, failed = [], {}, {}
    for issue_id in ids:
        try:
            project, issue, passages, bases = prepare(slug, issue_id)
        except AppError as exc:
            failed[issue_id] = _failed(exc)
            continue
        requests.append(_request(slug, project, issue, passages, prefix))
        items[issue_id] = {
            "passages": [p.model_dump() for p in passages],
            "bases": bases,
        }
    if not requests:
        return ProposeAllResult(mode="batch", proposed=[], failed=failed, job=None)
    batch_id = llm.batch_submit(requests)
    states = {i: "pending" for i in items} | {i: "failed" for i in failed}
    JOBS.insert(slug, batch_id=batch_id, items=items, states=states, errors=failed)
    return ProposeAllResult(mode="batch", proposed=[], failed=failed, job=latest_job(slug))


def poll(slug: str) -> FixJob | None:
    """Query the running batch; when it has ended, store its proposals."""
    return JOBS.poll(slug, _apply, _give_up)


def _give_up(slug: str, row: dict, code: str) -> None:
    with writing(slug) as conn:  # As in _take_over: a chapter may be deleted meanwhile
        for issue_id in map(int, row["items"]):
            if store.waits_in_job(conn, row["id"], issue_id):
                store.set_job_state(conn, row["id"], issue_id, "failed", code)
    JOBS.close(slug, row["id"], "failed")


def _apply(slug: str, row: dict) -> None:
    job = FixJob.model_validate(row)
    with usage_context(action="autofix_propose"):
        info = llm.batch_poll(job.batch_id, lambda cid: _request_now(slug, row, cid))
    if info["status"] == "ended":
        results = info.get("results", {})
        for key, item in row["items"].items():
            _take_over(slug, job, int(key), item, results.get(f"issue-{key}"))
    # Without the states: a chapter deleted since `row` was read has changed them
    JOBS.close(slug, job.id, info["status"], counts=info.get("counts", {}))
    if info["status"] == "ended":
        llm.batch_done(job.batch_id)


def _take_over(slug: str, job: FixJob, issue_id: int, item: dict, outcome: dict | None) -> None:
    """Stores the proposal of one finding when the batch has ended. One transaction from the
    checks on, so a chapter is deleted either before them or after the proposal is there."""
    with writing(slug) as conn:
        if store.waits_in_job(conn, job.id, issue_id):
            state, error = _result(conn, job, issue_id, item, outcome)
            store.set_job_state(conn, job.id, issue_id, state, error)


def _result(
    conn: sqlite3.Connection, job: FixJob, issue_id: int, item: dict, outcome: dict | None
) -> tuple[JobState, str]:
    """(state, error code) of one finding."""
    passages = [Passage.model_validate(p) for p in item["passages"]]
    try:
        require_current(conn, issue_id, passages)
    except AppError:
        return "skipped", ""  # Resolved, changed or replaced by a later review
    latest = store.latest_for_issue(conn, issue_id)
    if latest and latest.created_at > job.created_at:
        return "skipped", ""
    bases = {int(k): v for k, v in item["bases"].items()}
    try:
        store_result(conn, issue_id, "", passages, bases, batch_result(outcome, dict))
    except AppError as exc:
        return "failed", error_code(exc)
    return "done", ""


def _listed(project) -> list[Entry]:
    job = polled("autofix", project.slug, "autofix_propose", poll, latest_job)
    states = job.states if job else {}
    done = sum(1 for s in states.values() if s != "pending")
    return batch_entry(job, done, len(states))


register_kind("autofix", _listed, link=lambda slug, e: f"/projects/{slug}/book")
