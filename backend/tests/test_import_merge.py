"""Merging the entries of an imported book (M34): Claude's call, the checks of its answer and what
the review page makes of it."""

from app.bible import store as bible
from app.bible.models import EntityCreate, EntityUpdate, Voice
from app.book_import import analysis, consolidate, service
from app.book_import.consolidate import Consolidated
from app.costs import tracker
from app.errors import AppError
from app.llm import client as llm
from tests.helpers import import_review as import_helpers
from tests.helpers.import_review import (
    END,
    accept,
    accept_page,
    analyse,
    ids,
    in_series,
    merged,
    review,
    shown,
    together,
)
from tests.helpers.llm import FakeLLM
from tests.helpers.variants import branch

synchronous = import_helpers.synchronous
series = import_helpers.series
volume = import_helpers.volume

twice = import_helpers.twice

# --- The call --------------------------------------------------------------------------------


def test_the_import_merges_after_the_last_chapter(client, series):
    calls = []
    real = import_helpers.fake_llm(entities=(import_helpers.MARA, import_helpers.IVO))

    def fake(**kw):
        calls.append(kw)
        if "sources" in str(kw.get("schema")):
            return Consolidated(
                entries=[merged(1, name="Mara", description="Lotsin")], series=[]
            ).model_dump_json()
        return real(**kw)

    llm.set_llm(fake)
    text = import_helpers.book(*(f"Kapitel {n}\n\n{import_helpers.STORY}" for n in (1, 2)))
    slug = import_helpers.upload(client, series, text).json()["slug"]
    [asked] = [c for c in calls if "sources" in str(c.get("schema"))]
    assert calls.index(asked) > max(i for i, c in enumerate(calls) if "entities" in str(c))
    for part in ("Zusammenfassung.", "[1] Figur: Mara", "(auch: Kapitän)", "Kapitel 2"):
        assert part in asked["prompt"]
    page = review(client, slug)
    assert shown(page)["Mara"]["description"] == "Lotsin"
    assert page["analysed_at"] and page["analysis_error"] is None
    assert bible.get_entity(slug, 1).description == "Fischerin"  # Nothing changes before accepting


def test_a_failed_call_does_not_fail_the_import(client, series):
    def fake(**kw):
        if "sources" in str(kw.get("schema")):
            raise AppError(502, "llm.overloaded")
        return import_helpers.fake_llm()(**kw)

    llm.set_llm(fake)
    text = import_helpers.book(f"Kapitel 1\n\n{import_helpers.STORY}")
    slug = import_helpers.upload(client, series, text).json()["slug"]
    status = client.get(f"/api/projects/{slug}/import").json()
    assert (status["done"], status["error"], status["to_review"]) == (1, None, 1)
    page = review(client, slug)
    assert (page["analysis_error"], page["can_analyse"]) == ("llm.overloaded", True)
    assert not page["entries"][0]["analysed"]
    # "Try again" works, and one that fails later leaves its result
    page = analyse(client, slug, merged(1, name="Mara", description="Lotsin"))
    assert page["analysis_error"] is None and page["entries"][0]["description"] == "Lotsin"
    llm.set_llm(fake)
    client.post(f"/api/projects/{slug}/import/analyse")
    page = review(client, slug)
    assert page["analysis_error"] == "llm.overloaded"
    assert page["entries"][0]["description"] == "Lotsin"


def test_a_book_imported_before_can_be_analysed(client, series, volume):
    analysis.store.path(volume).unlink()
    page = review(client, volume)
    assert (page["analysed_at"], page["can_analyse"], len(page["entries"])) == (None, True, 3)
    accept(client, volume, "Skarvik")  # Works without it, too
    found = ids(client, volume)
    page = analyse(client, volume, merged(found["Mara"], name="Mara", description="Lotsin"))
    assert shown(page)["Mara"]["description"] == "Lotsin"
    accept_page(client, volume)
    assert in_series(series)["Mara"].description == "Lotsin"
    page = review(client, volume)
    assert (page["entries"], page["can_analyse"]) == ([], False)
    response = client.post(f"/api/projects/{volume}/import/analyse")
    assert response.json()["detail"]["code"] == "book_import.nothing_to_analyse"


def test_an_unfinished_import_is_not_analysed(client, volume, monkeypatch):
    monkeypatch.setattr(service, "finished", lambda slug: False)
    assert not review(client, volume)["can_analyse"]
    response = client.post(f"/api/projects/{volume}/import/analyse")
    assert response.json()["detail"]["code"] == "book_import.unfinished"


def test_the_cost_is_booked_to_the_book_and_asks_before_the_budget_is_exceeded(client, volume):
    url = f"/api/projects/{volume}/import/analyse"
    contexts = []
    FakeLLM({Consolidated: lambda call: contexts.append(tracker.current()) or "{}"}).install()
    client.post(url)
    assert [(c.project, c.action) for c in contexts] == [(volume, "import_consolidate")]
    tracker.set_budget(volume, 0.000001)
    tracker.record("claude-sonnet-5-5", {"input_tokens": 9999}, ctx=tracker.UsageContext(volume))
    assert client.post(url).json()["detail"]["code"] == "costs.budget_exceeded"
    client.post(url, headers={"X-BookForge-Budget-Confirmed": "1"})
    assert len(contexts) == 2 and contexts[1].budget_confirmed
    query = {"action": "import_consolidate"}
    estimate = client.get(f"/api/projects/{volume}/costs/estimate", params=query).json()
    assert estimate["calls"] == 1 and estimate["cost_usd"] > 0


def test_a_long_book_is_split_by_type(client, volume, monkeypatch):
    """A type that is too long for one call is shown to each of its calls as a whole."""
    monkeypatch.setattr(consolidate, "ENTRIES_PER_CALL", 2)
    for name in ("Runa", "Tjark", "Ole"):
        data = EntityCreate(type="character", name=name, status="proposed")
        bible.create_entity(volume, data)
    found = ids(client, volume)
    asked = consolidate.parts(volume)
    characters = sorted(found[n] for n in ("Mara", "Ivo", "Runa", "Tjark", "Ole"))
    assert [(p.first, p.last) for p in asked] == [
        (characters[0], characters[1]),
        (characters[2], characters[3]),
        (characters[4], characters[4]),
        (None, None),
    ]
    assert all([e.id for e in p.entries] == characters for p in asked[:3])
    calls = []
    # The second call uses an entry the first one has already merged
    answers = [[merged(characters[0], characters[3])], [merged(characters[3], characters[2])]]
    page_answers = iter([*answers, [], []])

    def answer(call):
        calls.append(call)
        return {"entries": next(page_answers), "series": []}

    FakeLLM({Consolidated: answer}).install()
    client.post(f"/api/projects/{volume}/import/analyse")
    assert len(calls) == 4 and len({c["prefix"] for c in calls}) == 1
    entries = review(client, volume)["entries"]
    assert sorted(len(e["merged_from"]) for e in entries) == [0, 0, 0, 0, 2]


# --- Checks of the answer --------------------------------------------------------------------


def test_unknown_and_repeated_ids_and_foreign_names_are_dropped(client, volume, twice):
    ivo, brandt, mara, hafen = (twice[n] for n in ("Ivo", "Ivo Brandt", "Mara", "Skarvik"))
    page = analyse(
        client,
        volume,
        merged(brandt, ivo, ivo, 999, hafen, name="Der Kapitän", description=END),
        merged(ivo, mara, name="mara", description="Lotsin"),
        merged(999, name="Niemand"),
        merged(brandt, name="Ivo", description="Falsch"),
    )
    entries = shown(page)
    assert set(entries) == {"Ivo", "Mara", "Skarvik"}
    assert [s["id"] for s in entries["Ivo"]["merged_from"]] == sorted([ivo, brandt])
    assert entries["Ivo"]["aliases"] == ["Ivo Brandt", "Kapitän", "Käpt'n"]
    assert (entries["Ivo"]["description"], entries["Ivo"]["first_chapter"]) == (END, 1)
    assert entries["Mara"]["description"] == "Lotsin" and entries["Mara"]["merged_from"] == []
    assert not entries["Skarvik"]["analysed"]  # Of another type, and Claude left it out


def test_an_empty_description_keeps_what_the_entries_say(client, volume, twice):
    page = together(client, volume, twice, description="")
    assert shown(page)["Ivo Brandt"]["description"] == "Kapitän Seemann"


def test_two_voice_profiles_are_not_merged(client, volume, twice):
    for name in ("Ivo", "Ivo Brandt"):
        bible.update_entity(volume, twice[name], EntityUpdate(voice=Voice(style=name)))
    assert "Ivo" in shown(together(client, volume, twice))


def test_a_plot_variant_is_not_merged(client, volume):
    """Its original has the same entries, and adopting it could not follow."""
    variant = branch(client, volume, branch_from=2)
    assert not review(client, variant)["can_analyse"]
    response = client.post(f"/api/projects/{variant}/import/analyse")
    assert response.json()["detail"]["code"] == "book_import.nothing_to_analyse"


def test_a_damaged_result_is_a_failed_one(client, volume):
    analysis.store.path(volume).write_text("{", "utf-8")
    page = review(client, volume)
    assert (page["analysis_error"], page["can_analyse"]) == ("book_import.unreadable", True)
    assert len(page["entries"]) == 3
    page = analyse(client, volume)
    assert page["analysis_error"] is None and page["analysed_at"]


def test_a_second_try_does_not_pay_the_answers_it_has(client, volume, monkeypatch):
    monkeypatch.setattr(consolidate, "ENTRIES_PER_CALL", 1)
    calls = []

    def answer(call):
        calls.append(call)
        if len(calls) == 2:
            raise AppError(502, "llm.overloaded")
        return {"entries": [], "series": []}

    FakeLLM({Consolidated: answer}).install()
    asked = len(consolidate.parts(volume))
    client.post(f"/api/projects/{volume}/import/analyse")
    assert review(client, volume)["analysis_error"] == "llm.overloaded"
    client.post(f"/api/projects/{volume}/import/analyse")
    assert review(client, volume)["analysis_error"] is None
    assert len(calls) == asked + 1 and analysis.load(volume).paid == {}
