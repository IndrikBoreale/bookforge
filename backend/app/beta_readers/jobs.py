"""The beta reading run as a job (table `beta_jobs`), following the batch translation.

`start` submits phase A (missing recaps) or, when every recap is cached, phase B. Each
`poll` (the `GET run` route) advances the job: A -> B -> C. Results of a finished batch are
stored before the next phase is submitted, so a failed submit (e.g. the budget) only repeats
the submit on the next poll and never books a batch twice. A claim keeps two concurrent polls
from advancing the same job. Phase C (the report) runs in a background thread that holds the
claim, so the polls return at once while it is built.
"""

import logging

from app import batch_jobs
from app.activity import service as activity
from app.beta_readers import reading, report, store
from app.beta_readers import reading_store as saved
from app.beta_readers.models import BetaJob, ModelChoice, Persona, RunRequest
from app.clock import now_iso
from app.config import get_settings
from app.costs.tracker import usage_context
from app.errors import AppError, bad_request
from app.jobs import threads
from app.jobs.registry import Entry, register_kind
from app.jobs.sources import batch_entry, polled
from app.llm import batch_calls
from app.llm import client as llm
from app.projects import store as projects

log = logging.getLogger(__name__)

ACTION = "beta_readers"
TABLE = "beta_jobs"
_JSON = ("chapters", "personas", "states", "errors", "counts", "hashes")


def model_id(choice: ModelChoice) -> str:
    settings = get_settings()
    return {
        "sonnet": settings.bookforge_model_review,
        "opus": settings.bookforge_model_analysis,
        "haiku": settings.bookforge_model_fast,
    }[choice]


def active_personas(slug: str, ids: list[int] | None = None) -> list[Persona]:
    personas = store.list_personas(slug)
    if ids is None:
        return [p for p in personas if p.active]
    by_id = {p.id: p for p in personas}
    return [by_id[i] for i in ids if i in by_id]


def select_chapters(book: reading.Book, request: RunRequest) -> list[int]:
    numbers = book.numbers
    return numbers[: request.sample] if request.scope == "sample" else numbers


def needed_recaps(book: reading.Book, selected: list[int]) -> list[int]:
    """Recaps the reader memory needs: approved chapters before the last selected one."""
    last = max(selected, default=0)
    return [n for n in book.numbers if n < last]


JOBS = batch_jobs.BatchJob(TABLE, BetaJob, _JSON)
_row = JOBS.row
_update = JOBS.update


def latest_job(slug: str) -> BetaJob | None:
    return JOBS.latest(slug)


def _submit_recaps(project, book: reading.Book, numbers: list[int], model: str):
    """(batch id or None, {chapter: text hash}) for the recaps not cached yet."""
    cached = saved.get_recaps(project.slug, {n: book.hashes[n] for n in numbers})
    missing = [n for n in numbers if n not in cached]
    if not missing:
        return None, {}
    requests = [reading.recap_request(project, book, n, model) for n in missing]
    return llm.batch_submit(requests), {str(n): book.hashes[n] for n in missing}


def plan_reactions(slug: str, job: dict, recaps: dict[int, str] | None = None):
    """(system prompt, [(chapter, prompt, input hash, text hash)], reused chapters) of phase B.
    recaps: the reader memory; by default the cached recaps."""
    project = projects.get_project(slug)
    book = reading.approved_book(slug)
    personas = active_personas(slug, job["personas"])
    numbers = [n for n in job["chapters"] if n in book.texts]
    if recaps is None:
        needed = needed_recaps(book, numbers)
        recaps = saved.get_recaps(slug, {n: book.hashes[n] for n in needed})
    key = reading.persona_key(personas)
    planned, reused = [], []
    for n in numbers:
        input_hash = reading.input_hash(book, n, recaps, key, job["model"])
        stored = saved.reaction_hashes(slug, n)
        if job["scope"] == "changed" and all(stored.get(p.id) == input_hash for p in personas):
            reused.append(n)
            continue
        prompt = reading.reaction_prompt(project, book, n, recaps)
        planned.append((n, prompt, input_hash, book.hashes[n]))
    return reading.system_prompt(project, personas), planned, reused


def _submit_reactions(slug: str, job: dict):
    """(batch id or None, states, {chapter: [input hash, text hash]}) for phase B."""
    system, planned, reused = plan_reactions(slug, job)
    states = {str(n): "reused" for n in reused}
    states |= {str(n): "pending" for n, *_ in planned}
    hashes = {str(n): [input_hash, text_hash] for n, _, input_hash, text_hash in planned}
    requests = [
        reading.reaction_request(system, prompt, n, job["model"]) for n, prompt, *_ in planned
    ]
    batch_id = llm.batch_submit(requests) if requests else None
    return batch_id, states, hashes


def start(slug: str, request: RunRequest) -> BetaJob:
    projects.get_project(slug)
    with JOBS.starting(slug, "beta.job_running"):
        return _start(slug, request)


def _resumed(slug: str, draft: dict, book: reading.Book) -> bool:
    """Whether the last run had lost its batch, but goes on as the API has it now: only for the
    same run (`draft`) of the same texts and, in phase B, the same readers."""
    job = _row(slug)
    if (
        job is None
        or job["status"] != "failed"
        or job["errors"].get("report") not in batch_calls.LOST
    ):
        return False
    if any(job[name] != value for name, value in draft.items()):
        return False
    if job["phase"] == "reactions":
        _system, planned, _reused = plan_reactions(slug, job)
        now = {str(n): [input_hash, text_hash] for n, _, input_hash, text_hash in planned}
        same = now == job["hashes"].get("reactions")
    else:
        recaps = job["hashes"].get("recaps", {})
        same = all(book.hashes.get(int(n)) == text for n, text in recaps.items())
    if not same:
        return False
    errors = {k: v for k, v in job["errors"].items() if k != "report"}
    return JOBS.resume(slug, job["id"], job["batch_id"], errors=errors)


def _start(slug: str, request: RunRequest) -> BetaJob:
    project = projects.get_project(slug)
    personas = active_personas(slug)
    if not personas:
        raise bad_request("beta.no_personas")
    book = reading.approved_book(slug)
    selected = select_chapters(book, request)
    if not selected:
        raise bad_request("beta.no_chapters")
    model = model_id(request.model)
    draft = {
        "scope": request.scope,
        "model": model,
        "chapters": selected,
        "personas": [p.id for p in personas],
    }
    if _resumed(slug, draft, book):
        return latest_job(slug)
    with usage_context(action=ACTION):
        batch_id, recap_hashes = _submit_recaps(project, book, needed_recaps(book, selected), model)
        if batch_id:
            phase, states, hashes = "recaps", {}, {"recaps": recap_hashes}
        else:
            batch_id, states, reaction_hashes = _submit_reactions(slug, draft)
            phase, hashes = ("reactions" if batch_id else "report"), {"reactions": reaction_hashes}
    JOBS.insert(slug, phase=phase, batch_id=batch_id, states=states, hashes=hashes, **draft)
    return latest_job(slug)


def poll(slug: str) -> BetaJob | None:
    """Advance the latest job as far as possible and return its status."""
    projects.get_project(slug)
    job = latest_job(slug)
    if job is None or job.status != "in_progress":
        return job
    mine = batch_jobs.claim(slug, TABLE, job.id)
    if mine is None:
        return job  # another poll or the report thread holds the job
    try:
        with usage_context(action=ACTION):
            report_due = _advance_or_give_up(slug, job.id)
        if report_due:  # the report thread takes over the claim and releases it
            threads.spawn(lambda: _build_report(slug, job.id, mine), name="beta-report")
    except BaseException:
        batch_jobs.release(slug, TABLE, job.id, mine)
        raise
    if not report_due:
        batch_jobs.release(slug, TABLE, job.id, mine)
    return latest_job(slug)


def _advance_or_give_up(slug: str, job_id: int) -> bool:
    """`_advance`; a run whose batch the API has lost ends as failed (phase and batch stay)."""
    try:
        return _advance(slug, job_id)
    except AppError as exc:
        if not batch_calls.is_lost(exc):
            raise
        code = exc.detail["code"]
        log.warning("The batch of a beta reading run of %s is lost: %s", slug, code)
        JOBS.close(slug, job_id, "failed", errors={**_row(slug, job_id)["errors"], "report": code})
        return False


def _build_report(slug: str, job_id: int, mine: str) -> None:
    """Phase C in a background thread; it holds the poll's claim until it is done, so the
    polls return at once. A failure ends the job instead of retrying a paid call per poll."""
    try:
        with usage_context(project=slug, action=ACTION):
            _finish(slug, _row(slug, job_id))
    except Exception as exc:
        if isinstance(exc, AppError):
            error = exc.detail if exc.detail["params"] else exc.detail["code"]
        else:
            log.exception("Beta report of %s failed", slug)
            error = "beta.report_failed"
        errors = {**_row(slug, job_id)["errors"], "report": error}
        _update(slug, job_id, status="failed", errors=errors, finished_at=now_iso())
    finally:
        batch_jobs.release(slug, TABLE, job_id, mine)


def _store_recaps(slug: str, job: dict, results: dict) -> dict[str, str]:
    errors = dict(job["errors"])
    for key, text_hash in job["hashes"].get("recaps", {}).items():
        try:
            recap = reading.parse_recap(results.get(f"ch-{key}", {}))
            saved.save_recap(slug, int(key), text_hash, recap)
        except AppError as exc:
            errors[f"recap-{key}"] = exc.detail["code"]
    return errors


def _store_reactions(slug: str, job: dict, results: dict) -> tuple[dict, dict]:
    book = reading.approved_book(slug)
    states, errors = dict(job["states"]), dict(job["errors"])
    for key, (input_hash, text_hash) in job["hashes"].get("reactions", {}).items():
        n = int(key)
        try:
            text = book.texts.get(n) or ""
            reactions = reading.parse_reactions(results.get(f"ch-{n}", {}), text, job["personas"])
            saved.save_reactions(
                slug,
                n,
                reactions,
                input_hash=input_hash,
                text_hash=text_hash,
                job_id=job["id"],
                model=job["model"],
            )
            states[key] = "done"
        except AppError as exc:
            states[key] = "failed"
            errors[key] = exc.detail["code"]
    return states, errors


def _request_now(slug: str, job: dict, custom_id: str) -> dict | None:
    """The request of the job's current phase for one chapter, as it would be made now."""
    n = int(custom_id.removeprefix("ch-"))
    if job["phase"] == "recaps":
        project, book = projects.get_project(slug), reading.approved_book(slug)
        return reading.recap_request(project, book, n, job["model"])
    system, planned, _reused = plan_reactions(slug, job)
    prompts = {number: prompt for number, prompt, *_ in planned}
    if n not in prompts:
        return None
    return reading.reaction_request(system, prompts[n], n, job["model"])


def _advance(slug: str, job_id: int) -> bool:
    """Advance the batch phases; True when the report (phase C) is due."""
    while True:
        job = _row(slug, job_id)
        phase, batch_id = job["phase"], job["batch_id"]
        if phase == "reactions" and batch_id is None:
            batch_id, states, hashes = _submit_reactions(slug, job)
            fields = {"batch_id": batch_id, "states": states, "counts": {}}
            hashes = {**job["hashes"], "reactions": hashes}
            _update(
                slug, job_id, **fields, hashes=hashes, phase="reactions" if batch_id else "report"
            )
            if batch_id:
                return
            continue
        if phase in ("recaps", "reactions"):
            info = llm.batch_poll(batch_id, lambda cid, job=job: _request_now(slug, job, cid))
            if info["status"] != "ended":
                _update(slug, job_id, counts=info.get("counts", {}))
                return False
            results = info.get("results", {})
            if phase == "recaps":
                errors = _store_recaps(slug, job, results)
                _update(slug, job_id, errors=errors, phase="reactions", batch_id=None, counts={})
            else:
                states, errors = _store_reactions(slug, job, results)
                _update(slug, job_id, states=states, errors=errors, phase="report", counts={})
            llm.batch_done(batch_id)
            continue
        return phase == "report"


def _finish(slug: str, job: dict) -> None:
    read = [int(k) for k, state in job["states"].items() if state in ("done", "reused")]
    if not read:
        errors = {**job["errors"], "report": "beta.no_reactions"}
        _update(slug, job["id"], status="failed", errors=errors, finished_at=now_iso())
        return
    report.build(slug, job["id"], job["model"], sorted(read), job["personas"])
    _update(slug, job["id"], status="ended", phase="done", finished_at=now_iso())
    activity.record(slug, "beta_report_done", count=len(read))


def _listed(project) -> list[Entry]:
    job = polled("beta_readers", project.slug, ACTION, poll, latest_job)
    counts = (job.counts or {}) if job else {}
    done = counts.get("succeeded", 0) + counts.get("errored", 0)
    return batch_entry(job, done, sum(counts.values()), phase=job.phase if job else None)


register_kind("beta_readers", _listed, link=lambda slug, e: f"/projects/{slug}/beta-readers")
