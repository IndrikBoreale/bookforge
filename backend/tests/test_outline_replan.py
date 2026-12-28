"""A new outline knows the threads and setups that stay, and moves their planned end (#532)."""

import pytest

from app.outline import generate, store
from app.outline.models import SetupInput, ThreadEvent, ThreadInput
from tests.helpers.llm import FakeLLM
from tests.helpers.outline import approve_chapter

OPENED = [ThreadEvent(chapter=1, kind="opened", auto=True)]


@pytest.fixture
def slug(client, project):
    """One written chapter, planned from an outline of 10."""
    approve_chapter(project["slug"], 1)
    return project["slug"]


def thread(slug: str, title: str, **values) -> int:
    data = {"proposed": True, "events": OPENED, "planned_resolve_chapter": 10} | values
    return store.create_thread(slug, ThreadInput(title=title, **data)).id


def setup(slug: str, description: str, **values) -> int:
    data = {"proposed": True, "planted_chapter": 1, "payoff_chapter": 10} | values
    return store.create_setup(slug, SetupInput(description=description, **data)).id


def generated(slug: str, chapters: int = 25, threads=(), setups=(), **kept) -> str:
    """Generates an outline and returns the prompt."""
    chapter = {"title": "", "goal": "Ziel", "events": "", "pov": "", "target_words": 0}
    answer = {"chapters": [chapter] * chapters, "threads": list(threads), "setups": list(setups)}
    llm = FakeLLM({"chapters": answer | kept}).install()
    generate.generate_outline(slug, chapters)
    return llm.calls[-1]["prompt"]


def ends(slug: str) -> dict[str, int | None]:
    found = {t.title: t.planned_resolve_chapter for t in store.list_threads(slug)}
    return found | {s.description: s.payoff_chapter for s in store.list_setups(slug)}


def test_kept_proposals_follow_the_new_outline(slug):
    signal, key = thread(slug, "Signal"), setup(slug, "Schlüssel")

    prompt = generated(
        slug,
        kept_threads=[{"id": signal, "resolved_chapter": 24}],
        kept_setups=[{"id": key, "payoff_chapter": 20}],
    )

    assert f"[{signal}] **Signal" in prompt and f"[{key}] Schlüssel" in prompt
    assert ends(slug) == {"Signal": 24, "Schlüssel": 20}
    assert store.get_thread(slug, signal).events == OPENED


def test_what_the_author_confirmed_is_known_but_stays(slug):
    signal = thread(slug, "Signal", proposed=False)
    key = setup(slug, "Schlüssel", proposed=False)

    prompt = generated(
        slug,
        kept_threads=[{"id": signal, "resolved_chapter": 24}],
        kept_setups=[{"id": key, "payoff_chapter": 20}],
    )

    assert "**Signal" in prompt and "Schlüssel" in prompt
    assert ends(slug) == {"Signal": 10, "Schlüssel": 10}


def test_what_is_over_keeps_its_plan(slug):
    signal = thread(slug, "Signal", status="resolved")
    key = setup(slug, "Schlüssel", status="paid_off", resolved_chapter=1)
    thread(slug, "Offen")  # So that Claude is asked at all

    generated(
        slug,
        kept_threads=[{"id": signal, "resolved_chapter": 24}],
        kept_setups=[{"id": key, "payoff_chapter": 20}],
    )

    assert ends(slug) == {"Signal": 10, "Schlüssel": 10, "Offen": 10}


@pytest.mark.parametrize("chapter", [0, 1, 26])
def test_a_chapter_that_cannot_be_the_end_means_flexible(slug, chapter):
    """0, one already written and one the outline does not have."""
    signal, key = thread(slug, "Signal"), setup(slug, "Schlüssel")

    generated(
        slug,
        kept_threads=[{"id": signal, "resolved_chapter": chapter}],
        kept_setups=[{"id": key, "payoff_chapter": chapter}],
    )

    assert ends(slug) == {"Signal": None, "Schlüssel": None}


def test_an_end_the_shorter_outline_does_not_have_goes_without_an_answer(slug):
    thread(slug, "Signal")
    thread(slug, "Fluch", planned_resolve_chapter=4)

    generated(slug, chapters=5)

    assert ends(slug) == {"Signal": None, "Fluch": 4}


def test_an_end_before_the_planned_opening_means_flexible(slug):
    signal = thread(slug, "Signal", planned_open_chapter=8)

    generated(slug, kept_threads=[{"id": signal, "resolved_chapter": 5}])

    assert ends(slug) == {"Signal": None}


def test_proposals_that_are_replaced_are_not_shown_as_known(slug):
    thread(slug, "Alter Plan", events=[])
    setup(slug, "Alter Hinweis", planted_chapter=3)

    prompt = generated(slug, threads=[{"title": "Neuer Plan", "description": ""}])

    assert "Alter" not in prompt and "kept_threads" not in prompt
    assert ends(slug) == {"Neuer Plan": None}
