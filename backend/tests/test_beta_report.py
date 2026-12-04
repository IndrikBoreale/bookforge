"""Phase C of the beta reading run: the overall report is built in a background thread."""

import json

import pytest

from app.beta_readers import jobs, store
from app.beta_readers.models import PersonaCreate
from app.llm import client as llm
from app.projects.db import connect


@pytest.fixture
def due(project):
    """A job whose reactions are done, so the next poll starts the report."""
    slug = project["slug"]
    persona = store.create_persona(slug, PersonaCreate(name="Ben"))
    with connect(slug) as conn:
        conn.execute(
            "INSERT INTO beta_jobs (status, phase, scope, model, chapters, personas, states,"
            " hashes, created_at) VALUES ('in_progress', 'report', 'all', 'm', '[1]', ?, ?,"
            " '{}', '2026-12-04T00:00:00+00:00')",
            (json.dumps([persona.id]), json.dumps({"1": "done"})),
        )
    return slug


def poll(client, slug):
    return client.get(f"/api/projects/{slug}/beta-readers/run").json()


def test_poll_returns_while_the_report_is_built(client, due, monkeypatch):
    calls, pending = [], []
    llm.set_llm(lambda **kw: calls.append(kw) or "{}")
    monkeypatch.setattr(jobs, "spawn", pending.append)
    for _ in range(3):
        job = poll(client, due)
    assert job["status"] == "in_progress" and job["phase"] == "report"
    assert len(pending) == 1 and calls == []  # the thread holds the claim: no second report
    pending[0]()
    job = poll(client, due)
    assert job["status"] == "ended" and job["phase"] == "done"
    assert len(calls) == 1 and len(pending) == 1


def test_report_failure_ends_the_job(client, due, monkeypatch):
    calls = []

    def broken(**kwargs):
        calls.append(kwargs)
        raise RuntimeError("boom")

    llm.set_llm(broken)
    monkeypatch.setattr(jobs, "spawn", lambda target: target())
    job = poll(client, due)
    assert job["status"] == "failed" and job["errors"] == {"report": "beta.report_failed"}
    assert poll(client, due)["status"] == "failed"
    assert len(calls) == 1  # no paid retry on later polls
