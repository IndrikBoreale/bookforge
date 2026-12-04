import json

from app.generation.scenes import Scene, render
from app.llm import client as llm


def scene(**fields):
    base = {
        "title": "Leuchtturm",
        "pov": "Mara",
        "place": "Leuchtturm",
        "time": "Abend",
        "characters": ["Mara", "Jonas"],
        "summary": "Mara bereitet die Nacht vor.",
    }
    return Scene(**{**base, **fields})


def test_render_writes_the_canonical_form():
    text = render(
        [scene(), scene(title="Hafen", time="", summary="Jonas ruft.\nSie zögert.")], "de"
    )
    assert text == (
        "1. **Leuchtturm**\n"
        "   POV: Mara | Ort: Leuchtturm | Zeit: Abend | Figuren: Mara, Jonas\n"
        "   Mara bereitet die Nacht vor.\n"
        "\n"
        "2. **Hafen**\n"
        "   POV: Mara | Ort: Leuchtturm | Figuren: Mara, Jonas\n"
        "   Jonas ruft.\n"
        "   Sie zögert."
    )


def test_render_keeps_separators_out_of_fields_and_uses_book_language():
    text = render([scene(title="**Ende**", place="Hof | Tor", characters=[], pov="")], "en")
    assert text.splitlines()[:2] == ["1. **Ende**", "   Place: Hof / Tor | Time: Abend"]


def test_without_usable_scenes_the_plan_is_left_alone(client, book, claude):
    client.post(f"/api/projects/{book}/chapters", json={"title": "Das Licht"})
    client.patch(f"/api/projects/{book}/chapters/1", json={"beats": "Eigener Plan."})
    llm.set_llm(lambda **kwargs: json.dumps({"scenes": [{"title": ""}]}))

    response = client.post(f"/api/projects/{book}/chapters/1/beats")
    assert response.status_code == 502
    assert response.json()["detail"] == {"code": "chapter.no_scenes", "params": {"number": 1}}
    assert client.get(f"/api/projects/{book}/chapters/1").json()["beats"] == "Eigener Plan."
