"""M21 slice 2: the beta reading run (phases A, B, C), reuse, budget and estimate."""

import json

import pytest

from app.beta_readers import jobs, store
from app.beta_readers.models import PersonaCreate
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.costs import tracker
from app.llm import client as llm

USAGE = {"input_tokens": 1000, "output_tokens": 500}

TEXTS = {
    1: "Mara stand am Leuchtturm. Der Nebel kam vom Meer herein. Sie zählte die Schiffe.",
    2: "Im Hafen wartete Jonas. Er trug einen Brief mit einem schwarzen Siegel bei sich.",
    3: "Der Brief verriet alles. Jonas war der Sohn des Wächters, und Mara wusste es nun.",
}


class FakeBatch:
    """Batch API stand-in: answers recaps with text, reactions with JSON for all personas."""

    def __init__(self, persona_ids: list[int]):
        self.persona_ids = persona_ids
        self.batches: list[list[dict]] = []
        self.pending_polls = 0
        self.fail: set[str] = set()

    def submit(self, requests):
        self.batches.append(requests)
        return f"batch-{len(self.batches)}"

    def poll(self, batch_id):
        if self.pending_polls:
            self.pending_polls -= 1
            return {"status": "in_progress", "counts": {"processing": 1}}
        requests = self.batches[int(batch_id.split("-")[1]) - 1]
        results = {}
        for r in requests:
            cid = r["custom_id"]
            n = int(cid.split("-")[1])
            if cid in self.fail:
                results[cid] = {"ok": False, "error": "llm.refused"}
                continue
            if "format" in r["params"]["output_config"]:
                text = self.reactions(n)
            else:  # the recap changes with the chapter text
                text = f"Recap {n}. Length {len(user_text(r['params']))}"
            results[cid] = {"ok": True, "text": text, "model": "m", "usage": USAGE}
        return {"status": "ended", "counts": {"succeeded": len(results)}, "results": results}

    def reactions(self, n: int) -> str:
        readers = []
        for i, pid in enumerate(self.persona_ids):
            stops = i == 0 and n == 2
            readers.append(
                {
                    "persona_id": pid,
                    "engagement": 2 if stops else 11,  # 11 is clamped to 10
                    "would_continue": "no" if stops else "yes",
                    "continue_reason": "Too slow" if stops else "Gripping",
                    "stop_quote": "Im Hafen wartete Jonas." if stops else "",
                    "impression": "Fine.",
                    "findings": [
                        {
                            "quote": TEXTS[n].split(".")[0],
                            "category": "boring",
                            "severity": "medium",
                            "explanation": "Drags.",
                        }
                    ]
                    * 8,
                    "characters": [{"name": "Mara", "reaction": "likes", "reason": "Brave"}],
                    "guesses": ["Jonas hides something"],
                    "questions": ["Who sent the letter?"],
                }
            )
        readers.append({**readers[0], "persona_id": 999})  # unknown persona: dropped
        return json.dumps({"readers": readers})


REPORT = {
    "personas": [
        {
            "persona_id": 0,
            "stars": 7,
            "would_recommend": True,
            "would_buy_next": False,
            "review": "Good.",
        }
    ],
    "twists": [
        {
            "reveal": "Jonas is the warden's son",
            "chapter": 3,
            "verdict": "predicted",
            "predicted_in": 2,
            "explanation": "Guessed.",
        },
        {
            "reveal": "The letter",
            "chapter": 3,
            "verdict": "fair",
            "predicted_in": 0,
            "explanation": "Prepared.",
        },
    ],
    "characters": [
        {"name": "Mara", "verdict": "carries", "consensus": True, "explanation": "Liked."}
    ],
    "ending": {"payoff": "Partly.", "open_questions": ["Who sent the letter?"]},
    "top_findings": [
        {
            "chapter": 1,
            "quote": "Der Nebel kam vom Meer herein.",
            "category": "boring",
            "severity": "low",
            "explanation": "x",
            "personas": [0],
        },
        {
            "chapter": 2,
            "quote": "Er trug einen Brief",
            "category": "confusing",
            "severity": "high",
            "explanation": "y",
            "personas": [0, 1, 1],
        },
        {
            "chapter": 9,
            "quote": "not read",
            "category": "boring",
            "severity": "high",
            "explanation": "z",
            "personas": [0],
        },
    ],
}


@pytest.fixture(autouse=True)
def inline_report(monkeypatch):
    monkeypatch.setattr(jobs, "spawn", lambda target: target())


@pytest.fixture
def book(project):
    slug = project["slug"]
    for n, text in TEXTS.items():
        chapters.create_chapter(slug, ChapterCreate(title=f"Titel {n}"))
        chapters.add_version(slug, n, text, "generated")
        chapters.mark_approved(slug, n, f"GEHEIME Zusammenfassung {n}")
    store.create_persona(slug, PersonaCreate(name="Ben", patience="low"))
    store.create_persona(slug, PersonaCreate(name="Lea"))
    return slug


@pytest.fixture
def fakes(book):
    ids = [p.id for p in store.list_personas(book)]
    batch = FakeBatch(ids)
    calls = []

    def fake_llm(**kwargs):
        calls.append(kwargs)
        report = json.loads(json.dumps(REPORT))
        report["personas"][0]["persona_id"] = ids[0]
        report["top_findings"][0]["personas"] = [ids[0]]
        report["top_findings"][1]["personas"] = [ids[0], ids[1], ids[1]]
        return json.dumps(report)

    llm.set_llm(fake_llm)
    llm.set_batch(batch.submit, batch.poll)
    return batch, calls


def base(slug: str) -> str:
    return f"/api/projects/{slug}/beta-readers"


def run(client, slug, **body):
    response = client.post(f"{base(slug)}/run", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def finish(client, slug):
    for _ in range(10):
        job = client.get(f"{base(slug)}/run").json()
        if job["status"] != "in_progress":
            return job
    raise AssertionError(job)


def reaction_requests(batch: FakeBatch, index: int = -1) -> dict[str, dict]:
    return {r["custom_id"]: r["params"] for r in batch.batches[index]}


def user_text(params: dict) -> str:
    content = params["messages"][0]["content"]
    return content if isinstance(content, str) else " ".join(c["text"] for c in content)


def system_text(params: dict) -> str:
    return " ".join(block["text"] for block in params["system"])


def test_full_flow(client, book, fakes):
    batch, calls = fakes
    batch.pending_polls = 1
    job = run(client, book)
    assert job["phase"] == "recaps" and job["chapters"] == [1, 2, 3]
    # The memory needs recaps of chapters 1 and 2 only
    assert sorted(reaction_requests(batch, 0)) == ["ch-1", "ch-2"]
    assert all(p["output_config"]["effort"] == "low" for p in reaction_requests(batch, 0).values())

    assert client.get(f"{base(book)}/run").json()["phase"] == "recaps"  # still processing
    job = client.get(f"{base(book)}/run").json()
    assert job["phase"] == "reactions" and job["status"] == "in_progress"
    assert sorted(reaction_requests(batch)) == ["ch-1", "ch-2", "ch-3"]
    assert reaction_requests(batch)["ch-1"]["model"] == "claude-sonnet-5-5"

    job = finish(client, book)
    assert job["status"] == "ended" and job["phase"] == "done"
    assert job["states"] == {"1": "done", "2": "done", "3": "done"}
    assert len(calls) == 1 and calls[0]["model"] == "claude-sonnet-5-5"

    report = client.get(f"{base(book)}/report").json()
    ben, lea = report["curves"]
    assert ben["name"] == "Ben" and ben["stop_chapter"] == 2
    assert ben["stop_quote"] == "Im Hafen wartete Jonas."
    assert [p["engagement"] for p in lea["points"]] == [10, 10, 10]
    assert report["personas"][0]["stars"] == 5 and report["personas"][0]["name"] == "Ben"
    assert report["twists"][0]["predicted_in"] == 2
    assert report["twists"][1]["predicted_in"] is None
    top = report["top_findings"]
    assert [f["chapter"] for f in top] == [2, 1]  # two readers first, chapter 9 dropped
    assert len(top[0]["personas"]) == 2
    assert TEXTS[2][top[0]["offset"] :].startswith("Er trug einen Brief")

    # Reactions: at most 6 findings, anchored; unknown personas dropped
    from app.beta_readers import reading_store

    ids = [p.id for p in store.list_personas(book)]
    stored = reading_store.reactions(book, [1], ids)[1]
    assert [r.persona_id for r in stored] == ids
    assert len(stored[0].findings) == 6 and stored[0].findings[0].offset == 0

    usage = tracker.project_usage(book)
    assert {row.key for row in usage.by_action} == {"beta_readers"}
    assert sorted(c.chapter for c in usage.chapters) == [1, 2, 3]


def test_prompts_are_spoiler_free(client, book, fakes):
    batch, _calls = fakes
    client.post(f"/api/projects/{book}/bible", json={"type": "character", "name": "Wächterin"})
    run(client, book)
    for cid, params in reaction_requests(batch, 0).items():  # phase A: own chapter only
        n = int(cid.removeprefix("ch-"))
        text = system_text(params) + user_text(params)
        assert TEXTS[n] in text
        assert all(TEXTS[other] not in text for other in TEXTS if other != n)
    client.get(f"{base(book)}/run")
    requests = reaction_requests(batch)
    for n in (1, 2, 3):
        params = requests[f"ch-{n}"]
        text = system_text(params) + user_text(params)
        assert TEXTS[n] in text
        for later in range(n + 1, 4):
            assert TEXTS[later] not in text
            assert f"Recap {later}." not in text
        for earlier in range(1, n):
            assert f"Recap {earlier}." in text
            assert TEXTS[earlier] not in text
        assert "GEHEIME" not in text  # approval summaries
        assert "Wächterin" not in text  # Story Bible
        assert "Ben (persona_id" in text and "Lea (persona_id" in text
    # Same system prompt in every call, so the prompt cache applies
    assert len({system_text(p) for p in requests.values()}) == 1


def reapprove(slug: str, n: int, text: str) -> None:
    chapters.unlock_for_fix(slug, n)
    chapters.add_version(slug, n, text, "edited")
    chapters.mark_approved(slug, n, "x")


def test_rerun_reuses_recaps_and_reactions(client, book, fakes):
    batch, _calls = fakes
    run(client, book)
    finish(client, book)
    submitted = len(batch.batches)

    job = run(client, book, scope="changed")
    assert job["phase"] == "report"
    assert job["states"] == {"1": "reused", "2": "reused", "3": "reused"}
    assert finish(client, book)["status"] == "ended"
    assert len(batch.batches) == submitted

    reapprove(book, 3, TEXTS[3] + " Ein neuer Satz.")
    job = run(client, book, scope="changed")
    assert job["phase"] == "reactions"  # recaps 1 and 2 are cached
    assert sorted(reaction_requests(batch)) == ["ch-3"]
    finish(client, book)

    reapprove(book, 2, TEXTS[2] + " Noch ein Satz.")
    job = run(client, book, scope="changed")
    assert job["phase"] == "recaps"
    assert sorted(reaction_requests(batch)) == ["ch-2"]
    client.get(f"{base(book)}/run")
    assert sorted(reaction_requests(batch)) == ["ch-2", "ch-3"]  # chapter 3's memory changed

    # A whole-book run reads fresh, reusing only the recaps
    finish(client, book)
    job = run(client, book, scope="all")
    assert job["phase"] == "reactions"
    assert sorted(reaction_requests(batch)) == ["ch-1", "ch-2", "ch-3"]


def test_sample_and_model(client, book, fakes):
    batch, calls = fakes
    job = run(client, book, scope="sample", sample=2, model="haiku")
    assert job["chapters"] == [1, 2] and job["model"] == "claude-haiku-5-5"
    assert sorted(reaction_requests(batch)) == ["ch-1"]  # recap of chapter 1 only
    finish(client, book)
    assert calls[0]["model"] == "claude-haiku-5-5"
    assert client.get(f"{base(book)}/report").json()["chapters"] == [1, 2]


def test_failed_chapter_and_job_states(client, book, fakes):
    batch, _calls = fakes
    run(client, book)
    assert client.post(f"{base(book)}/run", json={}).json()["detail"]["code"] == "beta.job_running"
    batch.fail = {"ch-3"}
    job = finish(client, book)
    assert job["status"] == "ended"
    assert job["states"]["3"] == "failed" and job["errors"]["3"] == "llm.refused"
    assert client.get(f"{base(book)}/report").json()["chapters"] == [1, 2]


def test_errors(client, project, fakes):
    slug = project["slug"]
    assert client.get(f"{base(slug)}/report").json()["detail"]["code"] == "beta.no_report"
    assert client.get(f"{base(slug)}/run").json() is None
    for p in store.list_personas(slug):
        store.delete_persona(slug, p.id)
    response = client.post(f"{base(slug)}/run", json={})
    assert response.json()["detail"]["code"] == "beta.no_personas"
    store.create_persona(slug, PersonaCreate(name="Ida"))
    for n in (1, 2, 3):
        chapters.unlock_for_fix(slug, n)
    response = client.post(f"{base(slug)}/run", json={})
    assert response.json()["detail"]["code"] == "beta.no_chapters"


def test_budget_blocks_the_run(client, book, fakes):
    batch, _calls = fakes
    tracker.set_budget(book, 0.0)
    response = client.post(f"{base(book)}/run", json={})
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "costs.budget_exceeded"
    assert batch.batches == []
    assert client.get(f"{base(book)}/run").json() is None

    estimate = client.get(f"{base(book)}/estimate").json()
    assert estimate["exceeds_budget"] is True


def test_estimate(client, book, fakes):
    full = client.get(f"{base(book)}/estimate").json()
    assert full["action"] == "beta_readers" and full["batch"] is True
    assert full["model"] == "claude-sonnet-5-5"
    assert full["calls"] == 2 + 3 + 1  # recaps, chapters, report
    assert full["cost_usd"] > 0
    sample = client.get(f"{base(book)}/estimate", params={"scope": "sample", "sample": 1}).json()
    assert sample["calls"] == 0 + 1 + 1
    assert sample["input_tokens"] < full["input_tokens"]
    opus = client.get(f"{base(book)}/estimate", params={"model": "opus"}).json()
    assert opus["cost_usd"] > full["cost_usd"]
    generic = client.get(f"/api/projects/{book}/costs/estimate?action=beta_readers").json()
    assert generic["calls"] == full["calls"]
