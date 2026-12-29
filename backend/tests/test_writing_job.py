"""Claude writes a chapter in the background, pages only follow it (#439): a page that goes away
costs nothing, one that comes finds everything so far, and only the author's cancel ends it."""

import pytest

from app.chapters import issues
from app.chapters import store as chapters
from app.db import connect as connect_global
from app.errors import AppError
from app.generation import pipeline, writing
from app.jobs import threads
from app.llm import client as llm
from app.variants.idle import require_idle
from tests.helpers.chapters import FakeClaude, draft, sse
from tests.helpers.threads import PATIENCE
from tests.helpers.writing import FIRST, REST, PausedClaude, events, until, wait_until_free
from tests.workflow import accept, ready_to_write

TEXT = FIRST + REST


@pytest.fixture
def chapter(client, book, claude):
    """Chapter 1, ready to be written."""
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht"})
    ready_to_write(client, book, 1)
    return f"/api/projects/{book}/chapters/1"


@pytest.fixture
def paused(book, chapter):
    claude = PausedClaude().install()
    yield claude
    claude.finish.set()
    claude.extract.set()
    wait_until_free(book, 1)  # The next test uses the same slug


def listed(client) -> list[dict]:
    return [j for j in client.get("/api/jobs").json()["jobs"] if j["kind"] == "writing"]


def add_issue(slug: str) -> int:
    found = ("review", [1], "contradiction", "high", "", "Die Lampe ist elektrisch.", "", "f1")
    return issues.add_issue(slug, *found).id


def start(client, slug: str, kind: str):
    """Starts one of the four ways to have a chapter written; returns what its page follows."""
    if kind == "draft":
        return writing.stream_draft(slug, 1)
    draft_with, stream = FakeClaude(), llm._stream_llm
    llm.set_stream_llm(draft_with.stream)
    draft(client, slug, 1)
    llm.set_stream_llm(stream)
    if kind == "rewrite":
        return writing.stream_draft(slug, 1, "Mehr Spannung")
    if kind == "fix":
        return writing.stream_fix(slug, 1, add_issue(slug))
    client.patch(f"/api/projects/{slug}", json={"length": {"chapter_words_min": 4000}})
    return writing.stream_expand(slug, 1)


KINDS = ["draft", "rewrite", "fix", "expand"]


@pytest.mark.parametrize("kind", KINDS)
def test_a_page_that_leaves_does_not_stop_claude(client, book, chapter, paused, kind):
    page = start(client, book, kind)
    versions = client.get(chapter).json()["version_count"]
    until(events(page), "text", text=FIRST)
    page.close()

    busy = client.get(chapter).json()
    assert (busy["running"], busy["version_count"]) == ("draft", versions)
    paused.finish.set()
    wait_until_free(book, 1)
    detail = client.get(chapter).json()
    assert (detail["content"], detail["version_count"]) == (TEXT, versions + 1)
    assert (detail["running"], detail["unfinished"]) == (None, None)
    assert [e["name"] for e in detail["proposed_entities"]] == ["Jonas Brekke", "Skarvik"]
    assert len(paused.stream_calls) == 1
    if kind == "fix":
        assert issues.list_issues(book)[0].status == "fixed"


@pytest.mark.parametrize("kind", KINDS)
def test_cancel_stops_claude_and_stores_nothing(client, book, chapter, paused, kind):
    page = events(start(client, book, kind))
    before = client.get(chapter).json()
    until(page, "text")
    assert client.post(f"{chapter}/writing/cancel").status_code == 204
    until(page, "cancelled")
    assert paused.ended.is_set()
    # The chapter is free before its page hears of the end, so it can start again at once
    assert client.get(chapter).json() == {**before, "running": None}
    again = client.post(f"{chapter}/writing/cancel").json()["detail"]
    assert again["code"] == "chapter.not_writing"


def test_cancel_while_claude_is_silent(client, book, chapter):
    claude = PausedClaude(silent=True).install()
    page = events(writing.stream_draft(book, 1))
    until(page, "phase", phase="writing")
    assert claude.asked.wait(PATIENCE)
    client.post(f"{chapter}/writing/cancel")
    assert [e["type"] for e in page] == ["cancelled"]
    assert claude.ended.is_set()
    assert client.get(chapter).json()["version_count"] == 0


def test_a_cancel_before_claude_is_asked_costs_nothing(client, book, chapter, monkeypatch):
    claude, parts = PausedClaude().install(), pipeline.draft_parts

    def cancelled_meanwhile(*args):
        writing.cancel(book, 1)
        return parts(*args)

    monkeypatch.setattr(pipeline, "draft_parts", cancelled_meanwhile)
    until(events(writing.stream_draft(book, 1)), "cancelled")
    assert claude.stream_calls == [] and not claude.asked.is_set()


def test_a_stored_text_cannot_be_cancelled(client, book, chapter, paused):
    """Its names are still searched for: the version is there, and the author learns that."""
    paused.extract.clear()
    paused.finish.set()
    page = events(writing.stream_draft(book, 1))
    until(page, "phase", phase="extracting")
    assert paused.extracting.wait(PATIENCE)
    refused = client.post(f"{chapter}/writing/cancel")
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "chapter.text_stored")
    [job] = listed(client)
    assert (job["phase"], job["cancel_path"]) == ("extracting", None)
    paused.extract.set()
    done = until(page, "done")[-1]
    assert (done["chapter"]["content"], done["chapter"]["running"]) == (TEXT, None)


def test_a_page_that_joins_gets_everything_so_far_and_then_follows(client, book, chapter, paused):
    first = events(writing.stream_draft(book, 1))
    until(first, "text", text=FIRST)
    second = events(writing.join(book, 1))
    started = until(second, "text", text=FIRST)
    assert [e["type"] for e in started] == ["started", "phase", "phase", "text"]
    [job] = listed(client)
    assert started[0]["at"] == job["started_at"].replace("Z", "+00:00")
    paused.finish.set()
    ends = [until(page, "done") for page in (first, second)]
    assert ends[0] == ends[1]
    # Too late to follow: the page finds the result all the same, exactly once
    late = sse(client.get(f"{chapter}/writing"))
    assert [e["text"] for e in late if e["type"] == "text"] == [TEXT]
    assert late[-1] == ends[0][-1]


def test_nothing_to_join(client, chapter):
    refused = client.get(f"{chapter}/writing")
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "chapter.not_writing")


def test_a_second_start_is_refused_and_claude_is_asked_once(client, book, chapter, paused):
    page = events(writing.stream_draft(book, 1))
    until(page, "text")
    [refused] = sse(client.post(f"{chapter}/draft", json={}))
    assert (refused["type"], refused["code"]) == ("error", "chapter.busy")
    paused.finish.set()
    until(page, "done")
    assert len(paused.stream_calls) == 1


def test_the_job_list_shows_the_writing_and_variants_wait_for_it(client, book, chapter, paused):
    page = events(writing.stream_draft(book, 1))
    until(page, "text")
    [job] = listed(client)
    assert (job["kind"], job["chapter"], job["status"]) == ("writing", 1, "running")
    assert (job["phase"], job["link"]) == ("writing", f"/projects/{book}/chapters/1")
    with pytest.raises(AppError) as refused:
        require_idle(book)
    assert refused.value.detail["code"] == "variants.job_running"
    assert client.post(job["cancel_path"]).status_code == 204
    until(page, "cancelled")
    require_idle(book)
    [job] = listed(client)
    assert (job["status"], job["cancel_path"]) == ("cancelled", None)


def test_costs_go_to_the_chapter_and_the_budget_is_asked_before(client, book, chapter):
    llm.set_stream_llm(_booking)
    draft(client, book, 1)
    with connect_global() as conn:
        rows = conn.execute("SELECT project, chapter, action FROM llm_usage").fetchall()
    assert [tuple(row) for row in rows] == [(book, 1, "draft")]

    client.put(f"/api/projects/{book}/costs/budget", json={"limit_usd": 0.001})
    [refused] = sse(client.post(f"{chapter}/draft", json={}))
    assert refused["code"] == "costs.budget_exceeded"
    assert client.get(chapter).json()["unfinished"] is None  # Nothing had begun
    confirmed = {"X-BookForge-Budget-Confirmed": "1"}
    assert sse(client.post(f"{chapter}/draft", json={}, headers=confirmed))[-1]["type"] == "done"


def _booking(**kwargs):
    yield TEXT
    llm.report_usage(kwargs["model"], {"input_tokens": 10_000, "output_tokens": 10_000})


@pytest.mark.parametrize("action", ["delete", "reopen", "plan/reopen", "restore"])
def test_what_would_take_the_chapter_away_waits(client, book, chapter, paused, action):
    if action == "restore":
        backup = client.post(f"/api/projects/{book}/backups").json()["name"]
    page = events(writing.stream_draft(book, 1))
    until(page, "text")
    if action == "delete":
        refused = client.delete(chapter)
    elif action == "restore":
        url = f"/api/projects/{book}/backups/{backup}/restore"
        refused = client.post(url, json={"mode": "replace"})
    else:
        refused = client.post(f"{chapter}/{action}")
    assert (refused.status_code, refused.json()["detail"]["code"]) == (409, "chapter.busy")
    paused.finish.set()
    until(page, "done")
    assert client.get(chapter).json()["content"] == TEXT


# --- Ends the author did not see ------------------------------------------------------


def test_a_failure_waits_for_the_author(client, book, chapter, monkeypatch):
    def overloaded(**kwargs):
        yield FIRST
        raise AppError(503, "llm.overloaded")

    llm.set_stream_llm(overloaded)
    page = writing.stream_draft(book, 1)
    page.close()
    wait_until_free(book, 1)
    unfinished = client.get(chapter).json()["unfinished"]
    error = {"code": "llm.overloaded", "params": {}}
    assert unfinished == {"status": "failed", "stored": False, "error": error}
    writing.RUNS.clear()  # Also after a restart
    assert client.get(chapter).json()["unfinished"] == unfinished

    assert client.delete(f"{chapter}/writing").status_code == 204
    assert client.get(chapter).json()["unfinished"] is None


def test_a_failure_after_the_text_was_stored_says_so(client, book, chapter, claude, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(pipeline.activity, "record", fail)
    until(events(writing.stream_draft(book, 1)), "error")
    detail = client.get(chapter).json()
    assert (detail["version_count"], detail["unfinished"]["stored"]) == (1, True)


def restart(slug: str, phase: str) -> None:
    """What a restart in this phase leaves behind: the record of a run that nobody works on."""
    run = writing.Run(slug, 1)
    run.add({"type": "phase", "phase": phase})
    writing.record(run)


@pytest.mark.parametrize("stored", [False, True], ids=["while writing", "after the text"])
def test_a_restart_ends_the_run_and_the_author_is_told(client, book, chapter, claude, stored):
    draft(client, book, 1)
    writing.RUNS.clear()
    restart(book, "saving" if stored else "writing")
    if stored:
        chapters.add_version(book, 1, TEXT, "regenerated")
    calls = len(claude.stream_calls)

    detail = client.get(chapter).json()
    assert (detail["running"], detail["version_count"]) == (None, 2 if stored else 1)
    assert detail["unfinished"] == {"status": "interrupted", "stored": stored, "error": None}
    [job] = listed(client)
    assert (job["kind"], job["status"]) == ("writing", "interrupted")
    assert len(claude.stream_calls) == calls  # It does not go on by itself
    require_idle(book)

    assert sse(client.post(f"{chapter}/draft", json={}))[-1]["type"] == "done"
    assert client.get(chapter).json()["unfinished"] is None


def test_a_deleted_chapter_takes_its_record_along(client, book, chapter):
    restart(book, "writing")
    assert client.delete(chapter).status_code == 204
    client.post(f"/api/projects/{book}/chapters", json={"title": "Neu"})
    assert client.get(chapter).json()["unfinished"] is None


def test_an_accepted_chapter_stays_accepted_when_its_fix_is_cancelled(client, book, chapter):
    draft(client, book, 1)
    accept(client, book, 1)
    PausedClaude().install()
    page = events(writing.stream_fix(book, 1, add_issue(book)))
    until(page, "text")
    writing.cancel(book, 1)
    until(page, "cancelled")
    assert client.get(chapter).json()["status"] == "approved"


@pytest.mark.parametrize("broken", ["spawn", "record", "write"])
def test_a_crash_never_leaves_the_chapter_busy(client, book, chapter, monkeypatch, broken):
    def fail(*args, **kwargs):
        raise RuntimeError("unexpected")

    if broken == "spawn":
        monkeypatch.setattr(threads, "spawn", fail)
        with pytest.raises(RuntimeError):
            writing.stream_draft(book, 1)
        assert client.get(chapter).json()["unfinished"] is None
    else:
        target = (writing._doc, "save") if broken == "record" else (pipeline, "draft_parts")
        monkeypatch.setattr(*target, fail)
        end = list(events(writing.stream_draft(book, 1)))[-1]
        assert end["type"] == ("done" if broken == "record" else "error")
    assert (book, 1) not in pipeline.BUSY
