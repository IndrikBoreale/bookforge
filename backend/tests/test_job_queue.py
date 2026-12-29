"""M35: Claude tasks of all books run one after the other."""

from dataclasses import replace

import pytest

from app.backup import instance
from app.costs import tracker
from app.errors import AppError, bad_request
from app.jobs.queue import service as queue
from app.jobs.queue import store, tasks, worker
from app.projects import store as projects
from app.script_review import service as script_review
from app.variants import idle
from tests.helpers import threads
from tests.helpers.llm import FakeLLM
from tests.helpers.queue import analyzed


@pytest.fixture
def books(client):
    """Two books with a script."""
    slugs = []
    for title in ("Buch A", "Buch B"):
        slug = client.post("/api/projects", json={"title": title, "genre": "fantasy"}).json()[
            "slug"
        ]
        client.post(f"/api/projects/{slug}/script", files=[("files", ("plot.md", b"# Plot"))])
        slugs.append(slug)
    return slugs


@pytest.fixture
def ran(monkeypatch):
    """The tasks only note that they ran; `ran.fail` maps a book to the error of its task."""

    class Ran(list):
        fail: dict[str, Exception] = {}
        contexts: list = []

    log = Ran()
    log.fail, log.contexts = {}, []

    def fake(kind):
        def run(item):
            log.append((item.project, kind))
            log.contexts.append(tracker.current())
            if item.project in log.fail:
                raise log.fail[item.project]

        return run

    for kind in ("script_analysis", "script_timeline", "bible_from_script"):
        task = tasks.get(kind)
        monkeypatch.setitem(tasks._tasks, kind, replace(task, run=fake(kind)))
    return log


ROUTES = {
    "script_analysis": "script-review/analyze",
    "script_timeline": "script-timeline/generate",
    "bible_from_script": "bible/from-script",
}


def add(client, slug, kind="script_analysis", **kwargs):
    return client.post(f"/api/projects/{slug}/{ROUTES[kind]}", **kwargs)


def listing(client):
    return client.get("/api/jobs").json()


def code(response):
    return response.json()["detail"]["code"]


def test_tasks_of_several_books_run_in_order(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    a, b = books
    for slug, kind in ((a, "script_analysis"), (b, "script_analysis"), (a, "script_timeline")):
        assert add(client, slug, kind).json()["status"] == "waiting"
    jobs = listing(client)["jobs"]
    assert [(j["project"], j["kind"], j["status"], j["place"]) for j in jobs] == [
        (a, "script_analysis", "waiting", 1),
        (b, "script_analysis", "waiting", 2),
        (a, "script_timeline", "waiting", 3),
    ]
    assert jobs[0]["link"] == f"/projects/{a}/script"
    assert len(held) == 1  # one thread for all of them
    held[0]()
    assert ran == [(a, "script_analysis"), (b, "script_analysis"), (a, "script_timeline")]
    assert {j["status"] for j in listing(client)["jobs"]} == {"done"}


def test_waiting_tasks_change_places_and_leave(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    a, b = books
    first = add(client, a).json()["id"]
    second = add(client, b).json()["id"]
    third = add(client, a, "script_timeline").json()["id"]
    # An unknown ID started or went meanwhile; one that is missing stays behind the others
    listed = client.put("/api/queue/order", json={"ids": [third, 999, first]}).json()["jobs"]
    assert [j["queue_id"] for j in listed] == [third, first, second]
    listed = client.delete(f"/api/queue/{first}").json()["jobs"]
    assert [(j["queue_id"], j["place"]) for j in listed] == [(third, 1), (second, 2)]
    assert code(client.delete(f"/api/queue/{first}")) == "queue.not_found"
    held[0]()
    assert ran == [(a, "script_timeline"), (b, "script_analysis")]


def test_a_task_waits_only_once(client, books, ran, monkeypatch):
    threads.hold(monkeypatch)
    add(client, books[0])
    again = add(client, books[0])
    assert (again.status_code, code(again)) == (409, "queue.already_queued")
    assert add(client, books[1]).status_code == 200


def test_a_running_task_cannot_be_removed_or_added_again(client, books, ran, monkeypatch):
    threads.hold(monkeypatch)
    item = add(client, books[0]).json()
    assert store.claim(item["id"])
    assert code(client.delete(f"/api/queue/{item['id']}")) == "queue.already_started"
    assert code(add(client, books[0])) == "queue.already_queued"


def test_a_failed_task_does_not_stop_the_next(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    a, b = books
    ran.fail = {a: bad_request("llm.too_long"), b: RuntimeError("boom")}
    failed = add(client, a).json()["id"]
    add(client, b)
    held[0]()
    jobs = {j["project"]: j for j in listing(client)["jobs"]}
    assert jobs[a]["error"] == {"code": "llm.too_long", "params": {}}
    assert jobs[b]["error"]["code"] == "unknown"
    # Taken off the list by the author, or replaced by the next start
    assert len(client.delete(f"/api/queue/{failed}").json()["jobs"]) == 1
    add(client, b)
    assert [j["status"] for j in listing(client)["jobs"]] == ["waiting"]


def test_an_error_that_hits_every_task_holds_the_queue(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    a, b = books
    ran.fail = {a: AppError(402, "llm.credits_exhausted")}
    add(client, a)
    add(client, b)
    held.pop()()
    state = listing(client)
    assert state["held"] == "llm.credits_exhausted"
    assert [j["status"] for j in state["jobs"]] == ["waiting", "failed"]
    # Another task joins, but does not start the others
    add(client, b, "script_timeline")
    assert held == []
    client.post("/api/queue/resume")
    held.pop()()
    assert ran == [(a, "script_analysis"), (b, "script_analysis"), (b, "script_timeline")]
    assert listing(client)["held"] is None


def test_alone_such_an_error_holds_nothing(client, books, ran):
    ran.fail = {books[0]: bad_request("llm.no_api_key")}
    assert add(client, books[0]).json()["status"] == "failed"
    assert add(client, books[1]).json()["status"] == "done"


def test_nothing_starts_unasked_after_a_restart(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    a, b = books
    running = add(client, a).json()["id"]
    add(client, b)
    store.claim(running)
    held.clear()
    worker.reset()

    state = listing(client)
    assert state["held"] == "restart"
    assert [(j["project"], j["status"]) for j in state["jobs"]] == [
        (b, "waiting"),
        (a, "interrupted"),
    ]
    assert held == [] and ran == []
    client.post("/api/queue/resume")
    held.pop()()
    assert ran == [(b, "script_analysis")]  # the interrupted one is not paid again


def test_removing_the_last_waiting_task_ends_the_hold(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    item = add(client, books[0]).json()["id"]
    worker.reset()
    assert listing(client)["held"] == "restart"
    assert client.delete(f"/api/queue/{item}").json()["held"] is None
    held.clear()
    add(client, books[1])
    assert len(held) == 1


def test_costs_and_the_agreed_budget_go_to_the_right_book(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    a, b = books
    add(client, a, headers={"X-BookForge-Budget-Confirmed": "1"})
    add(client, b, "script_timeline")
    held[0]()
    assert [(c.project, c.budget_confirmed) for c in ran.contexts] == [(a, True), (b, False)]


def test_a_used_up_budget_is_asked_about_before_the_task_waits(client, books, ran, monkeypatch):
    def refuse(ctx=None):
        if not ctx.budget_confirmed:
            raise AppError(402, "costs.budget_exceeded")

    monkeypatch.setattr(tracker, "check_budget", refuse)
    assert code(add(client, books[0])) == "costs.budget_exceeded"
    assert listing(client)["jobs"] == []
    confirmed = add(client, books[0], headers={"X-BookForge-Budget-Confirmed": "1"})
    assert confirmed.json()["status"] == "done"


def test_what_a_task_needs_is_checked_at_once_unless_something_is_before_it(
    client, books, ran, monkeypatch
):
    threads.hold(monkeypatch)
    slug = books[0]
    client.delete(f"/api/projects/{slug}/script/plot.md")
    assert code(add(client, slug)) == "script.empty"
    client.post(f"/api/projects/{slug}/script", files=[("files", ("plot.md", b"# Plot"))])
    add(client, slug)
    client.delete(f"/api/projects/{slug}/script/plot.md")
    assert add(client, slug, "script_timeline").status_code == 200
    assert code(client.post("/api/projects/nope/script-review/analyze")) == "project.not_found"


def test_a_busy_task_waits_and_tries_again(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    a, b = books
    ran.fail = {a: AppError(409, "script.analysis_busy")}

    def later(_seconds):
        """What was in the way is over."""
        ran.fail = {}
        worker._retry_at.clear()

    monkeypatch.setattr(worker._state, "wait", later)
    add(client, a)
    add(client, b)
    held[0]()
    assert [slug for slug, _ in ran] == [a, b, a]
    assert {j["status"] for j in listing(client)["jobs"]} == {"done"}


def test_the_queue_goes_on_after_a_database_error(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    add(client, books[0])
    waiting, failures = store.waiting, [OSError("locked")]

    def flaky():
        if failures:
            raise failures.pop()
        return waiting()

    monkeypatch.setattr(store, "waiting", flaky)
    monkeypatch.setattr(worker._state, "wait", lambda _seconds: None)
    held[0]()
    assert ran == [(books[0], "script_analysis")]


def test_a_book_with_a_waiting_task_is_not_idle(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    add(client, books[0])
    with pytest.raises(AppError) as refused:
        idle.require_idle(books[0])
    assert refused.value.detail["code"] == "variants.job_running"
    idle.require_idle(books[1])
    held[0]()
    idle.require_idle(books[0])


def test_the_end_of_a_task_is_stored_again_not_the_task_run_again(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    add(client, books[0])
    add(client, books[1])
    finish, failures = store.finish, [OSError("full"), OSError("full")]

    def flaky(*args, **kwargs):
        if failures:
            raise failures.pop()
        finish(*args, **kwargs)

    monkeypatch.setattr(store, "finish", flaky)
    monkeypatch.setattr(worker._state, "wait", lambda _seconds: None)
    held[0]()
    assert ran == [(books[0], "script_analysis"), (books[1], "script_analysis")]
    assert {j["status"] for j in listing(client)["jobs"]} == {"done"}


def test_a_task_removed_while_it_runs_does_not_stop_the_queue(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    a, b = books
    add(client, a)
    add(client, b)
    claim = store.claim

    def claim_and_lose(item_id):
        claimed = claim(item_id)
        if not ran:
            queue.forget(a)  # As when a variant is discarded
        return claimed

    def stuck(_seconds):
        raise SystemExit("the queue waits for a task that is gone")

    monkeypatch.setattr(store, "claim", claim_and_lose)
    monkeypatch.setattr(worker._state, "wait", stuck)
    held[0]()
    assert ran == [(a, "script_analysis"), (b, "script_analysis")]


def test_a_book_away_for_a_moment_keeps_its_task(client, books, ran, monkeypatch):
    """A restored backup moves the old folder away before the new one is there."""
    held = threads.hold(monkeypatch)
    add(client, books[0])
    folder = projects.project_dir(books[0])
    away = folder.with_name("away")
    folder.rename(away)
    monkeypatch.setattr(worker._state, "wait", lambda _seconds: away.rename(folder))
    held[0]()
    assert ran == [(books[0], "script_analysis")]


def test_tasks_of_a_book_that_is_gone_go_too(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    a, b = books
    ran.fail = {a: bad_request("llm.too_long")}
    add(client, a)
    held.pop()()
    add(client, b)
    monkeypatch.setattr(worker, "MISSING_SECONDS", 0)
    for slug in books:
        projects.project_dir(slug).rename(projects.projects_root().parent / f"gone-{slug}")
    held.pop()()
    assert listing(client)["jobs"] == [] and store.all_items() == []
    assert ran == [(a, "script_analysis")]


def test_another_bookforge_keeps_its_running_task(client, books, ran, monkeypatch):
    held = threads.hold(monkeypatch)
    a, b = books
    store.claim(add(client, a).json()["id"])
    held.clear()
    worker.reset()
    monkeypatch.setattr(instance, "hold", lambda: False)
    add(client, b)
    state = client.post("/api/queue/resume").json()
    assert state["held"] == "other" and held == []
    assert [j["status"] for j in state["jobs"]] == ["running", "waiting"]
    monkeypatch.setattr(instance, "hold", lambda: True)  # The other one has ended
    state = listing(client)
    assert state["held"] == "restart"
    assert [j["status"] for j in state["jobs"]] == ["waiting", "interrupted"]


def test_the_same_script_is_not_read_twice(client, books, monkeypatch):
    held = threads.hold(monkeypatch)
    slug = books[0]
    fake = FakeLLM().install()
    add(client, slug, "bible_from_script")
    add(client, slug)
    held.pop()()
    assert len(fake.calls) == 1
    # Asked for again once it is there, the author wants a new one
    add(client, slug)
    held.pop()()
    assert len(fake.calls) == 2


def test_a_task_without_a_claude_call_asks_for_no_budget(client, books, monkeypatch):
    slug = books[0]
    FakeLLM().install()
    analyzed(client, slug)

    def refuse(ctx=None):
        raise AppError(402, "costs.budget_exceeded")

    monkeypatch.setattr(tracker, "check_budget", refuse)
    assert add(client, slug, "bible_from_script").json()["status"] == "done"
    assert code(add(client, slug)) == "costs.budget_exceeded"
    assert script_review.get_review(slug).analysis is not None
