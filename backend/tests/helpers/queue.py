"""The queue of Claude tasks in tests (M35). `conftest.py` runs its thread inline, so a task is
over when the request that added it is answered."""

from app.jobs import threads
from app.jobs.queue import worker


def inline(monkeypatch) -> None:
    """Only the queue's thread runs inline, others stay threads."""
    spawn = threads.spawn

    def start(target, name="background"):
        if name == worker.THREAD:
            target()
        else:
            spawn(target, name=name)

    monkeypatch.setattr(threads, "spawn", start)


def run_task(client, path: str) -> dict:
    """Adds a task that has to succeed; returns its queue item."""
    response = client.post(path)
    assert response.status_code == 200, response.text
    item = response.json()
    assert item["status"] == "done", item
    return item


def analyzed(client, slug: str) -> dict:
    """Has the script analysed; returns the review."""
    run_task(client, f"/api/projects/{slug}/script-review/analyze")
    return client.get(f"/api/projects/{slug}/script-review").json()


def script_timeline(client, slug: str) -> dict:
    run_task(client, f"/api/projects/{slug}/script-timeline/generate")
    return client.get(f"/api/projects/{slug}/script-timeline").json()
