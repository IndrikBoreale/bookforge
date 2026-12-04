"""The Book tab's fix queue and "Propose all" (M20 slice 3).

Below `BATCH_FROM` findings the proposals are made right away; from there on they go to the
Batch API at half price. Locating stays immediate in both cases (local, at most one Haiku
call per chapter). All proposal calls share one book-wide prefix (Story Bible and chapter
summaries) that the prompt cache reuses. Rejected findings are not proposed again.
"""

import json
from datetime import UTC, datetime

from app import batch_jobs
from app.autofix import store
from app.autofix.models import FixJob, FixQueue, Passage, ProposeAllResult, QueueItem
from app.autofix.propose import book_prefix, call_args, prepare, propose, store_result
from app.chapters import issues as chapter_issues
from app.costs.tracker import usage_context
from app.db import row_to_dict
from app.errors import AppError, bad_request, conflict
from app.llm import client as llm
from app.llm.tasks import error_code
from app.projects import store as projects
from app.projects.db import connect

TABLE = "autofix_jobs"
BATCH_FROM = 5
BUDGET_EXCEEDED = "costs.budget_exceeded"
# Proposals worth (re)proposing: none yet, or one the text has moved past
_PROPOSABLE = (None, "stale")


def _job(row) -> FixJob:
    data = row_to_dict(row, json_fields=("states", "errors", "counts"))
    del data["items"]  # Located passages, only needed internally
    return FixJob.model_validate(data)


def latest_job(slug: str) -> FixJob | None:
    row = batch_jobs.latest_row(slug, TABLE)
    return _job(row) if row else None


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
    candidates = [i.issue_id for i in items if i.fix_status in _PROPOSABLE and not i.queued]
    return FixQueue(items=items, candidates=candidates, batch_from=BATCH_FROM, job=job)


def candidates(slug: str) -> list[int]:
    return get_queue(slug).candidates


def propose_all(slug: str) -> ProposeAllResult:
    project = projects.get_project(slug)
    projects.require_original(project, "autofix.translation")
    queue = get_queue(slug)
    if queue.job and queue.job.status == "in_progress":
        raise conflict("autofix.job_running")
    if not queue.candidates:
        raise bad_request("autofix.nothing_to_propose")
    prefix = book_prefix(slug, project.language)
    if len(queue.candidates) < BATCH_FROM:
        return _immediate(slug, queue.candidates, prefix)
    return _batch(slug, queue.candidates, prefix)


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


def _batch(slug: str, ids: list[int], prefix: str) -> ProposeAllResult:
    requests, items, failed = [], {}, {}
    for issue_id in ids:
        try:
            project, issue, passages, bases = prepare(slug, issue_id)
        except AppError as exc:
            failed[issue_id] = _failed(exc)
            continue
        requests.append(
            llm.batch_request(
                f"issue-{issue_id}",
                max_tokens=16000,
                **call_args(slug, project, issue, passages, prefix=prefix),
            )
        )
        items[issue_id] = {
            "passages": [p.model_dump() for p in passages],
            "bases": bases,
        }
    if not requests:
        return ProposeAllResult(mode="batch", proposed=[], failed=failed, job=None)
    batch_id = llm.batch_submit(requests)
    states = {i: "pending" for i in items} | {i: "failed" for i in failed}
    with connect(slug) as conn:
        conn.execute(
            "INSERT INTO autofix_jobs (batch_id, status, items, states, errors, created_at)"
            " VALUES (?, 'in_progress', ?, ?, ?, ?)",
            (
                batch_id,
                json.dumps(items, ensure_ascii=False),
                json.dumps(states),
                json.dumps(failed),
                datetime.now(UTC).isoformat(),
            ),
        )
    return ProposeAllResult(mode="batch", proposed=[], failed=failed, job=latest_job(slug))


def poll(slug: str) -> FixJob | None:
    """Query the running batch; when it has ended, store its proposals."""
    row = batch_jobs.latest_row(slug, TABLE)
    if row is None or row["status"] == "ended":
        return _job(row) if row else None
    with batch_jobs.claimed(slug, TABLE, row["id"]) as mine:
        if mine:
            _apply(slug, row)
    return latest_job(slug)


def _apply(slug: str, row) -> None:
    job = _job(row)
    with usage_context(action="autofix_propose"):
        info = llm.batch_poll(job.batch_id)
    states, errors = dict(job.states), dict(job.errors)
    if info["status"] == "ended":
        items = json.loads(row["items"])
        latest = store.latest_by_issue(slug)
        results = info.get("results", {})
        for key, item in items.items():
            issue_id = int(key)
            states[issue_id], error = _take_over(
                slug, issue_id, item, results.get(f"issue-{key}"), job, latest
            )
            if error:
                errors[issue_id] = error
    with connect(slug) as conn:
        conn.execute(
            "UPDATE autofix_jobs SET status = ?, states = ?, errors = ?, counts = ?,"
            " finished_at = ? WHERE id = ?",
            (
                info["status"],
                json.dumps(states),
                json.dumps(errors),
                json.dumps(info.get("counts", {})),
                datetime.now(UTC).isoformat() if info["status"] == "ended" else None,
                job.id,
            ),
        )


def _take_over(slug, issue_id, item, outcome, job, latest) -> tuple[str, str]:
    """(state, error code) of one finding when the batch has ended."""
    try:
        issue = chapter_issues.get_issue(slug, issue_id)
    except AppError:
        issue = None  # Replaced by a later review
    newer = issue_id in latest and latest[issue_id][1] > job.created_at.isoformat()
    if issue is None or issue.status != "open" or newer:
        return "skipped", ""
    if not outcome or not outcome.get("ok"):
        return "failed", (outcome or {}).get("error", "batch.missing")
    passages = [Passage.model_validate(p) for p in item["passages"]]
    bases = {int(k): v for k, v in item["bases"].items()}
    try:
        store_result(slug, issue_id, "", passages, bases, json.loads(outcome["text"]))
    except AppError as exc:
        return "failed", error_code(exc)
    except ValueError:
        return "failed", "llm.invalid_json"
    return "done", ""
