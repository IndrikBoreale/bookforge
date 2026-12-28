import io
import json

import pytest
from docx import Document

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.errors import AppError
from app.llm import client as llm
from tests.helpers.llm import FakeBatch
from tests.helpers.threads import run_inline

CH1 = "Mara ging durch den Schwarzwald zur Leuchtturmwache.\n\n* * *\n\n„Komm“, sagte Jonas."
CH2 = "Am Morgen lag Nebel über dem Schwarzwald."


BOOK_INFO = {
    "title": "The Misty Coast",
    "subtitle": "A Novel",
    "acknowledgements": "Thanks to all.",
    "about_author": "",
}


def translated(custom_id: str, params: dict) -> dict:
    if custom_id == "book":
        return BOOK_INFO
    n = custom_id.split("-")[1]
    text = f"Chapter {n} in English. Mara walked to the Black Forest."
    return {"title": "The Light" if n == "1" else "", "text": text}


GLOSSARY = {
    "entries": [
        {
            "source_id": 1,
            "name": "Mara Lindqvist",
            "aliases": ["Mara"],
            "description": "A keeper.",
            "keep": True,
            "reason": "Personal name",
        },
        {
            "source_id": 2,
            "name": "Black Forest",
            "aliases": [],
            "description": "A forest.",
            "keep": False,
            "reason": "Well-known place",
        },
        {
            "source_id": 3,
            "name": "Lighthouse Watch",
            "aliases": ["the Watch"],
            "description": "An order.",
            "keep": False,
            "reason": "Meaningful name",
        },
    ]
}


@pytest.fixture
def fakes():
    batch = FakeBatch(translated, pending=1)
    calls = []

    def fake_llm(**kwargs):
        calls.append(kwargs)
        if "Story bible (German)" in kwargs["prompt"]:
            return json.dumps(GLOSSARY)
        if "Translate the chapter" in kwargs["prompt"]:
            return json.dumps({"title": "The Light, revised", "text": "Revised English text."})
        raise AssertionError(kwargs["prompt"][-200:])

    llm.set_llm(fake_llm)
    llm.set_batch(batch.submit, batch.poll)
    return batch, calls


@pytest.fixture
def source(client, project):
    slug = project["slug"]
    client.patch(
        f"/api/projects/{slug}",
        json={
            "book": {
                "author": "Ada Autorin",
                "subtitle": "Ein Roman",
                "acknowledgements": "Danke an alle.",
                "imprint": "Ada\nStraße 1",
            },
            "dictionary": ["Skarvik"],
        },
    )
    for body in (
        {"type": "character", "name": "Mara Lindqvist", "aliases": ["Mara"]},
        {"type": "place", "name": "Schwarzwald"},
        {"type": "organization", "name": "Leuchtturmwache", "aliases": ["die Wache"]},
    ):
        client.post(f"/api/projects/{slug}/bible", json=body)
    for i, (title, text) in enumerate([("Das Licht", CH1), ("", CH2)], start=1):
        chapters.create_chapter(slug, ChapterCreate(title=title))
        chapters.add_version(slug, i, text, "generated")
        chapters.mark_approved(slug, i, f"Zusammenfassung {i}")
    return slug


def create(client, source):
    response = client.post(f"/api/projects/{source}/translations")
    assert response.status_code == 201
    return response.json()


def test_create_translation_project(client, source):
    target = create(client, source)
    assert target["slug"] == f"{source}-en"
    assert target["language"] == "en"
    assert target["translation_of"] == source
    assert target["book"]["author"] == "Ada Autorin"
    assert target["book"]["imprint"] == "Ada\nStraße 1"
    assert target["book"]["subtitle"] == ""
    assert target["dictionary"] == ["Skarvik"]
    assert target["genre"] == "fantasy"
    assert client.get(f"/api/projects/{source}/translations").json()["slug"] == target["slug"]

    again = client.post(f"/api/projects/{source}/translations")
    assert again.status_code == 409
    nested = client.post(f"/api/projects/{target['slug']}/translations")
    assert nested.json()["detail"]["code"] == "translation.is_translation"
    # In a translation project, chapters only come from the original
    blocked = client.post(f"/api/projects/{target['slug']}/chapters", json={})
    assert blocked.json()["detail"]["code"] == "translation.chapters_from_source"


def test_glossary_flow(client, source, fakes):
    slug = create(client, source)["slug"]
    glossary = client.post(f"/api/projects/{slug}/translation/glossary").json()
    by_name = {g["source_name"]: g for g in glossary}
    assert by_name["Mara Lindqvist"]["keep"] is True
    assert by_name["Schwarzwald"]["name"] == "Black Forest"
    assert all(g["status"] == "proposed" for g in glossary)

    blocked = client.post(f"/api/projects/{slug}/translation/start")
    assert blocked.json()["detail"]["code"] == "translation.glossary_open"

    edited = client.patch(
        f"/api/projects/{slug}/translation/glossary/3",
        json={"name": "Lighthouse Guard", "status": "confirmed"},
    ).json()
    assert edited["name"] == "Lighthouse Guard"
    client.post(f"/api/projects/{slug}/translation/glossary/confirm")

    bible = {e["name"]: e for e in client.get(f"/api/projects/{slug}/bible").json()}
    assert set(bible) == {"Mara Lindqvist", "Black Forest", "Lighthouse Guard"}
    assert bible["Lighthouse Guard"]["aliases"] == ["the Watch"]

    # Confirmed entries are kept when generating again
    again = client.post(f"/api/projects/{slug}/translation/glossary").json()
    assert {g["source_name"]: g["name"] for g in again}["Leuchtturmwache"] == "Lighthouse Guard"


def test_batch_translation(client, source, fakes, tmp_path):
    batch, _calls = fakes
    slug = create(client, source)["slug"]
    client.post(f"/api/projects/{slug}/translation/glossary")
    client.post(f"/api/projects/{slug}/translation/glossary/confirm")

    job = client.post(f"/api/projects/{slug}/translation/start").json()
    assert job["status"] == "in_progress"
    assert job["chapters"] == {"1": "pending", "2": "pending"}
    assert [r["custom_id"] for r in batch.requests] == ["ch-1", "ch-2", "book"]
    params = batch.requests[0]["params"]
    assert "fallbacks" not in params and "betas" not in params
    assert params["output_config"]["format"]["type"] == "json_schema"
    assert "Schwarzwald -> Black Forest" in params["system"][0]["text"]
    assert params["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "Mara ging durch den Schwarzwald" in params["messages"][0]["content"]
    assert "Zusammenfassung 1" in batch.requests[1]["params"]["messages"][0]["content"]

    running = client.post(f"/api/projects/{slug}/translation/start")
    assert running.json()["detail"]["code"] == "translation.job_running"

    assert client.get(f"/api/projects/{slug}/translation/job").json()["status"] == "in_progress"
    done = client.get(f"/api/projects/{slug}/translation/job").json()
    assert done["status"] == "ended"
    assert done["chapters"] == {"1": "done", "2": "done"}

    ch1 = client.get(f"/api/projects/{slug}/chapters/1").json()
    assert ch1["title"] == "The Light"
    assert ch1["content"].startswith("Chapter 1 in English")
    assert ch1["versions"][0]["kind"] == "translated"
    assert client.get(f"/api/projects/{slug}/chapters/2").json()["title"] == ""
    project = client.get(f"/api/projects/{slug}").json()
    assert project["book"]["subtitle"] == "A Novel"
    assert project["title"] == "The Misty Coast"
    assert "## Title\n\nDie Nebelküste" in batch.requests[-1]["params"]["messages"][0]["content"]
    assert project["book"]["acknowledgements"] == "Thanks to all."

    # Approval without summary, every chapter can be reopened
    for n in (1, 2):
        approved = client.post(f"/api/projects/{slug}/chapters/{n}/approve").json()
        assert approved["status"] == "approved" and approved["summary"] == ""
    assert (
        client.post(f"/api/projects/{slug}/chapters/1/reopen").json()["status"] == "review_pending"
    )
    client.post(f"/api/projects/{slug}/chapters/1/approve")

    doc = Document(io.BytesIO(client.post(f"/api/projects/{slug}/book/export/docx").content))
    texts = [p.text for p in doc.paragraphs]
    assert "Chapter 1\nThe Light" in texts and "Chapter 2" in texts
    assert "Acknowledgements" in texts and "A Novel" in texts
    assert texts[0] == "The Misty Coast"


def test_failed_chapter_and_retranslate(client, source, fakes, monkeypatch):
    run_inline(monkeypatch)
    batch, calls = fakes
    batch.fail = {"ch-2"}
    answer = llm._llm

    def refused_again(**kwargs):
        """The direct repeat of the refused chapter is refused too; a retranslation is not."""
        if "Translate the chapter" in kwargs["prompt"] and "Less formal" not in kwargs["prompt"]:
            raise AppError(422, "llm.refused")
        return answer(**kwargs)

    llm.set_llm(refused_again)
    slug = create(client, source)["slug"]
    client.post(f"/api/projects/{slug}/translation/glossary")
    client.post(f"/api/projects/{slug}/translation/glossary/confirm")
    client.post(f"/api/projects/{slug}/translation/start")
    for _ in range(3):  # Still pending, the repeat starts, both have ended
        done = client.get(f"/api/projects/{slug}/translation/job").json()
    assert done["chapters"]["2"] == "failed"
    assert done["errors"]["2"] == "llm.refused"
    assert client.get(f"/api/projects/{slug}/chapters/2").json()["versions"] == []

    fixed = client.post(
        f"/api/projects/{slug}/translation/chapters/1/retranslate",
        json={"feedback": "Less formal"},
    ).json()
    assert fixed["content"] == "Revised English text."
    assert fixed["title"] == "The Light, revised"
    prompt = calls[-1]["prompt"]
    assert "Less formal" in prompt and "Chapter 1 in English" in prompt

    source_view = client.get(f"/api/projects/{slug}/translation/chapters/1/source").json()
    assert source_view["title"] == "Das Licht" and source_view["content"] == CH1

    # Writing and scene plan are locked in translations
    events = client.post(f"/api/projects/{slug}/chapters/1/draft", json={}).text
    assert "translation.use_retranslate" in events


def test_no_retranslation_of_a_chapter_the_running_batch_translates(client, source, fakes):
    """It would be paid twice, and the batch would add its text on top."""
    batch, calls = fakes
    slug = create(client, source)["slug"]
    chapters.ensure_chapter(slug, 1)
    chapters.reopen(source, 2)
    client.post(f"/api/projects/{slug}/translation/glossary")
    client.post(f"/api/projects/{slug}/translation/glossary/confirm")
    batch.pending = 0
    assert client.post(f"/api/projects/{slug}/translation/start").status_code == 200
    chapters.mark_approved(source, 2, "Zusammenfassung 2")
    chapters.ensure_chapter(slug, 2)
    before = len(calls)

    def retranslate(number: int):
        path = f"/api/projects/{slug}/translation/chapters/{number}/retranslate"
        return client.post(path, json={"feedback": ""})

    refused = retranslate(1)
    assert refused.status_code == 409
    assert refused.json()["detail"]["code"] == "translation.job_running"
    assert len(calls) == before
    assert retranslate(2).status_code == 200  # Not part of the batch

    assert client.get(f"/api/projects/{slug}/translation/job").json()["status"] == "ended"
    assert len(client.get(f"/api/projects/{slug}/chapters/1").json()["versions"]) == 1
    assert retranslate(1).status_code == 200


def test_glossary_check_finds_german_names(client, source, fakes):
    slug = create(client, source)["slug"]
    client.post(f"/api/projects/{slug}/translation/glossary")
    client.post(f"/api/projects/{slug}/translation/glossary/confirm")
    client.post(f"/api/projects/{slug}/translation/start")
    client.get(f"/api/projects/{slug}/translation/job")
    client.get(f"/api/projects/{slug}/translation/job")
    client.put(
        f"/api/projects/{slug}/chapters/1/content",
        json={"content": "Mara walked through the Schwarzwald to die Wache."},
    )
    report = client.post(f"/api/projects/{slug}/chapters/1/check").json()
    glossary = [i for i in report["issues"] if i["rule_id"] == "BF:GLOSSARY"]
    assert [(i["text"], i["replacements"]) for i in glossary] == [
        ("Schwarzwald", ["Black Forest"]),
        ("die Wache", ["Lighthouse Watch"]),
    ]
    # Mara stays (keep) and is not reported
    assert not any(i["text"] == "Mara" for i in report["issues"])


def test_translation_requires_api_key(client, source):
    slug = create(client, source)["slug"]
    response = client.post(f"/api/projects/{slug}/translation/glossary")
    assert response.json()["detail"]["code"] == "llm.no_api_key"


def test_only_translation_projects(client, source):
    response = client.get(f"/api/projects/{source}/translation")
    assert response.json()["detail"]["code"] == "translation.not_translation"


def test_concurrent_polls_apply_results_once(client, source, fakes):
    """A second poll arriving while the first one takes over the ended batch must not store
    the translations a second time."""
    batch, _calls = fakes
    slug = create(client, source)["slug"]
    client.post(f"/api/projects/{slug}/translation/glossary")
    client.post(f"/api/projects/{slug}/translation/glossary/confirm")
    client.post(f"/api/projects/{slug}/translation/start")
    batch.polls, batch.pending = 1, 0  # The next poll reports the batch as ended
    ended = batch.poll

    def overlapping_poll(batch_id):
        result = ended(batch_id)
        if batch.polls == 2:
            client.get(f"/api/projects/{slug}/translation/job")  # Arrives meanwhile
        return result

    llm.set_batch(batch.submit, overlapping_poll)
    assert client.get(f"/api/projects/{slug}/translation/job").json()["status"] == "ended"
    kinds = [v["kind"] for v in client.get(f"/api/projects/{slug}/chapters/1").json()["versions"]]
    assert kinds.count("translated") == 1
