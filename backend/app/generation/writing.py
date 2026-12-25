"""Claude writes a chapter text (draft, rewrite, fix, expansion) in a thread of its own, and pages
only follow it (#439): leaving, reloading or closing one changes nothing, one that comes later
gets everything so far and then follows live.

A `Run` holds the chapter (`pipeline.claim_chapter`) from its start until its outcome is on disk.
Only `cancel` ends it early, and only until the text is about to be stored.

`jobs/writing.json` keeps the runs whose end the author has to learn of: a running one, which reads
as interrupted once no thread works on it any more (the app was restarted; it is not resumed on its
own, that would spend money), and a failed one until a newer text, a new start or `forget`."""

import logging
import threading
from collections.abc import Collection, Generator, Iterator
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import UTC, datetime

from pydantic import BaseModel

from app.chapters import store as chapters
from app.chapters.models import DraftPhase, Unfinished
from app.costs import tracker
from app.errors import AppError, conflict
from app.generation import pipeline
from app.generation.pipeline import ALIVE, Order, _event
from app.hooks import on_chapter_deleted
from app.jobs import threads
from app.jobs.models import JobStatus
from app.jobs.registry import Entry, register_kind
from app.jobs.sources import recent
from app.jsonfile import JsonDoc
from app.projects import store as projects

log = logging.getLogger(__name__)

# From here on the text gets stored: too late to cancel
STORING: tuple[DraftPhase, ...] = ("saving", "extracting")
# How often a page that follows shows a sign of life; also how long it takes to notice that it left
ALIVE_EVERY = 0.5


class Record(BaseModel):
    chapter: int
    status: JobStatus = "running"
    phase: DraftPhase | None = None
    started_at: datetime
    finished_at: datetime | None = None
    stored: bool = False
    error: dict | None = None


class Run:
    def __init__(self, slug: str, number: int) -> None:
        self.slug, self.number = slug, number
        self.record = Record(chapter=number, started_at=datetime.now(UTC))
        self.cancelled = False
        # Its outcome is recorded and its chapter free
        self.closed = False
        self._events: list[dict] = [
            {"type": "started", "at": self.record.started_at.isoformat()},
        ]
        self._changed = threading.Condition()

    def add(self, event: dict | None) -> bool:
        """The next event (None: Claude is silent); False once the author cancelled."""
        with self._changed:
            if self.cancelled:
                return False
            if event is not None:
                if event["type"] == "phase":
                    self.record.phase = event["phase"]
                self._events.append(event)
                self._changed.notify_all()
            return True

    @property
    def cancellable(self) -> bool:
        running = self.record.status == "running"
        return running and not self.cancelled and self.record.phase not in STORING

    def cancel(self) -> None:
        # The same lock as `add`: either the phase "saving" comes first or the cancel, never both
        with self._changed:
            if self.record.status != "running":
                raise conflict("chapter.not_writing", number=self.number)
            if self.record.phase in STORING:
                raise conflict("chapter.text_stored", number=self.number)
            self.cancelled = True

    def settle(self, end: dict) -> dict:
        """Decides how the run ended; returns the last event."""
        with self._changed:
            if self.cancelled:
                end = {"type": "cancelled"}
            self.record.status = {"done": "done", "cancelled": "cancelled"}.get(
                end["type"], "failed"
            )
            if self.record.status == "failed":
                self.record.error = {"code": end["code"], "params": end["params"]}
            self.record.finished_at = datetime.now(UTC)
            return end

    def close(self, end: dict) -> None:
        with self._changed:
            self._events.append(end)
            self.closed = True
            self._changed.notify_all()

    def follow(self) -> Generator[str]:
        """Server-sent events: everything so far, then live. Closing it only stops following."""
        seen = 0
        while True:
            with self._changed:
                if seen == len(self._events):
                    self._changed.wait(ALIVE_EVERY)
                new, closed = self._events[seen:], self.closed
            seen += len(new)
            if not new:
                yield ALIVE
            for event in _joined(new):
                yield _event(event)
            if closed:
                return


def _joined(events: list[dict]) -> Generator[dict]:
    """The events with pieces of text that follow each other as one."""
    text = ""
    for event in events:
        if event["type"] == "text":
            text += event["text"]
            continue
        if text:
            yield {"type": "text", "text": text}
            text = ""
        yield event
    if text:
        yield {"type": "text", "text": text}


# The last run of each chapter, key (slug, number); ended ones as long as the job list shows them
RUNS: dict[tuple[str, int], Run] = {}
# Held while a run starts, and by what must not meet one (`none_running`)
_starting = threading.RLock()


# --- Start, follow, cancel -------------------------------------------------------------


def stream_draft(
    slug: str, number: int, feedback: str = "", exclude: Collection[str] = ()
) -> Generator[str]:
    """Starts a draft, or a rewrite with `feedback`; see `Run.follow` for the events."""
    return _start(Order(slug, number, feedback, exclude=exclude))


def stream_fix(slug: str, number: int, issue_id: int, choice: str = "") -> Generator[str]:
    return _start(Order(slug, number, choice, issue_id=issue_id))


def stream_expand(slug: str, number: int) -> Generator[str]:
    return _start(Order(slug, number, expand=True))


def _refused(exc: AppError) -> Generator[str]:
    yield _event({"type": "error", **exc.detail})


def _start(order: Order) -> Generator[str]:
    with _starting:
        return _start_locked(order)


def _start_locked(order: Order) -> Generator[str]:
    slug, number = order.slug, order.number
    ctx = replace(tracker.current(), project=slug, chapter=number)
    try:
        # First, so the gates see what an earlier run stored: no second paid text for one order
        pipeline.claim_chapter(slug, number, "draft")
    except AppError as exc:
        return _refused(exc)
    # A page that joins from here on must not get the end of the run before
    RUNS.pop((slug, number), None)
    run = None
    try:
        order = pipeline.prepare(order)
        tracker.check_budget(ctx)
        run = Run(slug, number)
        for key, old in list(RUNS.items()):
            if old.closed and not recent(old.record.status, old.record.finished_at):
                RUNS.pop(key, None)
        RUNS[slug, number] = run
        record(run)
        # A thread starts with an empty context: what the costs are booked to goes along
        threads.spawn(lambda: _work(run, order, ctx), name="writing")
    except BaseException as exc:
        try:
            if run is not None:
                _forget(slug, number)
        finally:
            pipeline.release_chapter(slug, number)
        if isinstance(exc, AppError):
            return _refused(exc)
        raise
    return run.follow()


def _work(run: Run, order: Order, ctx: tracker.UsageContext) -> None:
    end = {"type": "error", "code": "unknown", "params": {}}
    try:
        with tracker.usage_context(ctx), closing(pipeline.write_text(order)) as events:
            for event in events:
                if event is not None and event["type"] in ("done", "error"):
                    end = event
                elif not run.add(event):
                    break  # Closing the events hangs up on Claude and books the usage so far
    except Exception:
        log.exception("Writing chapter %s of %s failed", run.number, run.slug)
    finally:
        end = run.settle(end)
        record(run)  # Before the chapter is free: its next page load says how it ended
        pipeline.release_chapter(run.slug, run.number)
        # Last: who hears of the end may start again at once
        run.close(end)


def _run(slug: str, number: int) -> Run:
    run = RUNS.get((slug, number))
    ended = run is not None and run.closed
    if run is None or (ended and not recent(run.record.status, run.record.finished_at)):
        raise conflict("chapter.not_writing", number=number)
    return run


def join(slug: str, number: int) -> Generator[str]:
    """Follows the run of the chapter; one that ended meanwhile still tells how."""
    return _run(slug, number).follow()


def cancel(slug: str, number: int) -> None:
    _run(slug, number).cancel()


def require_none(slug: str, number: int | None = None) -> None:
    """Refuses what would take a chapter away while its text is written (default: any chapter)."""
    for run in list(RUNS.values()):
        if run.slug == slug and number in (None, run.number) and not run.closed:
            raise conflict("chapter.busy", number=run.number)


@contextmanager
def none_running(slug: str, number: int | None = None) -> Iterator[None]:
    """`require_none`, and nothing starts within the block either."""
    with _starting:
        require_none(slug, number)
        yield


# --- What the author has to learn of -----------------------------------------------------


class Records(BaseModel):
    runs: dict[int, Record] = {}


_doc = JsonDoc(lambda slug: projects.project_dir(slug) / "jobs" / "writing.json", Records, Records)
_lock = threading.Lock()


def _stored(slug: str, entry: Record) -> bool:
    return any(
        v.kind in ("generated", "regenerated") and v.created_at >= entry.started_at
        for v in chapters.list_versions(slug, entry.chapter)
    )


def record(run: Run) -> None:
    """Keeps a running or failed run on disk; a failed write never stops it."""
    try:
        with _lock:
            stored = _doc.load(run.slug)
            stored.runs.pop(run.number, None)
            if run.record.status in ("running", "failed"):
                run.record.stored = _stored(run.slug, run.record)
                stored.runs[run.number] = run.record
            _doc.save(run.slug, stored)
    except Exception:
        log.warning("Recording the writing of %s failed", run.slug, exc_info=True)


def _load(slug: str) -> dict[int, Record]:
    """The recorded runs; those a restart ended are recorded as such once."""
    with _lock:
        stored = _doc.load(slug)
        ended = []
        for number, entry in stored.runs.items():
            run = RUNS.get((slug, number))
            if entry.status == "running" and (run is None or run.closed):
                entry.status, entry.finished_at = "interrupted", datetime.now(UTC)
                entry.stored = _stored(slug, entry)
                ended.append(number)
        if ended:
            try:
                _doc.save(slug, stored)
            except OSError:
                log.warning("Recording the interrupted writing of %s failed", slug)
    return stored.runs


def unfinished(slug: str, number: int) -> Unfinished | None:
    """How the last run ended if the author has to learn of it: until a newer text is there."""
    entry = _load(slug).get(number)
    if entry is None or entry.status == "running" or entry.finished_at is None:
        return None
    versions = chapters.list_versions(slug, number)
    if versions and versions[0].created_at > entry.finished_at:
        return None
    return Unfinished(status=entry.status, stored=entry.stored, error=entry.error)


@on_chapter_deleted
def forget(slug: str, number: int) -> None:
    """The author has seen how the last run ended, or its chapter is gone."""
    with none_running(slug, number):
        _forget(slug, number)


def _forget(slug: str, number: int) -> None:
    RUNS.pop((slug, number), None)
    with _lock:
        stored = _doc.load(slug)
        if stored.runs.pop(number, None):
            _doc.save(slug, stored)


# --- Job list ---------------------------------------------------------------------------


def _listed(project) -> list[Entry]:
    runs = {run.number: run for run in list(RUNS.values()) if run.slug == project.slug}
    records = _load(project.slug) | {number: run.record for number, run in runs.items()}
    return [
        Entry(
            run=f"{number}:{entry.started_at.isoformat()}",
            status=entry.status,
            started_at=entry.started_at,
            finished_at=entry.finished_at,
            phase=entry.phase,
            chapter=number,
            cancellable=number in runs and runs[number].cancellable,
        )
        for number, entry in records.items()
    ]


register_kind(
    "writing",
    _listed,
    link=lambda slug, e: f"/projects/{slug}/chapters/{e.chapter}",
    cancel=lambda slug, e: f"/api/projects/{slug}/chapters/{e.chapter}/writing/cancel",
)
