"""One shared Claude call at approval (generation/approval.py) for the summary, the
timeline proposal and the plot tracking."""

from app.chapters import store as chapters
from app.generation import approval
from app.generation.prompts import T
from app.llm.blocks import system_text
from app.outline import tracking
from app.timeline import service as timeline
from tests.helpers.chapters import draft
from tests.helpers.llm import FakeLLM
from tests.workflow import accept

TIMELINE = {
    "time_anchor": "Tag 1, Abend",
    "duration": "eine Stunde",
    "events": ["Mara entzündet das Licht"],
    "states": [],
}
TRACKING = {
    "thread_events": [],
    "new_threads": [{"title": "Das Signal", "description": "Wer sendet?", "note": "Licht"}],
    "new_setups": [],
    "payoffs": [],
}


class SharedClaude(FakeLLM):
    """Answers the shared call itself (conftest would split it for older fakes)."""

    splits_approval = True


def _shared(timeline_answer=TIMELINE, tracking_answer=TRACKING) -> SharedClaude:
    # The drafted chapter brings its characters into the Bible, so relationships are asked too
    answer = {"summary": "Mara entzündet das Licht.", "relations": {"relations": []}}
    if timeline_answer is not None:
        answer["timeline"] = timeline_answer
    if tracking_answer is not None:
        answer["tracking"] = tracking_answer
    return SharedClaude({"summary": answer})


def _approve(client, slug: str, fake: FakeLLM) -> None:
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    draft(client, slug, 1)
    fake.install()
    response = accept(client, slug, 1)
    assert response.status_code == 200, response.text


def test_approval_sends_the_chapter_once_for_summary_timeline_and_tracking(client, project, claude):
    slug = project["slug"]
    fake = _shared()
    _approve(client, slug, fake)

    shared = fake.calls_for("summary")
    assert len(shared) == 1
    call = shared[0]
    assert set(call["schema"]["properties"]) == {
        "summary",
        "timeline",
        "tracking",
        "relations",
    }
    # Chapter first, then the parts' context, then the tasks
    assert call["prompt"].index(chapters.current_content(slug, 1)) < call["prompt"].index(
        "### timeline"
    )
    summary_system = T["de"]["summary_system"]
    assert [c for c in fake.calls if summary_system in system_text(c["system"])] == [call]
    assert chapters.get_chapter(slug, 1).summary == "Mara entzündet das Licht."
    # The hooks used the shared answer: timeline and tracking are stored without own calls
    assert not fake.calls_for(timeline._Proposal) and not fake.calls_for(tracking._Tracking)
    entry = client.get(f"/api/projects/{slug}/timeline").json()["chapters"][0]["timeline"]
    assert entry["time_anchor"] == "Tag 1, Abend"
    threads = client.get(f"/api/projects/{slug}/threads").json()
    assert [t["title"] for t in threads] == ["Das Signal"]


def test_part_missing_from_the_answer_falls_back_to_its_own_call(client, project, claude):
    slug = project["slug"]
    fake = _shared(tracking_answer=None)
    fake.answers[tracking._Tracking] = TRACKING
    _approve(client, slug, fake)
    assert chapters.get_chapter(slug, 1).status == "approved"
    assert len(fake.calls_for(tracking._Tracking)) == 1
    assert not fake.calls_for(timeline._Proposal)


def test_answer_is_used_once_and_only_for_the_same_text(client, project, claude):
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    draft(client, slug, 1)
    _shared().install()
    approval._results.clear()
    approval.analyse(slug, 1)
    assert isinstance(approval.take(slug, 1, "timeline"), timeline._Proposal)
    assert approval.take(slug, 1, "timeline") is None
    chapters.add_version(slug, 1, "Ein ganz anderer Text.", "edited")
    assert approval.take(slug, 1, "tracking") is None


def test_shared_schema_embeds_the_part_schemas():
    schema, _model = approval.answer_models(["timeline", "tracking"])
    assert list(schema["properties"]) == ["summary", "timeline", "tracking"]
    assert schema["properties"]["timeline"] == timeline.PROPOSE_SCHEMA
    assert schema["properties"]["tracking"] == tracking.TRACK_SCHEMA
    assert sorted(schema["required"]) == ["summary", "timeline", "tracking"]
