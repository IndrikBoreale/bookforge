import json

import httpx
import pytest

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.finetune import dataset
from app.llm import client as llm
from tests.fixtures import DE_PARAGRAPHS, long_text


@pytest.fixture
def batch():
    state = {"requests": [], "polls": 0}

    def submit(requests):
        state["requests"] = requests
        return "batch_ft"

    def poll(batch_id):
        state["polls"] += 1
        if state["polls"] == 1:
            return {"status": "in_progress", "counts": {}}
        results = {
            r["custom_id"]: {
                "ok": True,
                "text": "Neutral: " + r["params"]["messages"][0]["content"][:40],
            }
            for r in state["requests"]
        }
        results["p-0"] = {"ok": False, "error": "llm.refused"}
        return {"status": "ended", "counts": {}, "results": results}

    llm.set_batch(submit, poll)
    return state


def add_own(client, text):
    files = [("files", ("eigen.txt", text.encode()))]
    return client.post("/api/library", files=files, data={"kind": "own"}).json()[0]


def test_readiness_thresholds():
    assert dataset.readiness(5_000) == "too_little"
    assert dataset.readiness(20_000) == "first_try"
    assert dataset.readiness(80_000) == "good"


def test_status_counts_own_texts_only(client):
    add_own(client, long_text(DE_PARAGRAPHS, 20))
    files = [("files", ("fremd.txt", long_text(DE_PARAGRAPHS, 20).encode()))]
    client.post("/api/library", files=files, data={"kind": "reference"})
    status = client.get("/api/style-model/de/fantasy").json()
    assert status["own_words"] > 1000
    assert status["chapter_words"] == 0
    assert status["readiness"] == "too_little"
    assert len(status["sources"]) == 1
    assert status["passages"] > 3
    assert status["estimated_cost_usd"] > 0
    assert status["model"] is None
    assert client.get("/api/style-model/en/fantasy").json()["total_words"] == 0


def test_correction_pairs_from_versions(client, project):
    slug = project["slug"]
    ai = (
        "Mara ging langsam und bedächtig die steile Treppe zum alten Leuchtturm hinauf.\n\n"
        "Der Wind war kalt."
    )
    final = (
        "Mara stieg die Treppe zum Leuchtturm hinauf, langsam, Stufe um Stufe.\n\n"
        "Der Wind war kalt."
    )
    chapters.create_chapter(slug, ChapterCreate())
    chapters.add_version(slug, 1, ai, "generated")
    chapters.add_version(slug, 1, final, "edited")
    chapters.mark_approved(slug, 1, "")
    pairs = dataset.correction_pairs("de", "fantasy")
    assert pairs == [(ai.split("\n\n")[0], final.split("\n\n")[0])]


def test_neutralize_and_export(client, batch, tmp_path):
    add_own(client, long_text(DE_PARAGRAPHS, 20))
    job = client.post("/api/style-model/de/fantasy/neutralize").json()
    assert job["status"] == "in_progress"
    first = batch["requests"][0]["params"]
    assert "neutrale" in first["system"][0]["text"]
    assert "fallbacks" not in first

    again = client.post("/api/style-model/de/fantasy/neutralize")
    assert again.json()["detail"]["code"] == "finetune.job_running"

    assert client.get("/api/style-model/de/fantasy/job").json()["status"] == "in_progress"
    done = client.get("/api/style-model/de/fantasy/job").json()
    assert done["status"] == "ended"
    assert done["failed"] == 1 and done["done"] == done["passages"] - 1

    meta = client.post("/api/style-model/de/fantasy/export").json()
    assert meta["neutral_pairs"] == done["done"]
    assert meta["train"] + meta["val"] == done["done"]
    assert meta["val"] >= 1
    folder = tmp_path / "data" / "finetune" / "de-fantasy"
    rows = [json.loads(line) for line in (folder / "train.jsonl").read_text("utf-8").splitlines()]
    roles = [m["role"] for m in rows[0]["messages"]]
    assert roles == ["system", "user", "assistant"]
    assert rows[0]["messages"][1]["content"].startswith("Neutral: ")
    assert not rows[0]["messages"][2]["content"].startswith("Neutral")
    assert client.get("/api/style-model/de/fantasy").json()["export"]["train"] == meta["train"]


def test_export_without_pairs(client):
    response = client.post("/api/style-model/de/fantasy/export")
    assert response.json()["detail"]["code"] == "finetune.no_pairs"
    neutral = client.post("/api/style-model/de/fantasy/neutralize")
    assert neutral.json()["detail"]["code"] == "finetune.no_own_texts"


@pytest.fixture
def style_server(monkeypatch):
    """Simulierter Stilmodell-Server."""
    calls = []
    real_post = httpx.post
    real_get = httpx.get

    def fake_post(url, json=None, timeout=None, **kw):
        if not url.startswith("http://style.test"):
            return real_post(url, json=json, timeout=timeout, **kw)
        calls.append((url, json))
        request = httpx.Request("POST", url)
        if url.endswith("/score"):
            scores = [20.0 if "Wind" in p else 80.0 for p in json["paragraphs"]]
            return httpx.Response(200, json={"scores": scores}, request=request)
        return httpx.Response(200, json={"text": "Umgeschrieben: " + json["text"]}, request=request)

    def fake_get(url, timeout=None, **kw):
        if not url.startswith("http://style.test"):
            return real_get(url, timeout=timeout, **kw)
        return httpx.Response(
            200, json={"status": "ok", "model": "test"}, request=httpx.Request("GET", url)
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(httpx, "get", fake_get)
    monkeypatch.setenv("STYLE_MODEL_URL", "http://style.test")
    from app.config import get_settings

    get_settings.cache_clear()
    return calls


def test_score_and_rewrite(client, project, style_server):
    slug = project["slug"]
    chapters.create_chapter(slug, ChapterCreate())
    text = "Mara stieg hinauf.\n\nDer Wind war kalt.\n\n* * *\n\nSie zündete die Lampe an."
    chapters.add_version(slug, 1, text, "generated")

    assert client.get("/api/health").json()["style_model"] == "ok"
    result = client.post(f"/api/projects/{slug}/chapters/1/style-score").json()
    assert [r["text"] for r in result] == [
        "Mara stieg hinauf.",
        "Der Wind war kalt.",
        "Sie zündete die Lampe an.",
    ]
    assert [r["score"] for r in result] == [80.0, 20.0, 80.0]
    for r in result:
        assert text[r["offset"] : r["offset"] + r["length"]] == r["text"]
    assert style_server[0][1]["language"] == "de"

    rewritten = client.post(
        f"/api/projects/{slug}/style-rewrite", json={"text": "Der Wind war kalt."}
    ).json()
    assert rewritten == {
        "original": "Der Wind war kalt.",
        "text": "Umgeschrieben: Der Wind war kalt.",
    }


def test_style_model_unavailable(client, project):
    slug = project["slug"]
    chapters.create_chapter(slug, ChapterCreate())
    chapters.add_version(slug, 1, "Text.", "generated")
    response = client.post(f"/api/projects/{slug}/chapters/1/style-score")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "style_model.unavailable"
    assert client.get("/api/health").json()["style_model"] == "unavailable"
