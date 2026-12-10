"""M25: the draft context split into named parts."""

from app.generation import context, pipeline
from app.projects import store as projects
from tests.helpers.chapters import sse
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


def test_unknown_chapter(client, project):
    response = client.get(f"/api/projects/{project['slug']}/chapters/9/context")
    assert response.status_code == 404


def test_excluded_parts_are_listed_but_not_counted(client, book):
    _setup(client, book)
    full = client.get(f"/api/projects/{book}/chapters/2/context").json()
    cut = client.get(f"/api/projects/{book}/chapters/2/context?exclude=summaries").json()
    summaries = next(s for s in cut["sections"] if s["key"] == "summaries")
    assert summaries["excludable"] and summaries["excluded"]
    assert not next(s for s in cut["sections"] if s["key"] == "brief")["excludable"]
    assert cut["tokens"] == full["tokens"] - summaries["tokens"]
    assert cut["estimate"]["input_tokens"] < full["estimate"]["input_tokens"]
    bad = client.get(f"/api/projects/{book}/chapters/2/context?exclude=bible")
    assert bad.status_code == 422


def test_draft_leaves_excluded_parts_out(client, book, claude):
    _setup(client, book)
    from tests.workflow import accept

    client.post(f"/api/projects/{book}/chapters/1/draft", json={})
    accept(client, book, 1)
    ready_to_write(client, book, 2)
    claude.stream_calls.clear()
    response = client.post(
        f"/api/projects/{book}/chapters/2/draft", json={"exclude": ["summaries", "previous_end"]}
    )
    assert response.status_code == 200
    project = projects.get_project(book)
    assert sse(response)[-1]["type"] == "done"
    sent = claude.stream_calls[-1]["prompt"]
    parts = dict(context.chapter_sections(project, 2))
    assert parts["summaries"] not in sent and parts["previous_end"] not in sent
    assert parts["brief"] in sent


def test_scene_counter_across_chunks():
    counter = pipeline.SceneCounter()
    assert counter.feed("Erste Szene.\n* *") is None
    assert counter.feed(" *\nZweite") == 1
    assert counter.feed(" Szene.\n\n***\n") == 2
    assert counter.feed("Ein Satz mit * * * mitten drin.\n") is None


def test_draft_stream_reports_phases_scenes_and_usage(client, book, claude):
    claude.chapter_text = "Mara wacht.\n\n* * *\n\nJonas ruft.\n\n* * *\n\nDas Licht brennt."
    _setup(client, book)
    response = client.post(f"/api/projects/{book}/chapters/1/draft", json={})
    events = sse(response, progress=True)
    phases = [e["phase"] for e in events if e["type"] == "phase"]
    assert phases == ["context", "writing", "saving", "extracting"]
    assert [e["index"] for e in events if e["type"] == "scene"] == [1, 2]
    kinds = [e["type"] for e in events]
    assert kinds.index("usage") == len(kinds) - 2 and kinds[-1] == "done"
    usage = next(e for e in events if e["type"] == "usage")
    assert {"input_tokens", "output_tokens", "cost_usd", "calls"} <= usage.keys()
