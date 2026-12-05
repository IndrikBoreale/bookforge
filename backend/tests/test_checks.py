import os

import httpx
import pytest

from app.checks import rules

TEXT = (
    "Mara Lindqvist stieg zum Leuchtturm. Maras Hände waren kalt.\n\n"
    '"Kommst du?", rief Jonas. Plötzlich war alles still... Die Lindquist-Familie schlief.\n\n'
    "Sie sah  hinaus und dachte an das Meer, an den Hafen, an die Boote, an die Netze, an "
    "die Fischer, an den Wind und an all die Jahre, die sie hier schon verbracht hatte, "
    "allein mit dem Licht.\n\n* * *\n\nEin Fehlr."
)


def lt_response(text):
    """Simulated LanguageTool response: flags Lindqvist, Maras, Lindquist and Fehlr."""
    matches = []
    for word, replacements in [
        ("Lindqvist", []),
        ("Maras", []),
        ("Lindquist-Familie", []),
        ("Fehlr", ["Fehler"]),
    ]:
        start = text.find(word)
        if start >= 0:
            matches.append(
                {
                    "message": "Möglicher Tippfehler gefunden.",
                    "offset": start,
                    "length": len(word),
                    "replacements": [{"value": r} for r in replacements],
                    "rule": {
                        "id": "GERMAN_SPELLER_RULE",
                        "issueType": "misspelling",
                        "category": {"id": "TYPOS"},
                    },
                }
            )
    return {"matches": matches}


@pytest.fixture
def fake_lt(monkeypatch):
    calls = []

    def post(url, data, timeout):
        calls.append(data)
        return httpx.Response(
            200, json=lt_response(data["text"]), request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(httpx, "post", post)
    return calls


@pytest.fixture
def chapter(client, project):
    slug = project["slug"]
    client.post(
        f"/api/projects/{slug}/bible",
        json={"type": "character", "name": "Mara Lindqvist", "aliases": ["Mara"]},
    )
    client.post(f"/api/projects/{slug}/bible", json={"type": "character", "name": "Jonas"})
    client.put(f"/api/projects/{slug}/style", json={"forbidden_words": ["plötzlich"]})
    client.patch(
        f"/api/projects/{slug}",
        json={
            "style": {
                "sentence_length_target": 10,
                "sentence_length_max": 25,
                "chapter_words": 1000,
            }
        },
    )
    client.post(f"/api/projects/{slug}/chapters", json={})
    client.put(f"/api/projects/{slug}/chapters/1/content", json={"content": TEXT})
    return slug


def kinds(report):
    return sorted((i["kind"], i["text"]) for i in report["issues"])


def test_check_with_languagetool(client, chapter, fake_lt):
    report = client.post(f"/api/projects/{chapter}/chapters/1/check").json()
    assert report["languagetool"] == "ok"
    assert fake_lt[0]["language"] == "de-DE"
    found = kinds(report)
    # Known names including genitive are not errors
    assert not any(t in {"Lindqvist", "Maras"} for _, t in found)
    assert ("spelling", "Fehlr") in found
    assert ("name", "Lindquist") in found
    name = next(i for i in report["issues"] if i["kind"] == "name")
    assert name["replacements"] == ["Lindqvist"]
    assert name["message_params"] == {"name": "Lindqvist"}
    assert ("forbidden_word", "Plötzlich") in found
    assert ("typography", '"') in found
    assert ("typography", "...") in found
    assert ("typography", "  ") in found
    long_sentence = next(i for i in report["issues"] if i["kind"] == "sentence_length")
    assert long_sentence["text"].startswith("Sie sah")
    assert long_sentence["message_params"]["max"] == 25
    # Positions point exactly at the text
    content = client.get(f"/api/projects/{chapter}/chapters/1").json()["content"]
    for issue in report["issues"]:
        assert content[issue["offset"] : issue["offset"] + issue["length"]] == issue["text"]
    assert report["counts"]["typography"] == 4  # two straight quotation marks, …, double space


def test_dictionary_and_ignore(client, chapter, fake_lt):
    assert client.post(f"/api/projects/{chapter}/dictionary", json={"word": "Fehlr"}).json() == [
        "Fehlr"
    ]
    report = client.post(f"/api/projects/{chapter}/chapters/1/check").json()
    assert ("spelling", "Fehlr") not in kinds(report)

    ignored = client.post(
        f"/api/projects/{chapter}/ignored-issues",
        json={"rule_id": "BF:FORBIDDEN", "text": "Plötzlich"},
    )
    assert ignored.status_code == 204
    report = client.post(f"/api/projects/{chapter}/chapters/1/check").json()
    assert ("forbidden_word", "Plötzlich") not in kinds(report)


def test_without_languagetool_uses_name_heuristic(client, chapter):
    report = client.post(f"/api/projects/{chapter}/chapters/1/check").json()
    assert report["languagetool"] == "unavailable"
    found = kinds(report)
    assert ("name", "Lindquist") in found
    assert not any(k == "spelling" for k, _ in found)
    assert ("forbidden_word", "Plötzlich") in found


def test_check_requires_text(client, project):
    client.post(f"/api/projects/{project['slug']}/chapters", json={})
    response = client.post(f"/api/projects/{project['slug']}/chapters/1/check")
    assert response.json()["detail"]["code"] == "chapter.no_draft"


def test_health_reports_languagetool(client):
    assert client.get("/api/health").json()["languagetool"] == "unavailable"


def test_rules_units():
    assert rules.is_known("Skarviks", {"Skarvik"})
    assert rules.is_known("Mara’s", {"Mara"})
    assert not rules.is_known("Marta", {"Mara"})
    assert rules.closest_name("Lindquist", {"Lindqvist", "Mara"}) == "Lindqvist"
    assert rules.closest_name("Hafen", {"Hagen"}) == "Hagen"
    assert rules.closest_name("Marke", {"Mara"}) is None
    forbidden = rules.forbidden_words(
        "Er war plötzlich da, ganz plötzliche Stille.", ["plötzlich"], "de"
    )
    assert [i.text for i in forbidden] == ["plötzlich", "plötzliche"]
    assert rules.forbidden_words("Der Handyladen.", ["Hand"], "de") == []
    en = rules.typography("He said „hi“.", "en")
    assert en[0].replacements == ["“"]
    de = rules.typography("Sie sagte “Hallo”.", "de")
    assert de[0].replacements == ["„"]
    spans = rules.sentence_spans("Eins zwei.\nDrei vier.\n\n„Fünf?“, fragte sie.")
    assert [s for _, s in spans] == ["Eins zwei.", "Drei vier.", "„Fünf?“, fragte sie."]


@pytest.mark.skipif(not os.environ.get("BOOKFORGE_LT_TEST_URL"), reason="kein LanguageTool-Server")
def test_real_languagetool(client, chapter, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("LANGUAGETOOL_URL", os.environ["BOOKFORGE_LT_TEST_URL"])
    get_settings.cache_clear()
    report = client.post(f"/api/projects/{chapter}/chapters/1/check").json()
    assert report["languagetool"] == "ok"
    found = kinds(report)
    assert ("spelling", "Fehlr") in found
    assert not any(t in {"Lindqvist", "Maras", "Mara"} for k, t in found if k == "spelling")
    assert ("name", "Lindquist") in found


BART_TEXT = (
    "Barto stand am Fenster. Er hatte einen grauen Bart. Barto lachte.\n\n"
    "Bartto nickte. Der Bart war lang."
)


def test_heuristic_skips_common_nouns_close_to_a_name(client, project):
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/bible", json={"type": "character", "name": "Barto"})
    client.post(f"/api/projects/{slug}/chapters", json={})
    client.put(f"/api/projects/{slug}/chapters/1/content", json={"content": BART_TEXT})
    report = client.post(f"/api/projects/{slug}/chapters/1/check").json()
    assert report["languagetool"] == "unavailable"
    names = [(i["text"], i["replacements"]) for i in report["issues"] if i["kind"] == "name"]
    assert names == [("Bartto", ["Barto"])]


def test_heuristic_rules_for_common_nouns():
    def flagged(text, known=frozenset()):
        return [i.text for i in rules.name_typos_heuristic(text, {"Barto"}, set(known))]

    # A noun after an article or article plus adjective is no name
    assert flagged("Barto kam. Er hatte einen grauen Bart. Barto ging.") == []
    # A noun that also appears inside a compound is no name
    assert flagged("Barto kam. Bart und Vollbart. Barto ging.") == []
    # A dropped letter after a verb is still a typo, an added letter always
    assert flagged("Barto kam. Dann sagte Bato nichts. Barto ging.") == ["Bato"]
    assert flagged("Barto kam. Der Bartto ging. Barto blieb.") == ["Bartto"]
    # Words in the project dictionary are never flagged
    assert flagged("Barto kam. Dann sagte Bato nichts. Barto ging.", {"Bato"}) == []
