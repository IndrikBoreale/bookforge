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
    """Simulated style model server."""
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


# --- M22: neutral cache and passage cap -------------------------------------------------


def _neutralize_until_done(client):
    client.post("/api/style-model/de/fantasy/neutralize")
    client.get("/api/style-model/de/fantasy/job")
    return client.get("/api/style-model/de/fantasy/job").json()


def test_neutralize_submits_only_uncached_passages(client, batch):
    add_own(client, long_text(DE_PARAGRAPHS, 20))
    first = _neutralize_until_done(client)
    passages = dataset.own_passages("de", "fantasy")
    assert first["passages"] == len(passages) and first["failed"] == 1
    status = client.get("/api/style-model/de/fantasy").json()
    # Only the failed passage p-0 is left
    assert status["new_passages"] == 1
    assert status["neutral_pairs"] == len(passages) - 1

    def poll(batch_id):
        return {"status": "ended", "results": {"p-0": {"ok": True, "text": "Neutral 0"}}}

    submitted = []
    llm.set_batch(lambda requests: submitted.append(requests) or "batch_2", poll)
    second = client.post("/api/style-model/de/fantasy/neutralize").json()
    assert second["status"] == "in_progress" and second["passages"] == 1
    assert [r["params"]["messages"][0]["content"] for r in submitted[0]] == [passages[0]]
    assert client.get("/api/style-model/de/fantasy/job").json()["done"] == 1
    status = client.get("/api/style-model/de/fantasy").json()
    assert status["new_passages"] == 0 and status["neutral_pairs"] == len(passages)


def test_neutralize_without_new_passages_sends_no_batch(client, batch):
    add_own(client, long_text(DE_PARAGRAPHS, 20))
    passages = dataset.own_passages("de", "fantasy")
    dataset.neutral_cache.store("de", "fantasy", [(p, "Neutral " + p) for p in passages])
    status = client.get("/api/style-model/de/fantasy").json()
    assert status["new_passages"] == 0
    assert status["estimated_cost_usd"] == 0
    assert status["neutral_pairs"] == len(passages)

    submitted = []
    llm.set_batch(lambda requests: submitted.append(requests) or "b", batch_poll_unused)
    response = client.post("/api/style-model/de/fantasy/neutralize")
    assert response.status_code == 200
    assert response.json() is None
    assert submitted == []
    # The cache is per genre
    assert client.get("/api/style-model/de/scifi").json()["new_passages"] == len(passages)


def batch_poll_unused(batch_id):
    raise AssertionError("no batch expected")


def test_neutralize_with_all_cached_returns_last_job(client, batch):
    add_own(client, long_text(DE_PARAGRAPHS, 20))
    done = _neutralize_until_done(client)
    failed = dataset.own_passages("de", "fantasy")[0]
    dataset.neutral_cache.store("de", "fantasy", [(failed, "Neutral")])
    submitted = []
    llm.set_batch(lambda requests: submitted.append(requests) or "b", batch_poll_unused)
    again = client.post("/api/style-model/de/fantasy/neutralize").json()
    assert again == done
    assert submitted == []


def test_passage_cap_prefers_new_passages(client, monkeypatch):
    # Distinct paragraphs, so no two passages are equal
    paragraphs = [f"Tag {i}. {p}" for i, p in enumerate(DE_PARAGRAPHS * 40)]
    add_own(client, "\n\n".join(paragraphs))
    monkeypatch.setattr(dataset, "MAX_PASSAGES", 10_000)
    everything = dataset.own_passages("de", "fantasy")
    assert len(everything) > 8 and len(set(everything)) == len(everything)
    old, new = everything[:-3], everything[-3:]
    dataset.neutral_cache.store("de", "fantasy", [(p, "N") for p in old])

    monkeypatch.setattr(dataset, "MAX_PASSAGES", 6)
    picked = dataset.own_passages("de", "fantasy")
    assert len(picked) == 6
    assert all(p in picked for p in new)
    assert picked == [p for p in everything if p in picked]  # original order
    assert dataset.own_passages("de", "fantasy") == picked  # deterministic sample

    # More new passages than the cap: only new ones, in order
    monkeypatch.setattr(dataset, "MAX_PASSAGES", 2)
    assert dataset.own_passages("de", "fantasy") == new[:2]


def test_cache_backfill_from_finished_jobs():
    from app import db

    passages = ["Erste Passage.", "Zweite Passage.", "Dritte Passage."]
    rows = [
        ("de", "fantasy", "ended", passages, {"0": "Eins", "2": "Drei"}),
        ("de", None, "ended", passages[:1], {"0": "Alt"}),
        ("de", "fantasy", "in_progress", ["Laufend."], {}),
    ]
    with db.connect() as conn:
        for language, genre, status, texts, results in rows:
            conn.execute(
                "INSERT INTO finetune_jobs (language, genre, batch_id, status, passages,"
                " results, created_at, finished_at) VALUES (?, ?, 'b', ?, ?, ?, 't', 't')",
                (language, genre, status, json.dumps(texts), json.dumps(results)),
            )
        # Run the step again as on a database from before M22
        conn.execute("DROP TABLE neutral_cache")
        conn.execute("DELETE FROM schema_migrations WHERE name LIKE '%_neutral_cache'")

    cache = dataset.neutral_cache
    assert cache.lookup("de", "fantasy", passages + ["Laufend."]) == {
        "Erste Passage.": "Eins",
        "Dritte Passage.": "Drei",
    }
    # Jobs without a genre count for every genre; an existing entry is kept
    assert cache.lookup("de", "scifi", passages) == {"Erste Passage.": "Alt"}
    assert cache.lookup("en", "fantasy", passages) == {}

    with db.connect() as conn:
        count = conn.execute("SELECT count(*) FROM neutral_cache").fetchone()[0]
        conn.execute("DELETE FROM schema_migrations WHERE name LIKE '%_neutral_cache'")
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM neutral_cache").fetchone()[0] == count
