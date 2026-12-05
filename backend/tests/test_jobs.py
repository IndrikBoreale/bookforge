"""M27: one job list across features, with remaining-time estimates."""

import os
from datetime import UTC, datetime, timedelta

import pytest

from app.autopilot import state as autopilot_state
from app.autopilot.models import AutopilotRun, Round
from app.beta_readers import jobs as beta
from app.beta_readers.models import BetaJob
from app.costs import tracker
from app.jobs import service, sources, store
from app.jobs.models import Job
from app.retrain import runner
from app.retrain.models import RetrainStatus, StyleModelRun


@pytest.fixture(autouse=True)
def fresh_throttle():
    sources._advanced.clear()
    sources._settled.clear()
    yield
    sources._advanced.clear()
    sources._settled.clear()


def jobs(client):
    response = client.get("/api/jobs")
    assert response.status_code == 200, response.text
    return response.json()["jobs"]


def _run(status, minutes_ago, rounds=1, finished=True):
    started = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    return AutopilotRun(
        chapter=1,
        status=status,
        step="review" if status == "running" else "done",
        stop_reason=None if status == "running" else "passed",
        rounds=[Round(index=i + 1) for i in range(rounds)],
        max_iterations=3,
        started_at=started,
        finished_at=started + timedelta(minutes=2) if finished else None,
    )


def test_empty(client, project):
    assert jobs(client) == []


def test_log_of_a_deleted_chapter_is_skipped(client, project):
    autopilot_state._path(project["slug"], 1).parent.mkdir(parents=True, exist_ok=True)
    autopilot_state._path(project["slug"], 1).write_text(
        _run("finished", 1).model_dump_json(), "utf-8"
    )
    assert jobs(client) == []


def test_autopilot_running_and_recently_finished(client, project):
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Eins"})
    autopilot_state._save(slug, _run("running", 1, rounds=2, finished=False))
    autopilot_state.RUNNING.claim((slug, 1))
    try:
        listed = jobs(client)
    finally:
        autopilot_state.RUNNING.release((slug, 1))
    job = listed[0]
    assert job["kind"] == "autopilot" and job["status"] == "running"
    assert job["chapter"] == 1 and job["phase"] == "review"
    assert (job["done"], job["total"]) == (1, 4)
    assert job["cancel_path"] == f"/api/projects/{slug}/chapters/1/autopilot/cancel"
    assert job["link"] == f"/projects/{slug}/chapters/1"
    assert job["eta_seconds"] is not None  # from the progress so far

    autopilot_state._save(slug, _run("finished", 5, rounds=2))
    done = jobs(client)[0]
    assert done["status"] == "done" and done["phase"] == "passed" and done["cancel_path"] is None
    # A finished job's duration feeds later estimates
    assert store.typical_seconds("autopilot") == pytest.approx(120, abs=1)

    autopilot_state._save(slug, _run("finished", 60, rounds=2))
    assert jobs(client) == []  # ended too long ago


def test_autopilot_interrupted_by_a_restart_is_listed(client, project):
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Eins"})
    # A log still "running" without a live run, last written before the app was closed
    autopilot_state._save(slug, _run("running", 120, rounds=2, finished=False))
    path = autopilot_state._path(slug, 1)
    long_ago = (datetime.now(UTC) - timedelta(hours=2)).timestamp()
    os.utime(path, (long_ago, long_ago))

    job = jobs(client)[0]
    assert job["kind"] == "autopilot" and job["status"] == "interrupted"
    assert job["phase"] == "interrupted" and job["cancel_path"] is None
    assert job["finished_at"] is not None and job["eta_seconds"] is None
    assert store.typical_seconds("autopilot") is None  # no duration from an interrupted run
    # Recorded on disk once, so the chapter's autopilot panel says the same
    run = client.get(f"/api/projects/{slug}/chapters/1/autopilot").json()["run"]
    assert run["status"] == "interrupted" and run["finished_at"] is not None
    assert jobs(client)[0]["status"] == "interrupted"


def test_batch_jobs_are_advanced_with_the_project_context(client, project, monkeypatch):
    slug = project["slug"]
    seen = []
    job = BetaJob(
        id=7,
        status="in_progress",
        phase="reactions",
        scope="all",
        model="m",
        chapters=[1],
        personas=[1],
        counts={"processing": 3, "succeeded": 1},
        created_at=datetime.now(UTC) - timedelta(minutes=3),
    )

    def poll(s):
        seen.append(tracker.current())
        return job

    monkeypatch.setattr(beta, "poll", poll)
    monkeypatch.setattr(beta, "latest_job", lambda s: job)
    listed = [j for j in jobs(client) if j["kind"] == "beta_readers"]
    assert listed[0]["phase"] == "reactions"
    assert (listed[0]["done"], listed[0]["total"]) == (1, 4)
    assert listed[0]["cancel_path"] is None  # Batch API jobs cannot be stopped
    assert seen[0].project == slug and seen[0].action == "beta_readers"
    # Within the throttle window only the stored state is read
    jobs(client)
    assert len(seen) == 1


def test_retrain_job(client, monkeypatch):
    run = StyleModelRun(
        id="r1",
        language="de",
        genre="fantasy",
        mode="incremental",
        status="running",
        phase="training",
        progress=40,
        started_at=(datetime.now(UTC) - timedelta(minutes=4)).isoformat(),
    )
    monkeypatch.setattr(runner, "status", lambda: RetrainStatus(unavailable=None, run=run))
    job = jobs(client)[0]
    assert job["kind"] == "retrain" and job["phase"] == "training"
    assert (job["done"], job["total"]) == (40, 100)
    assert job["cancel_path"] == "/api/style-model/retrain/cancel"
    assert 300 <= job["eta_seconds"] <= 420  # 4 min for 40 % -> about 6 min left


def test_eta_from_earlier_jobs():
    now = datetime.now(UTC)
    for i, minutes in enumerate((10, 12, 20)):
        store.record(f"x{i}", "translation", now - timedelta(minutes=minutes), now)
    job = Job(
        id="t",
        kind="translation",
        status="running",
        done=0,
        total=5,
        started_at=now - timedelta(minutes=2),
        link="/",
    )
    assert service.eta_seconds(job, now) == 10 * 60  # median 12 min minus 2 elapsed
    job.status = "done"
    assert service.eta_seconds(job, now) is None


@pytest.mark.parametrize("lang", ["de", "en"])
def test_every_job_kind_has_a_tray_label(lang):
    """The job tray shows `ui.job.kind.<kind>`; a missing key shows the raw key."""
    import json
    from pathlib import Path
    from typing import get_args

    from app.jobs.models import JobKind

    ui = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n" / lang / "ui.json"
    labels = json.loads(ui.read_text(encoding="utf-8"))["ui"]["job"]["kind"]
    assert set(get_args(JobKind)) <= set(labels)
