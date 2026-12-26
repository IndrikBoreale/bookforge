"""Audiobook preparation: lexicon, suggestions on request, recording script as a ZIP."""

import io
import shutil
import zipfile

import pytest
from lxml import etree

from app.audiobook import script
from app.audiobook.models import LexiconAnswer, Pronunciation
from app.projects import store as projects
from tests.helpers.book import make_book
from tests.helpers.files import lock_reads
from tests.helpers.llm import FakeLLM

TEXTS = [
    (
        "Leuchtturm",
        "Mara ging *langsam* durch Skarviks Gassen & <Tore>.\n\n* * *\n\n**Halt!**\x0b rief Tove.",
    ),
    ("", "Skarvik schlief."),
]
SKARVIK = {"term": "Skarvik", "spoken": "SKAR-wik", "ipa": "/ˈskaʁvɪk/"}
TOVE = {"term": "Tove", "spoken": "TOH-we", "ipa": ""}
NS = {"s": "http://www.w3.org/2001/10/synthesis"}


@pytest.fixture
def slug(client, project):
    slug = project["slug"]
    make_book(client, slug, TEXTS)
    client.patch(f"/api/projects/{slug}", json={"book": {"author": "Ada Autorin"}})
    return slug


def _url(slug, path=""):
    return f"/api/projects/{slug}/audiobook{path}"


def _export(client, slug, fmt):
    response = client.post(_url(slug, f"/export/{fmt}"))
    assert response.status_code == 200, response.text
    assert ".zip" in response.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        return {name: archive.read(name).decode("utf-8") for name in archive.namelist()}


def _entity(client, slug, name, **data):
    body = {"type": "character", "name": name, **data}
    return client.post(f"/api/projects/{slug}/bible", json=body)


def test_ssml_with_pauses_emphasis_and_pronunciation(client, slug):
    fake = FakeLLM(strict=True)
    fake.install()
    saved = client.put(_url(slug), json={"lexicon": [SKARVIK, TOVE], "narrator": "Nils"}).json()
    assert saved["lexicon"][0]["ipa"] == "ˈskaʁvɪk"
    assert (saved["chapters"], saved["words"]) == (2, 12)
    files = _export(client, slug, "ssml")
    assert list(files) == [
        "00-ansage.ssml",
        "01-kapitel-1.ssml",
        "02-kapitel-2.ssml",
        "03-schluss.ssml",
        "aussprache.txt",
    ]
    # Every file is well-formed XML, whatever the text contains
    trees = {n: etree.fromstring(t.encode()) for n, t in files.items() if n.endswith("ssml")}
    chapter = trees["01-kapitel-1.ssml"]
    assert chapter.get("{http://www.w3.org/XML/1998/namespace}lang") == "de-DE"
    paras = ["".join(p.itertext()) for p in chapter.iterfind("s:p", NS)]
    assert paras == [
        "Kapitel 1. Leuchtturm",
        "Mara ging langsam durch Skarviks Gassen & <Tore>.",
        "Halt! rief Tove.",
    ]
    [phoneme] = chapter.iterfind(".//s:phoneme", NS)
    assert (phoneme.text, phoneme.get("ph")) == ("Skarviks", "ˈskaʁvɪks")
    [sub] = chapter.iterfind(".//s:sub", NS)
    assert (sub.text, sub.get("alias")) == ("Tove", "TOH-we")
    assert [e.get("level") for e in chapter.iterfind(".//s:emphasis", NS)] == [None, "strong"]
    assert len(chapter.findall("s:break", NS)) == 2
    opening = " ".join(trees["00-ansage.ssml"].itertext()).split()
    assert " ".join(opening) == "Die Nebelküste. Von Ada Autorin. Gelesen von Nils."
    assert fake.calls == []


def test_text_for_a_narrator(client, slug):
    client.put(_url(slug), json={"lexicon": [TOVE, SKARVIK]})
    files = _export(client, slug, "text")
    assert files["02-kapitel-2.txt"] == "Kapitel 2.\n\nSkarvik schlief.\n"
    assert "Mara ging langsam durch" in files["01-kapitel-1.txt"]
    assert "\n\n* * *\n\n" in files["01-kapitel-1.txt"]
    assert files["aussprache.txt"] == "Skarvik: SKAR-wik [ˈskaʁvɪk]\nTove: TOH-we\n"
    assert files["03-schluss.txt"].startswith("Das war Die Nebelküste.")


def test_export_needs_an_approved_chapter(client, project):
    response = client.post(_url(project["slug"], "/export/ssml"))
    assert response.json()["detail"]["code"] == "export.no_chapters"


def test_longer_terms_win_and_parts_of_words_stay(client):
    speak = script.speaker(
        [Pronunciation(term="An", ipa="a"), Pronunciation(term="An-Mor", ipa="b")], german=False
    )
    assert speak("An An-Mor Anna Ans") == (
        '<phoneme alphabet="ipa" ph="a">An</phoneme> '
        '<phoneme alphabet="ipa" ph="b">An-Mor</phoneme> Anna Ans'
    )


def test_suggestions_are_for_used_names_and_not_saved(client, slug):
    _entity(client, slug, "Mara Lindqvist")
    _entity(client, slug, "Skarvik", type="place")
    _entity(client, slug, "Atlantis", type="place")  # not in the text
    _entity(client, slug, "Tove", status="proposed")
    client.put(_url(slug), json={"lexicon": [{"term": "Mara", "spoken": "MAH-ra"}]})
    entries = [SKARVIK, {**TOVE, "term": "Atlantis"}, {**TOVE, "term": "Mara"}]
    fake = FakeLLM({LexiconAnswer: {"entries": entries}}, strict=True)
    fake.install()
    found = client.post(_url(slug, "/suggest")).json()
    assert found == [{**SKARVIK, "ipa": "ˈskaʁvɪk"}]
    prompt = fake.calls[0]["prompt"]
    # Only the word Mara of her name is used, and the lexicon has it already
    assert "- Skarvik" in prompt and "Atlantis" not in prompt and "Lindqvist" not in prompt
    assert len(client.get(_url(slug)).json()["lexicon"]) == 1


def test_words_of_another_volume_need_no_claude(client, slug):
    _entity(client, slug, "Skarvik", type="place")
    client.put(_url(slug), json={"lexicon": [SKARVIK]})
    fake = FakeLLM(strict=True)
    fake.install()
    nothing = client.post(_url(slug, "/suggest"))
    assert nothing.json()["detail"]["code"] == "audiobook.nothing_new"
    series = client.post("/api/series", json={"title": "Saga", "from_project": slug}).json()
    body = {"title": "Band zwei"}
    second = client.post(f"/api/series/{series['slug']}/volumes/next", json=body).json()["slug"]
    make_book(client, second, [("Eins", "Zurück in Skarvik.")])
    found = client.post(_url(second, "/suggest")).json()
    assert [e["term"] for e in found] == ["Skarvik"]
    # Only the new volume's recap asked Claude
    assert not fake.calls_for(LexiconAnswer)


@pytest.fixture
def pair(client, slug):
    """Volume 1 knows how to say Skarvik; volume 2 uses the word."""
    client.put(_url(slug), json={"lexicon": [SKARVIK]})
    series = client.post("/api/series", json={"title": "Saga", "from_project": slug}).json()["slug"]

    def add(title: str) -> str:
        url = f"/api/series/{series}/volumes/next"
        return client.post(url, json={"title": title}).json()["slug"]

    second = add("Band zwei")
    make_book(client, second, [("Eins", "Zurück in Skarvik.")])
    return slug, second, add("Band drei")


def test_a_volume_that_is_not_here_gives_no_words(client, pair):
    """#496: after importing only some volumes of a series."""
    _first, second, third = pair
    shutil.rmtree(projects.project_dir(third))
    found = client.post(_url(second, "/suggest"))
    assert found.status_code == 200, found.text
    assert [e["term"] for e in found.json()] == ["Skarvik"]


@pytest.mark.parametrize("file", ["project.yaml", "audiobook.json"])
def test_a_volume_that_cannot_be_read_is_not_left_out(client, pair, file, monkeypatch):
    first, second, _third = pair
    lock_reads(monkeypatch, file, times=1000)
    with pytest.raises(PermissionError):
        client.post(_url(second, "/suggest"))
    monkeypatch.undo()
    (projects.project_dir(first) / "project.yaml").unlink()
    answer = client.post(_url(second, "/suggest"))
    assert answer.json()["detail"]["code"] == "series.volume_incomplete"
