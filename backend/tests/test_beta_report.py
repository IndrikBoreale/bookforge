"""Phase C of the beta reading run: the overall report is built in a background thread."""

import json

import pytest

from app.beta_readers import store
from app.beta_readers.models import PersonaCreate
from app.errors import conflict
from app.llm import client as llm
from app.projects.db import connect
from tests.helpers.llm import FakeLLM
from tests.helpers.threads import hold, run_inline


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
    calls = []
    llm.set_llm(lambda **kw: calls.append(kw) or "{}")
    pending = hold(monkeypatch)
    for _ in range(3):
        job = poll(client, due)
    assert job["status"] == "in_progress" and job["phase"] == "report"
    assert len(pending) == 1 and calls == []  # the thread holds the claim: no second report
    pending[0]()
    job = poll(client, due)
    assert job["status"] == "ended" and job["phase"] == "done"
    assert len(calls) == 1 and len(pending) == 1


def test_report_failure_ends_the_job(client, due, monkeypatch, caplog):
    calls = []

    def broken(**kwargs):
        calls.append(kwargs)
        raise RuntimeError("boom")

    llm.set_llm(broken)
    run_inline(monkeypatch)
    job = poll(client, due)
    assert job["status"] == "failed" and job["errors"] == {"report": "beta.report_failed"}
    assert poll(client, due)["status"] == "failed"
    assert len(calls) == 1  # no paid retry on later polls
    [record] = [r for r in caplog.records if r.name == "app.beta_readers.jobs"]
    assert "boom" in str(record.exc_info[1]) and due in record.getMessage()


def test_an_error_with_details_keeps_them(client, due, monkeypatch, caplog):
    """The panel shows its text, which names the amounts."""
    params = {"spent": 5.12, "limit": 5.0}

    def over_budget(**kwargs):
        raise conflict("costs.budget_exceeded", **params)

    llm.set_llm(over_budget)
    run_inline(monkeypatch)
    job = poll(client, due)
    assert job["errors"] == {"report": {"code": "costs.budget_exceeded", "params": params}}
    assert [r for r in caplog.records if r.name == "app.beta_readers.jobs"] == []


def test_empty_or_unfit_answer_gives_an_empty_report(client, due, monkeypatch):
    FakeLLM({"top_findings": {"ending": "kaputt", "twists": [{"chapter": "x"}]}}).install()
    run_inline(monkeypatch)
    assert poll(client, due)["status"] == "ended"
    report = client.get(f"/api/projects/{due}/beta-readers/report").json()
    assert report["personas"] == [] and report["twists"] == [] and report["top_findings"] == []
    assert report["ending"] == {"payoff": "", "open_questions": []}


def test_answer_that_is_not_an_object_fails_the_job(client, due, monkeypatch):
    FakeLLM({"top_findings": "[]"}).install()
    run_inline(monkeypatch)
    job = poll(client, due)
    assert job["status"] == "failed" and job["errors"] == {"report": "llm.invalid_json"}
