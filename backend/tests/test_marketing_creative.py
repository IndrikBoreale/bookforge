"""Cover briefing and A+ content (marketing/creative.py): only on request, stored, checked."""

from app.marketing import creative, rules
from app.marketing.models import CoverBrief
from tests.helpers.book import make_book
from tests.helpers.llm import FakeLLM

BRIEF = {
    "mood": "Kalt, einsam, geheimnisvoll.",
    "motifs": ["Leuchtturm im Nebel", "Sturmsee"],
    "palette": ["Graublau: Nebel", "Bernstein: Licht"],
    "typography": "Schmale Serifenschrift, hell.",
    "composition": "Turm rechts, Titel oben.",
    "conventions": ["Landschaft statt Figur"],
    "avoid": ["Schwerter"],
    "image_prompt": "A lonely lighthouse in thick fog above a stormy sea, amber light.",
}
MODULES = {
    "modules": [
        {"headline": "Das Licht erlischt", "text": "Ein Dorf im Nebel.", "image_idea": "Turm"},
        {"headline": "", "text": "", "image_idea": "leer"},
        {"headline": "x" * 120, "text": "Mehr unter www.beispiel.de", "image_idea": "Hafen"},
    ]
}


def _url(project, path=""):
    return f"/api/projects/{project['slug']}/marketing{path}"


def _book(client, project):
    make_book(client, project["slug"], [("Eins", "Mara stieg zum Leuchtturm.")])


def test_needs_chapter_summaries(client, project):
    FakeLLM(strict=True).install()
    response = client.post(_url(project, "/cover-brief"), json={})
    assert response.json()["detail"]["code"] == "marketing.no_content"


def test_cover_brief_is_generated_and_stored(client, project):
    _book(client, project)
    fake = FakeLLM({CoverBrief: BRIEF}, strict=True).install()
    overview = client.post(_url(project, "/cover-brief"), json={}).json()
    assert len(fake.calls) == 1
    assert "Zusammenfassung 1" in fake.calls[0]["prompt"]
    assert overview["texts"]["cover_brief"]["image_prompt"].startswith("A lonely lighthouse")
    assert "cover_brief" in overview["texts"]["generated_at"]
    # The other KDP texts are untouched
    assert overview["texts"]["blurb"] == ""

    # Feedback sends the current version along
    client.post(_url(project, "/cover-brief"), json={"feedback": "wärmer"})
    prompt = fake.calls[1]["prompt"]
    assert "Leuchtturm im Nebel" in prompt and "wärmer" in prompt


def test_aplus_modules_are_cleaned_and_checked(client, project):
    _book(client, project)
    FakeLLM({"modules": MODULES}, strict=True).install()
    overview = client.post(_url(project, "/aplus"), json={}).json()
    modules = overview["texts"]["aplus"]
    # The empty module is dropped
    assert [m["headline"][:5] for m in modules] == ["Das L", "xxxxx"]
    codes = [(i["code"], i["params"].get("module")) for i in overview["issues"]["aplus"]]
    assert ("aplus_headline", 2) in codes
    assert ("contact", None) in codes
    assert overview["limits"]["aplus_headline"] == rules.APLUS_HEADLINE_MAX


def test_edit_and_nothing_generated_without_request(client, project):
    _book(client, project)
    fake = FakeLLM(strict=True).install()
    saved = client.put(
        _url(project),
        json={"cover_brief": {**BRIEF, "mood": "Warm."}, "aplus": [{"headline": "Neu"}]},
    ).json()
    assert saved["texts"]["cover_brief"]["mood"] == "Warm."
    assert saved["texts"]["aplus"][0]["headline"] == "Neu"
    assert "aplus" not in saved["issues"]
    client.get(_url(project))
    assert fake.calls == []


def test_english_prompt_asks_for_us_english(client):
    project = client.post(
        "/api/projects", json={"title": "The Fog Coast", "genre": "fantasy", "language": "en"}
    ).json()
    _book(client, project)
    fake = FakeLLM({"modules": MODULES}, strict=True).install()
    client.post(_url(project, "/aplus"), json={})
    assert "US English" in fake.calls[0]["prompt"]
    assert creative.C["en"]["system"].startswith("You are an art director")
