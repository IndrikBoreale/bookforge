import io
import json

from docx import Document

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.checks.runner import content_hash
from app.content_notes import service as content_notes
from app.content_notes.models import RatingAnswer
from app.llm import client as llm
from app.marketing import rules, service
from app.marketing.models import MarketingUpdate

CH1 = (
    "Mara stieg zum alten Leuchtturm hinauf. Der Wind riss an ihrer Jacke.\n\n"
    "Unten schlugen die Wellen gegen die schwarzen Felsen von Skarvik.\n\n"
    "* * *\n\n"
    "Sie zündete die Lampe an."
)
CH2 = "Am Morgen lag Nebel über Skarvik.\n\nJonas wartete am Hafen."


def make_book(slug: str) -> None:
    for i, text in enumerate([CH1, CH2], start=1):
        chapters.create_chapter(slug, ChapterCreate(title=f"Teil {i}"))
        chapters.add_version(slug, i, text, "generated")
        chapters.mark_approved(slug, i, f"Zusammenfassung {i}")


class FakeLLM:
    def __init__(self, response: dict):
        self.response = response
        self.calls: list[dict] = []

    def __call__(self, **kwargs) -> str:
        self.calls.append(kwargs)
        props = kwargs["schema"]["properties"]
        return json.dumps({k: v for k, v in self.response.items() if k in props})


RESPONSE = {
    "blurb": '<p><b>Das Licht erlischt.</b></p><script>x</script><p class="a">Mara muss.</p>',
    "tagline": "„Ein Leuchtturm. Ein Geheimnis.“",
    "keywords": [
        "nordische Fantasy",
        '"Leuchtturm Geheimnis"',
        "nordische fantasy",
        "Meer Magie",
        "Insel Abenteuer",
        "starke Heldin",
        "Nebel Mythen",
        "Seefahrer Saga",
        "zu viel",
    ],
    "categories": [
        {"path": "Fantasy › Epische Fantasy", "reason": "Saga"},
        {"path": "Fantasy › Mythen & Sagen", "reason": "Mythen"},
        {"path": "Fantasy › Abenteuer", "reason": "Reise"},
        {"path": "Extra", "reason": "zu viel"},
    ],
    "author_bio": "Ada Autorin lebt am Meer.",
    "excerpt": {"start": 1, "end": 9},
}


def test_empty_overview(client, project):
    response = client.get(f"/api/projects/{project['slug']}/marketing")
    assert response.status_code == 200
    data = response.json()
    assert data["texts"]["keywords"] == []
    assert data["marketplace"] == "amazon.de"
    assert data["limits"]["description"] == 4000
    assert data["has_text"] is False


def test_generate_requires_content(client, project):
    response = client.post(f"/api/projects/{project['slug']}/marketing/generate", json={})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "marketing.no_content"


def test_generate_all_fields(client, project):
    slug = project["slug"]
    make_book(slug)
    fake = FakeLLM(RESPONSE)
    llm.set_llm(fake)

    response = client.post(f"/api/projects/{slug}/marketing/generate", json={})
    assert response.status_code == 200, response.text
    texts = response.json()["texts"]

    # Unsupported tags and attributes are removed
    assert texts["blurb"] == "<p><b>Das Licht erlischt.</b></p>x<p>Mara muss.</p>"
    assert texts["tagline"] == "Ein Leuchtturm. Ein Geheimnis."
    # Quotes removed, duplicates removed, at most 7
    assert texts["keywords"][:2] == ["nordische Fantasy", "Leuchtturm Geheimnis"]
    assert len(texts["keywords"]) == 7
    assert len(texts["categories"]) == 3
    # Excerpt verbatim from chapter 1 only, without trailing scene break
    assert texts["excerpt_chapter"] == 1
    assert texts["excerpt"].startswith("Mara stieg zum alten Leuchtturm hinauf.")
    assert "Sie zündete die Lampe an." in texts["excerpt"]
    assert "Nebel" not in texts["excerpt"]
    assert set(texts["generated_at"]) == {
        "blurb",
        "tagline",
        "keywords",
        "categories",
        "author_bio",
        "excerpt",
    }

    prompt = fake.calls[0]["prompt"]
    assert "Zusammenfassung 1" in prompt
    assert "[1] (Kapitel 1) Mara stieg" in prompt
    assert "Amazon.de" in prompt
    assert "Deutsch" in fake.calls[0]["system"]

    # Stored per project
    again = client.get(f"/api/projects/{slug}/marketing").json()
    assert again["texts"]["blurb"] == texts["blurb"]


def test_regenerate_single_field_with_feedback(client, project):
    slug = project["slug"]
    make_book(slug)
    llm.set_llm(FakeLLM(RESPONSE))
    client.post(f"/api/projects/{slug}/marketing/generate", json={})

    fake = FakeLLM({"tagline": "Neuer Pitch"})
    llm.set_llm(fake)
    response = client.post(
        f"/api/projects/{slug}/marketing/generate",
        json={"fields": ["tagline"], "feedback": "Kürzer bitte"},
    )
    texts = response.json()["texts"]
    assert texts["tagline"] == "Neuer Pitch"
    assert texts["blurb"].startswith("<p><b>Das Licht")  # untouched
    call = fake.calls[0]
    assert list(call["schema"]["properties"]) == ["tagline"]
    assert "Kürzer bitte" in call["prompt"]
    assert "Ein Leuchtturm. Ein Geheimnis." in call["prompt"]  # current version


def test_generate_keeps_edits_made_while_claude_writes(client, project):
    slug = project["slug"]
    make_book(slug)
    fake = FakeLLM({"tagline": "Neuer Pitch"})

    def edit_during_call(**kwargs) -> str:
        edit = MarketingUpdate(author_bio="Von Hand geschrieben.", tagline="Eigener Pitch")
        service.update(slug, edit)
        return fake(**kwargs)

    llm.set_llm(edit_during_call)
    response = client.post(f"/api/projects/{slug}/marketing/generate", json={"fields": ["tagline"]})

    assert response.status_code == 200, response.text
    texts = client.get(f"/api/projects/{slug}/marketing").json()["texts"]
    assert texts["author_bio"] == "Von Hand geschrieben."
    assert texts["tagline"] == "Neuer Pitch"  # the requested field takes the generated text


def rate(slug: str, number: int, **levels: int) -> None:
    text = chapters.current_content(slug, number)
    answer = RatingAnswer(levels=[{"category": c, "level": v} for c, v in levels.items()])
    content_notes._store(slug, number, content_hash(text), answer)


def test_overview_shows_the_content_rating(client, project):
    slug = project["slug"]
    make_book(slug)
    url = f"/api/projects/{slug}/marketing"
    assert client.get(url).json()["content_rating"] is None

    rate(slug, 1, violence=2, horror=1)
    assert client.get(url).json()["content_rating"] == {
        "min_age": 12,
        "target_age": None,
        "categories": [{"category": "violence", "level": 2}],
        "adult": False,
        "unrated": 1,
    }

    rate(slug, 2, sexual=3)
    found = client.get(url).json()["content_rating"]
    assert (found["min_age"], found["adult"], found["unrated"]) == (18, True, 0)
    assert [c["category"] for c in found["categories"]] == ["sexual", "violence"]


def test_content_rating_goes_into_the_blurb_prompt_only(client, project):
    slug = project["slug"]
    make_book(slug)
    url = f"/api/projects/{slug}/marketing/generate"
    fake = FakeLLM(RESPONSE)
    llm.set_llm(fake)
    client.post(url, json={"fields": ["blurb"]})
    rate(slug, 1, violence=3)
    client.post(url, json={"fields": ["blurb"]})
    client.post(url, json={"fields": ["keywords"]})
    unrated, blurb, keywords = (call["prompt"] for call in fake.calls)
    assert "Inhaltsbewertung" not in unrated
    assert "Empfohlen ab 16 Jahren\n- Gewalt: 3/3" in blurb
    assert "Inhaltsbewertung" not in keywords


def test_english_project_uses_us_english(client):
    project = client.post(
        "/api/projects", json={"title": "The Fog Coast", "genre": "scifi", "language": "en"}
    ).json()
    slug = project["slug"]
    chapters.create_chapter(slug, ChapterCreate(title="One"))
    chapters.add_version(slug, 1, "The keeper climbed the stairs.", "generated")
    fake = FakeLLM(RESPONSE)
    llm.set_llm(fake)
    response = client.post(
        f"/api/projects/{slug}/marketing/generate", json={"fields": ["keywords"]}
    )
    assert response.status_code == 200
    assert "US English" in fake.calls[0]["system"]
    assert "Amazon.com" in fake.calls[0]["prompt"]
    assert response.json()["marketplace"] == "amazon.com"


def test_save_and_issues(client, project):
    slug = project["slug"]
    response = client.put(
        f"/api/projects/{slug}/marketing",
        json={
            "blurb": "<h1>Titel</h1>" + "x" * 4000 + " www.example.com",
            "keywords": ["kostenlos lesen", "a" * 51, "Nebelküste Saga", " Magie "],
            "author_bio": "Mail: ada@example.com",
            "categories": [{"path": "Fantasy › Epik"}],
        },
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["texts"]["keywords"][3] == "Magie"
    assert data["texts"]["categories"][0]["reason"] == ""
    codes = {f: {i["code"] for i in items} for f, items in data["issues"].items()}
    assert codes["blurb"] == {"too_long", "tags", "contact"}
    assert {"keyword_banned", "keyword_too_long", "keyword_in_title", "unused"} <= codes["keywords"]
    assert codes["author_bio"] == {"contact"}


def test_keyword_rules():
    assert rules.check_keywords(["Fantasy Abenteuer"] * 2, "de")[0].code == "keyword_duplicate"
    issues = rules.check_keywords(["free fantasy", "space opera"], "en")
    assert issues[0].params == {"index": 1, "term": "free"}
    assert rules.check_keywords([f"k{i} saga" for i in range(7)], "en") == []


def test_emoji_detection():
    assert rules.EMOJI_RE.search("Ein Roboter \U0001f916")
    assert rules.EMOJI_RE.search("Sonne ☀")
    assert not rules.EMOJI_RE.search("Plain text, no emoji.")


def test_html_to_markdown():
    html = "<p><b>Hook.</b></p><p>Text <i>kursiv</i>.<br>Zeile</p><ul><li>Eins</li></ul>"
    assert rules.html_to_markdown(html) == "**Hook.**\n\nText *kursiv*.\nZeile\n\n- Eins"


def test_blurb_in_export(client, project):
    slug = project["slug"]
    client.patch(f"/api/projects/{slug}", json={"book": {"author": "Ada Autorin"}})
    make_book(slug)
    client.put(
        f"/api/projects/{slug}/marketing",
        json={"blurb": "<p><b>Das Licht erlischt.</b></p>", "blurb_in_export": "front"},
    )
    response = client.post(f"/api/projects/{slug}/book/export/docx")
    assert response.status_code == 200, response.text
    doc = Document(io.BytesIO(response.content))
    headings = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert headings[0] == "Über dieses Buch"
    blurb = next(p for p in doc.paragraphs if p.text == "Das Licht erlischt.")
    assert blurb.runs[0].bold

    client.put(f"/api/projects/{slug}/marketing", json={"blurb_in_export": "back"})
    md = client.post(f"/api/projects/{slug}/book/export/md").text
    assert md.index("# Über dieses Buch") > md.index("# Kapitel 2")

    client.put(f"/api/projects/{slug}/marketing", json={"blurb_in_export": "none"})
    md = client.post(f"/api/projects/{slug}/book/export/md").text
    assert "Über dieses Buch" not in md
