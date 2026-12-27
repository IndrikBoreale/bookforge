"""The invented cases: numbers as in docs/features/costs.md, and every expected quote and name
really is in its text. A wrong expectation would spoil a comparison without anybody noticing."""

import re
from collections import Counter
from itertools import combinations
from pathlib import Path

import pytest

from evals.cases import BUILT_IN, Case, load, pick, read_case, span
from evals.graders.matching import name_key, overlaps
from evals.suites import SUITES

ALL = [read_case(p) for p in sorted(BUILT_IN.glob("*.yaml"))]
WITH_TEXT = [c for c in ALL if c.text]
EVALS = BUILT_IN.parent


def ids(case: Case) -> str:
    return case.id


def test_the_numbers_match_the_spec():
    entities = Counter(c.book.language for c in load("entities"))
    assert entities == {"de": 12, "en": 4}
    assert [len(c.book.craft) for c in load("craft")] == [5] * 12
    assert Counter(len(c.book.timeline) for c in load("timeline")) == {2: 12, 0: 4}
    assert len(load("approval")) == 6
    assert len(load("passage")) == 12
    assert len(load("draft")) == 8
    assert len(load("plan")) == 10  # each asked for questions and for a scene plan
    assert len(load("cache")) == 1


def test_about_half_of_the_planted_items_are_subtle():
    for section in ("craft", "timeline"):
        planted = [p for c in load(section) for p in getattr(c.book, section)]
        share = sum(p.subtle for p in planted) / len(planted)
        assert 0.45 <= share <= 0.65


def test_the_stage_three_cases_are_german():
    assert {c.book.language for s in ("passage", "draft") for c in load(s)} == {"de"}


def test_the_runs_and_limits_match_the_spec():
    found = {s.name: (s.runs, len(s.arms), s.limit_usd) for s in SUITES.values()}
    assert found == {
        "cache": (2, 2, 1.5),
        "json": (1, 1, 2.0),
        "entities": (3, 2, 2.5),
        "craft": (3, 2, 6.0),
        "timeline": (3, 2, 6.0),
        "approval": (3, 3, 5.0),
        "passages": (1, 4, 6.0),
        "drafts": (1, 3, 6.0),
    }


@pytest.mark.parametrize("case", WITH_TEXT, ids=ids)
def test_a_chapter_has_a_realistic_length(case):
    assert 900 <= len(case.text.split()) <= 1500


def test_the_books_differ():
    titles = [c.book.title for c in ALL]
    assert len(set(titles)) == len(titles)
    assert len({c.book.genre for c in ALL}) == 12


@pytest.mark.parametrize("case", WITH_TEXT, ids=ids)
def test_every_quote_is_in_the_text_exactly_once(case):
    book = case.book
    spots = [*(book.craft or []), *(book.timeline or []), *filter(None, [book.passage])]
    for spot in spots:
        span(case.text, spot)  # raises if not


@pytest.mark.parametrize("case", WITH_TEXT, ids=ids)
def test_planted_places_do_not_overlap(case):
    for section in (case.book.craft or [], case.book.timeline or []):
        assert len({s.id for s in section}) == len(section)
        places = [span(case.text, s) for s in section]
        assert not any(overlaps(a, b) for a, b in combinations(places, 2))


@pytest.mark.parametrize("case", load("entities"), ids=ids)
def test_every_expected_name_is_in_the_text(case):
    text = case.text.casefold().replace("*", "")
    known = {name_key(n) for b in case.book.bible for n in [b.name, *b.aliases]}
    seen: set[str] = set()
    for entity in case.book.entities.expected:
        # A name may be put together from two places, but one of its forms is there as it is
        assert any(n.casefold() in text for n in entity.names), entity.names
        keys = {name_key(n) for n in entity.names}
        assert not keys & seen, f"{entity.names} would match two expected entries"
        assert not keys & known, f"{entity.names} is in the Bible already"
        seen |= keys
    assert not seen & {name_key(n) for n in case.book.entities.tolerated}


@pytest.mark.parametrize("case", load("entities"), ids=ids)
def test_names_in_the_text_are_expected_or_tolerated(case):
    """Words in capitals in the middle of an English sentence, or a title with a name in German:
    a hint that a name was forgotten."""
    book = case.book
    listed = [n for e in book.entities.expected for n in e.names] + book.entities.tolerated
    listed += [n for b in book.bible for n in [b.name, *b.aliases]]
    words = {w for n in listed for w in name_key(n).split()}
    titled = re.findall(
        r"\b(?:Herrn?|Frau|Doktor|Professor|Meister|Tante|Direktor|Mrs|Mr|Dr|Aunt|King|Princess)"
        r" (?:von )?([A-ZÄÖÜ]\w+)",
        case.text,
    )
    assert {w for w in titled if name_key(w) not in words} == set()


@pytest.mark.parametrize("case", load("timeline"), ids=ids)
def test_the_figure_of_a_contradiction_has_a_recorded_state(case):
    states = {name for e in case.book.earlier for name in e.states}
    names = {b.name for b in case.book.bible}
    assert states <= names
    assert {c.entity for c in case.book.timeline} <= states
    assert {name for c in case.book.timeline for name in c.also} <= names
    assert case.book.time_anchor and all(e.time_anchor for e in case.book.earlier)


def test_a_case_can_be_picked_by_the_beginning_of_its_name():
    cases = load("craft")
    assert [c.id for c in pick(cases, ["c01", "c1"])] == [
        "c01-werft",
        "c10-gletscher",
        "c11-kleingarten",
        "c12-freibad",
    ]
    assert pick(cases, []) == cases


def test_own_cases_come_from_the_local_folder(tmp_path):
    (tmp_path / "mine.yaml").write_text("title: X\ngenre: crime\nplan: open\n", "utf-8")
    assert [c.id for c in load("plan", "own", tmp_path)] == ["mine"]
    assert len(load("plan", "all", tmp_path)) == 11
    assert load("plan", "own", tmp_path / "missing") == []


def test_source_files_stay_small():
    """The limit of `npm run lint` (check-size.mjs), which does not look at this folder."""
    big = [p.name for p in Path(EVALS).rglob("*.py") if len(p.read_bytes()) > 15_000]
    assert big == []
