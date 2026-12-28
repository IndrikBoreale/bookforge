"""Chapters that stay when Claude proposes the outline again."""

import pytest

from app.llm import client as client_module
from app.outline import length, store
from app.outline.models import OutlineEntryInput
from app.projects import store as projects
from tests.helpers.llm import FakeLLM
from tests.helpers.outline import approve_chapter


@pytest.fixture
def slug(client, project):
    """An outline of 4 chapters, 2 and 4 pinned."""
    slug = project["slug"]
    entries = [
        OutlineEntryInput(
            title=f"Alt {n}", goal=f"Ziel {n}", notes=f"N{n}", target_words=2000, pinned=n in (2, 4)
        )
        for n in range(1, 5)
    ]
    store.save_outline(slug, entries, 4)
    return slug


def claude(*numbers: int, words: int = 3000) -> FakeLLM:
    chapter = {"goal": "", "events": "", "pov": "", "target_words": words}
    chapters = [{"number": n, "title": f"Neu {n}", **chapter} for n in numbers]
    return FakeLLM({"chapters": {"chapters": chapters, "threads": [], "setups": []}}).install()


def generate(client, slug: str, **data):
    return client.post(f"/api/projects/{slug}/outline/generate", json=data)


def titles(slug: str) -> list[str]:
    return [e.title for e in store.get_outline(slug).entries]


def test_pinned_chapters_stay_and_claude_writes_only_the_others(client, slug):
    before = store.get_outline(slug).entries
    llm = claude(1, 3)

    answer = generate(client, slug, target_chapters=4).json()

    after = store.get_outline(slug).entries
    assert [e["title"] for e in answer["entries"]] == ["Neu 1", "Alt 2", "Neu 3", "Alt 4"]
    assert (after[1], after[3]) == (before[1], before[3])  # Notes, word target and pin included
    assert [e.pinned for e in after] == [False, True, False, True]
    prompt = llm.calls[-1]["prompt"]
    fixed, others = prompt.split("Bisheriger Buchplan")
    assert "Alt 2" in fixed and "Alt 4" in fixed and "Alt 1" not in fixed
    assert "Alt 1" in others and "Alt 2" not in others
    assert "stehen schon fest: 2, 4." in others


def test_without_kept_chapters_the_whole_outline_is_written(client, slug):
    store.save_outline(slug, [OutlineEntryInput(title="Alt")])
    llm = claude(1, 2)
    generate(client, slug)
    assert titles(slug) == ["Neu 1", "Neu 2"]
    assert "Fixierte Kapitel" not in llm.calls[-1]["prompt"]
    assert "number" not in str(llm.calls[-1]["schema"])


@pytest.mark.parametrize(
    ("numbers", "expected"),
    [
        ((1, 2, 3, 4), ["Neu 1", "Alt 2", "Neu 3", "Alt 4"]),  # Answers for kept chapters go
        ((5, 3, 1), ["Neu 1", "Alt 2", "Neu 3", "Alt 4", "Neu 5"]),
        ((0, 0), ["Neu 0", "Alt 2", "Neu 0", "Alt 4"]),
    ],
)
def test_new_chapters_fill_the_places_between(client, slug, numbers, expected):
    claude(*numbers)
    assert generate(client, slug).status_code == 200
    assert titles(slug) == expected


@pytest.mark.parametrize(
    ("numbers", "code"),
    [
        ((1,), "incomplete"),  # Too few for chapter 4
        ((1, 3, 6), "incomplete"),  # "Neu 6" follows a chapter 5 that is missing
        ((1, 1, 3), "incomplete"),  # "Neu 3" would land behind chapter 4
        ((2, 4), "empty"),
    ],
)
def test_an_answer_that_does_not_fit_between_the_kept_chapters_changes_nothing(
    client, slug, numbers, code
):
    before = store.get_outline(slug)
    claude(*numbers)
    response = generate(client, slug)
    assert (response.status_code, response.json()["detail"]["code"]) == (409, f"outline.{code}")
    assert store.get_outline(slug) == before


def test_what_cannot_work_is_refused_before_claude_is_asked(client, slug):
    llm = claude(1)
    response = generate(client, slug, target_chapters=3)
    assert response.json()["detail"] == {
        "code": "outline.pinned_beyond_target",
        "params": {"number": 4, "target": 3},
    }
    entries = [OutlineEntryInput(title=f"Alt {n}", pinned=True) for n in (1, 2)]
    store.save_outline(slug, entries)
    for target in (None, 2):
        response = generate(client, slug, target_chapters=target)
        assert response.json()["detail"]["code"] == "outline.nothing_to_plan"
    assert llm.calls == []


def test_an_approved_outline_can_be_continued_without_a_number(client, slug):
    store.save_outline(slug, [OutlineEntryInput(title="Alt")])
    approve_chapter(slug, 1)
    claude(2, 3)
    generate(client, slug)
    assert titles(slug) == ["K1", "Neu 2", "Neu 3"]


@pytest.mark.parametrize("edit", [{"notes": "Neu notiert"}, {"pinned": False}])
def test_an_outline_changed_while_claude_plans_is_not_overwritten(client, slug, edit):
    entries = [OutlineEntryInput(**e.model_dump()) for e in store.get_outline(slug).entries]
    entries[1] = entries[1].model_copy(update=edit)
    llm = claude(1, 3)
    answer = llm.__call__

    def meanwhile(**kwargs):
        store.save_outline(slug, entries, 4)
        return answer(**kwargs)

    client_module.set_llm(meanwhile)
    response = generate(client, slug)
    assert response.json()["detail"]["code"] == "outline.changed"
    assert titles(slug) == ["Alt 1", "Alt 2", "Alt 3", "Alt 4"]
    assert store.get_outline(slug).entries[1].model_dump().items() >= edit.items()


def test_a_fully_pinned_outline_can_grow(client, slug):
    store.save_outline(slug, [OutlineEntryInput(title=f"Alt {n}", pinned=True) for n in (1, 2)])
    claude(3)
    generate(client, slug, target_chapters=3)
    assert titles(slug) == ["Alt 1", "Alt 2", "Neu 3"]


def test_approved_chapters_stay_without_a_pin(client, slug):
    approve_chapter(slug, 1)
    outline = client.get(f"/api/projects/{slug}/outline").json()
    assert outline["fixed"] == [1]
    llm = claude(3)
    generate(client, slug)
    assert titles(slug) == ["K1", "Alt 2", "Neu 3", "Alt 4"]
    assert "stehen schon fest: 1, 2, 4." in llm.calls[-1]["prompt"]


def test_the_pin_moves_with_its_chapter(client, slug):
    url = f"/api/projects/{slug}/outline"
    entries = client.get(url).json()["entries"]
    moved = [{**e, "source": e["number"]} for e in (entries[1], entries[0], *entries[2:])]
    saved = client.put(url, json={"entries": moved}).json()["entries"]
    assert [(e["title"], e["pinned"]) for e in saved[:2]] == [("Alt 2", True), ("Alt 1", False)]


def test_word_targets_of_kept_chapters_count_but_stay(client, slug):
    client.patch(f"/api/projects/{slug}", json={"length": {"book_words_min": 12_000}})
    claude(1, 3, words=1000)
    generate(client, slug)
    words = [e.target_words for e in store.get_outline(slug).entries]
    assert words == [4000, 2000, 4000, 2000]


@pytest.mark.parametrize(
    ("limits", "expected"),
    [
        ({"book_words_max": 3000}, 3000),  # Nothing left: the length report warns instead
        ({"book_words_max": 4200}, 3000),  # 200 words are no chapter
        ({"book_words_max": 6500}, 2500),
        ({"book_words_max": 4200, "chapter_words_max": 2500}, 2500),
    ],
)
def test_kept_chapters_never_squeeze_the_others_to_nothing(client, slug, limits, expected):
    client.patch(f"/api/projects/{slug}", json={"length": limits})
    project = projects.get_project(slug)
    assert length.fit_targets([3000, 2000, 2000], project, {1, 2}) == [expected, 2000, 2000]
