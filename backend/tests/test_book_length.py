"""Length limits for book planning: per-chapter word targets, outline prompt, warnings."""

import json

import pytest

from app.generation import context, pipeline
from app.llm import client as llm
from app.outline import length
from app.projects import store as projects
from app.projects.models import LengthLimits, Project
from tests.fixtures import DE_PARAGRAPHS, long_text
from tests.helpers.book import CH1, CH2, make_book
from tests.helpers.outline import OUTLINE


def _project(**limits) -> Project:
    return Project.model_validate(
        {
            "slug": "x",
            "title": "X",
            "genre": "fantasy",
            "length": limits,
            "created_at": "2026-01-01T00:00:00Z",
            "updated_at": "2026-01-01T00:00:00Z",
        }
    )


def test_fit_targets_without_limits_keeps_claudes_choice():
    project = _project()
    assert length.fit_targets([2000, None, 5000], project) == [2000, 3000, 5000]


def test_fit_targets_reaches_book_minimum_within_chapter_limits():
    project = _project(book_words_min=100_000, chapter_words_min=2500, chapter_words_max=6000)
    targets = length.fit_targets([1000, 3000, 4000] * 8, project)
    assert sum(targets) >= 100_000
    assert all(2500 <= t <= 6000 and t % length.STEP == 0 for t in targets)
    # The relative lengths stay: longer chapters remain longer
    assert targets[2] > targets[1] >= targets[0]


def test_fit_targets_respects_book_maximum():
    project = _project(book_words_max=30_000)
    targets = length.fit_targets([5000] * 10, project)
    assert sum(targets) <= 30_000


def test_guide_value_follows_book_minimum():
    project = _project(book_words_min=100_000)
    assert length.guide_words(project, 20) == 5000
    assert length.guide_words(project) == 3000


def test_report_lists_issues():
    limits = LengthLimits(book_words_min=10_000, chapter_words_min=2000, chapters_max=2)
    report = length.report({1: 1500, 2: 3000, 3: 3000}, limits)
    assert report.total == 7500
    assert report.issues == ["book_below_min", "chapters_above_max", "chapter_below_min"]
    assert report.short_chapters == [1]


def test_limits_validation(client, project):
    slug = project["slug"]
    bad = client.patch(
        f"/api/projects/{slug}", json={"length": {"book_words_min": 9000, "book_words_max": 8000}}
    )
    assert bad.status_code == 422
    ok = client.patch(f"/api/projects/{slug}", json={"length": {"book_words_min": 100_000}})
    assert ok.json()["length"]["book_words_min"] == 100_000


def test_outline_targets_and_report(client, project):
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"length": {"book_words_min": 10_000}})
    saved = client.put(
        f"/api/projects/{slug}/outline",
        json={"entries": [{"title": "A", "target_words": 2000}, {"title": "B"}]},
    ).json()
    assert saved["entries"][0]["target_words"] == 2000
    assert saved["entries"][1]["target_words"] is None
    # B counts with the guide value: 10 000 / 2 chapters = 5000
    assert saved["length"]["total"] == 7000
    assert saved["length"]["issues"] == ["book_below_min"]

    p = projects.get_project(slug)
    assert context.target_words(p, 1) == 2000
    assert context.target_words(p, 2) == 5000
    target = client.get(f"/api/projects/{slug}/outline/target/2").json()
    assert target == {"words": 5000}


def test_generate_outline_fits_targets_to_limits(client, project):
    slug = project["slug"]
    client.patch(
        f"/api/projects/{slug}",
        json={"length": {"book_words_min": 12_000, "chapters_min": 3, "chapters_max": 5}},
    )
    calls = []
    answer = {
        **OUTLINE,
        "chapters": [{**c, "target_words": 2000} for c in OUTLINE["chapters"]],
    }

    def fake(**kwargs):
        calls.append(kwargs)
        return json.dumps(answer)

    llm.set_llm(fake)
    outline = client.post(f"/api/projects/{slug}/outline/generate", json={}).json()
    prompt = calls[-1]["prompt"]
    assert "zwischen 3 und 5 Kapitel" in prompt
    assert "mindestens 12000 Wörter" in prompt
    assert [e["target_words"] for e in outline["entries"]] == [4000, 4000, 4000]
    assert outline["length"]["issues"] == []


def test_review_and_preflight_warn_about_limits(client, project):
    slug = project["slug"]
    client.patch(
        f"/api/projects/{slug}",
        json={"length": {"book_words_min": 100_000, "chapter_words_min": 1000}},
    )
    make_book(client, slug, [("Eins", CH1), ("Zwei", CH2)])
    report = client.post(f"/api/projects/{slug}/book/review", json={"continuity": False}).json()
    assert all("below_min" in r["flags"] for r in report["drift"])
    assert report["drift"][0]["target_words"] == 3000

    pre = client.get(f"/api/projects/{slug}/book/preflight").json()
    codes = {i["code"] for i in pre["items"]}
    assert {"export.length_book_below_min", "export.length_chapter_below_min"} <= codes
    assert pre["words_min"] == 100_000
    assert all(
        i["severity"] == "warning" for i in pre["items"] if i["code"].startswith("export.length")
    )


def _sse(response) -> list[dict]:
    return [json.loads(b[6:]) for b in response.text.split("\n\n") if b.startswith("data: ")]


def test_expand_lengthens_a_short_chapter(client, project):
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"length": {"chapter_words_min": 4000}})
    make_book(client, slug, [("Eins", CH1)])
    calls = []

    def fake_stream(**kwargs):
        calls.append(kwargs)
        yield CH1 + "\n\n" + CH1

    llm.set_llm(lambda **kwargs: json.dumps({"entities": []}))
    llm.set_stream_llm(fake_stream)
    events = _sse(client.post(f"/api/projects/{slug}/chapters/1/expand"))
    assert events[-1]["type"] == "done", events[-1]
    prompt = calls[0]["prompt"]
    # Raised from the guide value (3000) to the chapter minimum
    assert "mindestens 4000 und höchstens 4600 Wörter" in prompt
    assert CH1.strip()[:40] in prompt
    chapter = events[-1]["chapter"]
    assert chapter["version_count"] == 2
    # An accepted chapter is unlocked and has to pass the checks again
    assert chapter["status"] == "review_pending"
    versions = client.get(f"/api/projects/{slug}/chapters/1").json()["versions"]
    assert versions[0]["kind"] == "regenerated"


@pytest.mark.parametrize(
    ("chapter_max", "upper"),
    [(None, 3250), (3000, 3000), (2800, 2800), (9000, 3250)],
)
def test_expand_names_an_upper_bound(client, project, chapter_max, upper):
    """Target plus 15 %, never above the chapter maximum: "at least" alone went far past it."""
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"length": {"chapter_words_max": chapter_max}})
    client.put(
        f"/api/projects/{slug}/outline", json={"entries": [{"title": "A", "target_words": 2800}]}
    )
    make_book(client, slug, [("Eins", CH1)])

    order = pipeline.prepare(pipeline.Order(slug, 1, expand=True))

    assert f"mindestens 2800 und höchstens {upper} Wörter" in order.feedback
    # Aims at the middle: asked for the lower bound, Claude stayed below it
    words = client.get(f"/api/projects/{slug}/chapters/1").json()["word_count"]
    assert f"um rund {(2800 + upper) // 2 - words} Wörter" in order.feedback


def test_expand_refuses_a_chapter_at_its_target(client, project):
    slug = project["slug"]
    client.put(
        f"/api/projects/{slug}/outline", json={"entries": [{"title": "A", "target_words": 100}]}
    )
    make_book(client, slug, [("Eins", long_text(DE_PARAGRAPHS))])
    events = _sse(client.post(f"/api/projects/{slug}/chapters/1/expand"))
    assert events == [{"type": "error", "code": "chapter.not_short", "params": events[0]["params"]}]
    assert events[0]["params"]["target"] == 100


def test_expand_uses_the_chapters_word_count_at_the_boundary(client, project):
    """The UI shows Expand while chapter.word_count < target; the backend must agree."""
    slug = project["slug"]
    # Hyphens, apostrophes and numbers are where word counters tend to differ
    text = long_text(DE_PARAGRAPHS) + "\n\nDer Halb-Elf sagt's: 42 Schritte, nicht mehr."
    make_book(client, slug, [("Eins", text)])
    words = client.get(f"/api/projects/{slug}/chapters/1").json()["word_count"]

    def expand_with_target(target: int) -> list[dict]:
        client.put(
            f"/api/projects/{slug}/outline",
            json={"entries": [{"title": "A", "target_words": target}]},
        )
        assert pipeline.expand_target(projects.get_project(slug), 1) == target
        return _sse(client.post(f"/api/projects/{slug}/chapters/1/expand"))

    # Button hidden (word_count == target): the backend refuses with the same count
    events = expand_with_target(words)
    assert events[0]["code"] == "chapter.not_short"
    assert events[0]["params"]["words"] == words
    # Button shown (word_count == target - 1): the backend accepts
    llm.set_llm(lambda **kwargs: json.dumps({"entities": []}))
    llm.set_stream_llm(lambda **kwargs: iter([text]))
    events = expand_with_target(words + 1)
    assert events[-1]["type"] == "done", events[-1]
