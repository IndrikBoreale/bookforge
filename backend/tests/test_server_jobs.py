"""M27: scene plans and the whole-book review as background jobs with progress."""

import pytest

from app.jobs import runner
from tests.helpers.chapters import draft
from tests.helpers.threads import hold, run_inline
from tests.workflow import accept


@pytest.fixture(autouse=True)
def synchronous(monkeypatch):
    run_inline(monkeypatch)
    runner._jobs.clear()
    yield
    runner._jobs.clear()


def test_scene_plans_job(client, book, claude):
    for title in ("Eins", "Zwei"):
        client.post(f"/api/projects/{book}/chapters", json={"title": title})
    client.patch(f"/api/projects/{book}/chapters/2", json={"beats": "1. Schon geplant."})
    client.post(f"/api/projects/{book}/chapters", json={"title": "Drei"})

    started = client.post(f"/api/projects/{book}/chapters/planning/beats")
    assert started.status_code == 200, started.text
    job = client.get(f"/api/projects/{book}/chapters/planning/beats").json()
    assert job["status"] == "done" and (job["done"], job["total"]) == (2, 2)
    beats = [c["beats"] for c in client.get(f"/api/projects/{book}/chapters").json()]
    assert all(b.strip() for b in beats) and beats[1] == "1. Schon geplant."

    again = client.post(f"/api/projects/{book}/chapters/planning/beats")
    assert again.json()["detail"]["code"] == "jobs.no_scene_plans"
    listed = [j for j in client.get("/api/jobs").json()["jobs"] if j["kind"] == "scene_plans"]
    assert listed[0]["status"] == "done" and listed[0]["link"].endswith("/chapters")


def test_scene_plans_job_leaves_plans_written_meanwhile(client, book, claude, monkeypatch):
    chapters = f"/api/projects/{book}/chapters"
    for title in ("Eins", "Zwei", "Drei"):
        client.post(chapters, json={"title": title})
    real = runner.JobHandle.step

    def write_by_hand(self, phase=None, done=None):
        if phase == "1":  # The author works on the later chapters while Claude plans the first
            client.patch(f"{chapters}/2", json={"beats": "Von Hand."})
            client.patch(f"{chapters}/3", json={"beats": "Freigegeben."})
            client.post(f"{chapters}/3/plan/approve")
        real(self, phase, done)

    monkeypatch.setattr(runner.JobHandle, "step", write_by_hand)
    client.post(f"{chapters}/planning/beats")
    job = client.get(f"{chapters}/planning/beats").json()
    assert (job["status"], job["done"], job["total"]) == ("done", 3, 3)
    beats = [c["beats"] for c in client.get(chapters).json()]
    assert beats[0].strip() and beats[1:] == ["Von Hand.", "Freigegeben."]


def test_book_review_job_reports_steps(client, book, claude, monkeypatch):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Eins", "brief": "Abend"})
    draft(client, book, 1)
    accept(client, book, 1)
    steps = []
    real = runner.JobHandle.step

    def record(self, phase=None, done=None):
        steps.append((phase, done))
        real(self, phase, done)

    monkeypatch.setattr(runner.JobHandle, "step", record)
    response = client.post(f"/api/projects/{book}/book/review/job", json={"continuity": False})
    assert response.status_code == 200, response.text
    job = client.get(f"/api/projects/{book}/book/review/job").json()
    assert job["status"] == "done" and job["total"] == 1
    assert steps == [("checks", 0), ("summary", 1)]
    assert client.get(f"/api/projects/{book}/book/review").json() is not None


def test_cancel_stops_after_the_current_step(client, book, claude, monkeypatch):
    for title in ("Eins", "Zwei"):
        client.post(f"/api/projects/{book}/chapters", json={"title": title})
    started = hold(monkeypatch)
    client.post(f"/api/projects/{book}/chapters/planning/beats")
    assert client.post(f"/api/projects/{book}/chapters/planning/beats").json()["detail"][
        "code"
    ] == ("jobs.already_running")
    assert client.post(f"/api/projects/{book}/chapters/planning/beats/cancel").status_code == 200
    started[0]()  # the thread runs now and sees the stop request at its first step
    job = client.get(f"/api/projects/{book}/chapters/planning/beats").json()
    assert job["status"] == "cancelled" and job["done"] == 0
    assert (
        client.post(f"/api/projects/{book}/chapters/planning/beats/cancel").json()["detail"]["code"]
        == "jobs.not_running"
    )


def test_failure_is_kept_on_the_job(client, book, claude, monkeypatch):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Eins"})
    from app.errors import AppError
    from app.generation import pipeline

    def broken(slug, number):
        raise AppError(502, "llm.empty")

    monkeypatch.setattr(pipeline, "generate_beats", broken)
    client.post(f"/api/projects/{book}/chapters/planning/beats")
    job = client.get(f"/api/projects/{book}/chapters/planning/beats").json()
    assert job["status"] == "failed" and job["error"]["code"] == "llm.empty"


def test_restart_during_a_job_reports_it_interrupted(client, book, claude, monkeypatch):
    for title in ("Eins", "Zwei"):
        client.post(f"/api/projects/{book}/chapters", json={"title": title})
    hold(monkeypatch)
    client.post(f"/api/projects/{book}/chapters/planning/beats")
    # The thread reached the second chapter ...
    runner.JobHandle(runner._jobs[("scene_plans", book)]).step(phase="2", done=1)
    runner._jobs.clear()  # ... when the app was closed
    runner._running.release(("scene_plans", book))

    job = client.get(f"/api/projects/{book}/chapters/planning/beats").json()
    assert job["status"] == "interrupted" and (job["done"], job["total"]) == (1, 2)
    assert job["finished_at"] is not None
    listed = [j for j in client.get("/api/jobs").json()["jobs"] if j["kind"] == "scene_plans"]
    assert listed[0]["status"] == "interrupted" and listed[0]["cancel_path"] is None
    assert (
        client.post(f"/api/projects/{book}/chapters/planning/beats/cancel").json()["detail"]["code"]
        == "jobs.not_running"
    )

    # Starting again works and replaces the interrupted job
    run_inline(monkeypatch)
    assert client.post(f"/api/projects/{book}/chapters/planning/beats").status_code == 200
    assert client.get(f"/api/projects/{book}/chapters/planning/beats").json()["status"] == "done"


def test_finished_job_survives_a_restart(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Eins"})
    client.post(f"/api/projects/{book}/chapters/planning/beats")
    runner._jobs.clear()
    job = client.get(f"/api/projects/{book}/chapters/planning/beats").json()
    assert job["status"] == "done" and (job["done"], job["total"]) == (1, 1)
    assert client.get(f"/api/projects/{book}/book/review/job").json() is None
