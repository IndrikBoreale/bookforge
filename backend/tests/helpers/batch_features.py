"""The features that run a job on the Batch API, each with what one run of it needs. `feature` gives
a test every one of them in turn."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest

from app.beta_readers import jobs as beta
from app.beta_readers import store as personas
from app.beta_readers.models import PersonaCreate
from app.chapters import issues
from app.llm import client as llm
from tests.helpers.llm import FakeBatch, FakeLLM
from tests.helpers.overview import TEXT, add_chapter, add_script
from tests.helpers.threads import run_inline


class LostBatch(FakeBatch):
    """`error` is raised by every poll as long as it is set."""

    error = None

    def poll(self, batch_id: str) -> dict:
        if self.error:
            raise self.error
        return super().poll(batch_id)

    def use(self, submit: Callable[[list[dict]], str]) -> None:
        llm.set_batch(submit, self.poll)


@dataclass
class Feature:
    client: Any
    batch: LostBatch
    start_url: str
    job_url: str
    latest: Callable[[], dict]
    body: dict | None = None

    def start(self):
        return self.client.post(self.start_url, json=self.body)

    def poll_raw(self):
        return self.client.get(self.job_url)

    def poll(self) -> dict:
        response = self.poll_raw()
        assert response.status_code == 200, response.text
        return response.json()


def _translation(client, slug: str, batch: LostBatch) -> Feature:
    from app.translation import service

    add_script(client, slug)
    add_chapter(slug)
    target = client.post(f"/api/projects/{slug}/translations").json()["slug"]
    base = f"/api/projects/{target}/translation"
    return Feature(client, batch, f"{base}/start", f"{base}/job", _dump(service.latest_job, target))


def _autofix(client, slug: str, batch: LostBatch) -> Feature:
    from app.autofix import queue

    add_chapter(slug)
    found = [
        {
            "category": "contradiction",
            "severity": "high",
            "chapters": [1],
            "quote": TEXT,
            "quotes": [],
            "explanation": f"Befund {n}.",
            "suggestion": "",
        }
        for n in range(queue.BATCH_FROM)
    ]
    _add_findings(client, slug, found)
    base = f"/api/projects/{slug}/autofix"
    return Feature(
        client, batch, f"{base}/propose-all", f"{base}/job", _dump(queue.latest_job, slug)
    )


def _add_findings(client, slug: str, found: list[dict]) -> None:
    FakeLLM({"findings": {"findings": found}}).install()
    assert client.post(f"/api/projects/{slug}/book/review", json={}).status_code == 200
    assert len(issues.list_issues(slug, status="open")) >= len(found)


def _beta(client, slug: str, batch: LostBatch) -> Feature:
    add_chapter(slug)
    FakeLLM().install()  # The report
    reader = personas.create_persona(slug, PersonaCreate(name="Lea"))
    batch.answer = lambda *_: {"readers": [_reader(reader.id)]}
    url = f"/api/projects/{slug}/beta-readers/run"
    return Feature(client, batch, url, url, _dump(beta.latest_job, slug), {"scope": "all"})


def _reader(persona_id: int) -> dict:
    return {
        "persona_id": persona_id,
        "engagement": 7,
        "would_continue": "yes",
        "continue_reason": "",
        "stop_quote": "",
        "impression": "Fine.",
        "findings": [],
        "characters": [],
        "guesses": [],
        "questions": [],
    }


def _neutral(client, _slug: str, batch: LostBatch) -> Feature:
    from app.finetune import dataset

    text = "\n\n".join(f"{TEXT} Es war der {n}. Abend im Turm." for n in range(60))
    files = [("files", ("eigen.txt", text.encode()))]
    assert client.post("/api/library", files=files, data={"kind": "own"}).is_success
    base = "/api/style-model/de/fantasy"
    return Feature(
        client,
        batch,
        f"{base}/neutralize",
        f"{base}/job",
        lambda: dataset._job_info(dataset._job_row("de", "fantasy")),
    )


def _dump(latest: Callable, slug: str) -> Callable[[], dict]:
    return lambda: latest(slug).model_dump(mode="json")


@dataclass(frozen=True)
class Made:
    module: str  # below app/
    build: Callable[..., Feature]


FEATURES = [
    Made("translation/batch.py", _translation),
    Made("autofix/queue.py", _autofix),
    Made("beta_readers/jobs.py", _beta),
    Made("finetune/dataset.py", _neutral),
]


@pytest.fixture(params=FEATURES, ids=lambda made: made.module.split("/")[0])
def feature(request, client, project, monkeypatch) -> Feature:
    run_inline(monkeypatch)  # The beta readers' report
    return request.param.build(client, project["slug"], LostBatch().install())
