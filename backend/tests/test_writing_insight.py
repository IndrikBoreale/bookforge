"""M25: the draft context split into named parts."""

from app.generation import context, pipeline
from app.projects import store as projects
from tests.workflow import ready_to_write


def _setup(client, book):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Licht", "brief": "Abend"})
    ready_to_write(client, book, 1)
    client.post(f"/api/projects/{book}/chapters", json={"title": "Sturm", "brief": "Nacht"})


def test_sections_join_to_the_prompt(client, book):
    _setup(client, book)
    project = projects.get_project(book)
    system = context.system_sections(project)
    chapter = context.chapter_sections(project, 2)
    assert context.join(system) == context.system_prompt(project)
    assert context.join(chapter) == context.chapter_context(project, 2)
    keys = [k for k, _ in system]
    assert keys[0] == "role" and "script" in keys and keys[-1] == "bible"
    assert [k for k, _ in chapter][:3] == ["summaries", "heading", "brief"]


def test_context_report(client, book):
    _setup(client, book)
    response = client.get(f"/api/projects/{book}/chapters/2/context")
    assert response.status_code == 200, response.text
    report = response.json()
    parts = {s["key"]: s for s in report["sections"]}
    assert parts["bible"]["part"] == "system"
    assert parts["brief"]["part"] == "chapter" and "Nacht" in parts["brief"]["preview"]
    assert parts["task"]["part"] == "task" and parts["task"]["tokens"] > 0
    assert report["tokens"] == sum(s["tokens"] for s in report["sections"])
    assert report["estimate"]["action"] == "draft" and report["estimate"]["cost_usd"] > 0

    system, prompt, _ = pipeline._draft_prompt(book, 2, "")
    total = sum(s["chars"] for s in report["sections"] if s["part"] != "task")
    assert total <= len(system) + len(prompt)


def test_long_sections_are_cut_in_the_preview(client, book):
    _setup(client, book)
    long = "Wort " * 400
    client.patch(f"/api/projects/{book}/chapters/2", json={"beats": long})
    report = client.get(f"/api/projects/{book}/chapters/2/context").json()
    beats = next(s for s in report["sections"] if s["key"] == "beats")
    assert beats["chars"] > 2000 and len(beats["preview"]) < 700
    assert beats["preview"].endswith("…")


def test_unknown_chapter(client, book):
    response = client.get(f"/api/projects/{book}/chapters/9/context")
    assert response.status_code == 404
