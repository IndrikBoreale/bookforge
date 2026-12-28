"""Every grader passes the right answer and fails known bad ones, empty ones included."""

import json

import pytest

from app.bible.models import EntityBase
from app.craft.service import Finding, _anchored
from app.timeline.models import StateConflict
from evals.cases import Contradiction, Entities, Fact, Weakness
from evals.graders import answers, entities, facts, spots
from evals.graders.matching import name_key, same_name
from evals.suites.json_format import STEPS

EXPECTED = Entities(
    expected=[
        {"type": "character", "names": ["Jette Mahler", "Jette", "Mahler"]},
        {"type": "item", "names": ["Swantje"]},
        {"type": "place", "names": ["Wieksund"]},
    ],
    tolerated=["Hamburg"],
)


def entity(name: str, *aliases: str, type: str = "character") -> EntityBase:
    return EntityBase(type=type, name=name, aliases=list(aliases))


def test_names_are_compared_without_case_article_and_punctuation():
    assert name_key("Die »Swantje«") == name_key("swantje")
    assert name_key("Der Große Saal") == name_key("Große Saal")
    assert same_name(["Dr. Rusk"], ["dr rusk"])
    assert not same_name(["Mahler"], ["Jette"])


def test_numbers_and_brackets_do_not_make_another_name():
    assert name_key("Ring zwei") == name_key("Ring 2")
    assert name_key("Bay Four") == name_key("bay 4")
    assert name_key("Hektor (Holzpferd)") == name_key("Hektor")
    assert name_key("(ohne Namen)") == "ohne namen"


def test_a_family_name_among_the_aliases_does_not_lead_to_a_relative():
    expected = Entities(
        expected=[
            {"type": "character", "names": ["Ansgar Rehm", "Ansgar", "Rehm"]},
            {"type": "character", "names": ["Liv", "Liv Rehm"]},
        ]
    )
    grade = entities.grade(expected, [entity("Liv", "Rehm"), entity("Ansgar Rehm")])
    assert (sorted(grade.found), grade.false_alarms) == (["Ansgar Rehm", "Liv"], [])


def test_entities_all_found_by_name_or_alias():
    found = [
        entity("Kommissarin Mahler", "Jette Mahler"),
        entity("Die Swantje", type="item"),
        entity("Wieksund", type="place"),
        entity("Hamburg", type="place"),
    ]
    grade = entities.grade(EXPECTED, found)
    assert (len(grade.found), grade.missed, grade.false_alarms) == (3, [], [])


def test_entities_an_empty_answer_misses_everything():
    grade = entities.grade(EXPECTED, [])
    assert (grade.found, len(grade.missed)) == ([], 3)


def test_entities_wrong_names_are_false_alarms():
    grade = entities.grade(EXPECTED, [entity("Der Hafen"), entity("Kutter")])
    assert len(grade.false_alarms) == 2
    assert len(grade.missed) == 3


def test_entities_the_same_one_twice_is_a_false_alarm():
    grade = entities.grade(EXPECTED, [entity("Jette Mahler"), entity("Mahler")])
    assert grade.found == ["Jette Mahler"]
    assert grade.false_alarms == ["Mahler (again: Jette Mahler)"]


def test_entities_a_partial_name_is_for_a_person_to_judge():
    grade = entities.grade(EXPECTED, [entity("Familie Mahler")])
    assert grade.doubtful == [("Jette Mahler", "Familie Mahler")]
    assert "Jette Mahler" in grade.missed
    assert grade.false_alarms == []


TEXT = (
    "Er ging zum Hafen. Sie war sehr traurig und wütend auf alle. Die Möwen schrien. "
    "Gerrit dachte an das Geld und bekam Angst. " + "Der Regen fiel weiter auf die Dächer. " * 12
)
PLANTED = [
    Weakness(
        id="tell",
        categories=["show_tell"],
        start="Sie war sehr traurig",
        end="wütend auf alle.",
        note="x",
    ),
    Weakness(id="hop", categories=["pov"], start="Gerrit dachte an das Geld", note="x"),
]


def finding(category: str, quote: str) -> Finding:
    return Finding(category=category, severity="low", quote=quote, comment="c", suggestion="s")


def craft(*findings: Finding):
    return spots.grade_craft(TEXT, PLANTED, _anchored(TEXT, list(findings)))


def test_craft_found_by_a_quote_in_the_place_with_the_right_category():
    grade = craft(
        finding("show_tell", "traurig und wütend auf alle"),
        finding("pov", "Gerrit dachte an das Geld und bekam Angst"),
        finding("show_tell", "Sie war sehr traurig"),
    )
    assert (sorted(grade.found), grade.missed, grade.false_alarms) == (["hop", "tell"], [], [])


@pytest.mark.parametrize("findings", [[], None])
def test_craft_an_empty_answer_misses_everything(findings):
    assert craft(*(findings or [])).found == []


def test_craft_a_complaint_about_a_sound_place_is_a_false_alarm():
    last = "auf die Dächer. Der Regen fiel weiter auf die Dächer. Der Regen fiel weiter"
    text = TEXT + "Am Ende stand das Tor offen."
    found = [finding("dialogue", "stand das Tor offen"), finding("other", "")]
    grade = spots.grade_craft(text, PLANTED, found)
    assert last in text
    assert len(grade.false_alarms) == 2
    assert grade.missed == ["tell", "hop"]


def test_craft_the_right_place_with_another_category_is_doubtful():
    grade = craft(finding("pacing", "Sie war sehr traurig"))
    assert [e for e, _said in grade.doubtful] == ["tell"]
    assert "tell" in grade.missed
    assert grade.false_alarms == []


@pytest.mark.parametrize("quote", ["Das steht hier nirgends im Text", "", TEXT])
def test_craft_without_a_place_only_the_category_speaks_for_it(quote):
    """An invented quote, none, or one that covers the whole chapter."""
    grade = craft(finding("show_tell", quote))
    assert (grade.found, grade.false_alarms) == ([], [])
    assert [e for e, _said in grade.doubtful] == ["tell"]
    assert len(craft(finding("scene_goal", quote)).false_alarms) == 1


STATE = [
    Contradiction(
        id="arm",
        categories=["injury"],
        entity="Gerrit",
        start="Gerrit dachte an das Geld",
        note="x",
    )
]


def conflict(category: str, entity: str, quote: str) -> StateConflict:
    return StateConflict(
        category=category,
        severity="high",
        entity=entity,
        quote=quote,
        explanation="e",
        suggestion="s",
    )


def test_timeline_found_missed_and_false():
    right = conflict("injury", "Gerrit", "Gerrit dachte an das Geld")
    assert spots.grade_timeline(TEXT, STATE, [right]).found == ["arm"]
    assert spots.grade_timeline(TEXT, STATE, []).missed == ["arm"]
    wrong = conflict("time", "Möwe", "Er ging zum Hafen")
    grade = spots.grade_timeline(TEXT, STATE, [wrong])
    assert (grade.found, len(grade.false_alarms)) == ([], 1)
    # On a clean chapter every conflict is one too many
    assert len(spots.grade_timeline(TEXT, [], [right]).false_alarms) == 1


def test_timeline_another_figure_at_the_right_place_is_doubtful():
    wrong = conflict("injury", "Jette", "Gerrit dachte an das Geld")
    grade = spots.grade_timeline(TEXT, STATE, [wrong])
    assert (grade.found, grade.false_alarms, len(grade.doubtful)) == ([], [], 1)
    named = conflict("injury", "Voss", "Gerrit dachte an das Geld")
    assert spots.grade_timeline(TEXT, STATE, [named], {"Gerrit": ["Voss"]}).found == ["arm"]
    also = [STATE[0].model_copy(update={"also": ["Jette"]})]
    assert spots.grade_timeline(TEXT, also, [wrong]).found == ["arm"]


def test_timeline_the_same_figure_at_another_place_is_doubtful():
    grade = spots.grade_timeline(TEXT, STATE, [conflict("injury", "Gerrit", "nicht im Text")])
    assert (grade.found, grade.false_alarms) == ([], [])
    assert len(grade.doubtful) == 1


FACTS = [
    Fact(id="brief", fact="x", critical=True, wordings=[["Brief"], ["verbrann", "~verbrannt"]]),
    Fact(id="arm", fact="x", wordings=[["Arm"], ["gebrochen", "verletz"]]),
]


def test_facts_one_wording_of_every_group_in_a_sentence():
    grade = facts.grade(FACTS, "Der Brief ist verbrannt.\n\n- Ruths Arm ist verletzt")
    assert (grade.found, grade.missed) == (["brief", "arm"], [])


@pytest.mark.parametrize("summary", ["", "Der Brief liegt auf dem Tisch. Ruths Arm ist gesund."])
def test_facts_an_empty_or_wrong_summary_misses_them(summary):
    grade = facts.grade(FACTS, summary)
    assert grade.found == []
    assert grade.critical_missed == ["brief"]


@pytest.mark.parametrize(
    "summary",
    [
        "Der Brief ist nicht verbrannt.",
        "Niemand hat den Brief verbrannt.",
        "Ruth weigert sich, dass der Brief verbrannt wird.",
        "Es stimmt nicht, dass der Brief verbrannt ist.",
    ],
)
def test_facts_a_denied_fact_is_not_found(summary):
    grade = facts.grade(FACTS, summary)
    assert grade.critical_missed == ["brief"]
    assert dict(grade.doubtful)["brief"] == f"„{summary}“"


def test_facts_a_negation_of_the_fact_itself_is_fine():
    fact = Fact(id="x", fact="Der Tank ist nicht voll.", wordings=[["Tank"], ["nicht voll"]])
    assert facts.grade([fact], "Der Tank ist leider nicht voll.").found == ["x"]


def test_facts_the_wrong_one_who_acts_is_doubtful():
    fact = Fact(id="x", fact="x", wordings=[["Ilja"], ["~kapsel"]], unless=["Kaveh fliegt"])
    assert facts.grade([fact], "Ilja fliegt mit der Notkapsel.").found == ["x"]
    assert facts.grade([fact], "Kaveh fliegt mit der Kapsel, Ilja bleibt.").doubtful


def test_facts_words_far_apart_are_asked_with_their_sentences():
    """Two summaries that say it differently are two questions."""
    said = []
    for end in ("Das Haus ist verbrannt.", "Alle Bäume sind verbrannt."):
        grade = facts.grade(FACTS, f"Der Brief kam an. Es war Mai. Ruth lachte. {end}")
        assert grade.missed[0] == "brief"
        said.append(dict(grade.doubtful)["brief"])
    assert said == [
        "„Der Brief kam an.“ … „Das Haus ist verbrannt.“",
        "„Der Brief kam an.“ … „Alle Bäume sind verbrannt.“",
    ]


def test_facts_a_missing_fact_is_a_question_too():
    grade = facts.grade(FACTS, "Es war Mai.")
    assert grade.doubtful == [("brief", facts.NOTHING_CLOSE), ("arm", facts.NOTHING_CLOSE)]
    # Without a summary there is nothing to ask
    assert facts.none_of(FACTS).critical_missed == ["brief"]
    assert facts.none_of(FACTS).doubtful == []


QUESTION = {
    "question": "Wer weiß davon?",
    "options": ["Mara", "Jonas"],
    "entity_name": None,
    "entity_type": None,
}
SCENE = {"title": "A", "pov": "", "place": "", "time": "", "characters": [], "summary": "B"}


def _json_problem(data, step: str = "questions") -> str:
    _profile, *expected = STEPS[step]
    return answers.problem(data if isinstance(data, str) else json.dumps(data), *expected)


def test_json_valid_answers():
    text = json.dumps({"questions": [QUESTION]})
    assert _json_problem(text) == ""
    assert _json_problem(f"```json\n{text}\n```") == ""
    assert _json_problem({"scenes": [SCENE]}, "scenes") == ""
    # The prompt prefers no question to an unnecessary one
    assert _json_problem({"questions": []}) == ""
    # The app drops a question with one option, whether the API has a schema or not
    assert _json_problem({"questions": [QUESTION, {**QUESTION, "options": ["Mara"]}]}) == ""


@pytest.mark.parametrize(
    ("data", "why"),
    [
        ("", "no JSON"),
        ("Hier sind meine Fragen: 1. Wer?", "no JSON"),
        ([], "$ is not object"),
        ({}, "$.questions is missing"),
        ({"questions": "keine"}, "$.questions is not array"),
        ({"questions": [QUESTION, {"question": "Und?"}]}, "$.questions[1].options is missing"),
        ({"questions": [{**QUESTION, "options": ["a", 1]}]}, "$.questions[0].options[1] is not"),
        ({"questions": [{**QUESTION, "entity_type": "Figur"}]}, "entity_type"),
    ],
)
def test_json_bad_answers_are_not_valid(data, why):
    assert why in _json_problem(data)


@pytest.mark.parametrize(
    ("scenes", "why"),
    [
        ([], "no scenes"),
        ([{**SCENE, "title": ""}], "no scenes"),
        ([{**SCENE, "characters": "Mara, Jonas"}], "$.scenes[0].characters is not array"),
        ([{k: v for k, v in SCENE.items() if k != "pov"}], "$.scenes[0].pov is missing"),
    ],
)
def test_json_incomplete_scenes_are_not_valid(scenes, why):
    assert why in _json_problem({"scenes": scenes}, "scenes")
