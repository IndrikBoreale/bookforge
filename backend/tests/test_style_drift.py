from app.style.drift import _paragraphs, score_text
from app.style.metrics import AggregatedMetrics

PROFILE = AggregatedMetrics(
    sources=1,
    word_count=10_000,
    sentence_length_mean=12.0,
    sentence_length_median=11.0,
    sentence_length_p90=22.0,
    paragraph_length_mean=50.0,
    dialogue_ratio=0.0,
    lexical_variety=0.6,
    top_words=[],
    suggested_sentence_target=12,
    suggested_sentence_max=29,
)

# About 12 words per sentence, about 50 words per paragraph: as the profile
FITTING = (
    "Der Wind kam vom Meer und trieb den Regen gegen die Fenster. "
    "Mara stand am Herd und wartete darauf, dass das Wasser kochte. "
    "Draußen schlug eine Tür, irgendwo bellte ein Hund im Dunkeln. "
    "Sie zog den Mantel enger und dachte an den Brief von gestern."
)
# One sentence of about 70 words
SPRAWLING = (
    "Als sie endlich die Treppe hinaufstieg, die seit Jahren knarrte und deren Geländer "
    "an manchen Stellen schon lose war, dachte sie an all die Abende, an denen ihr Vater "
    "hier oben gesessen und Geschichten erzählt hatte von Schiffen, die nie zurückkamen, "
    "von Häfen, deren Namen niemand mehr kannte, und von einem Leuchtturm, der in einer "
    "einzigen Nacht verschwunden sein sollte, ohne dass jemand je erfahren hätte warum."
)


def test_paragraph_spans_point_into_the_text():
    text = "Erster Absatz.\n\n\nZweiter Absatz.\n  \nDritter.\n"
    spans = _paragraphs(text)
    assert [text[s:e] for s, e in spans] == ["Erster Absatz.", "Zweiter Absatz.", "Dritter."]


def test_fitting_paragraph_scores_low_and_sprawling_one_high():
    text = f"{FITTING}\n\n* * *\n\n{SPRAWLING}"
    fitting, sprawling = score_text(text, PROFILE, "de")
    assert fitting.score < 0.3
    assert fitting.reasons == []
    assert sprawling.score > 0.6
    assert {r.axis for r in sprawling.reasons} == {"sentence_length", "long_sentences"}
    assert text[sprawling.start : sprawling.end] == SPRAWLING


def test_short_paragraphs_do_not_count_as_far_off_in_length():
    (short,) = score_text("Sie nickte.", PROFILE, "de")
    assert short.axes["sentence_length"] < 0.1
    assert short.axes["paragraph_length"] < 0.1


def test_forbidden_word_and_repetition_raise_word_choice():
    (banned,) = score_text(FITTING.replace("dachte", "plötzlich"), PROFILE, "de", ["plötzlich"])
    assert banned.axes["word_choice"] == 1.0
    assert ("plötzlich", 0) in [(r.word, r.value) for r in banned.reasons]
    repeated = "Der Nebel kam. Der Nebel blieb. Im Nebel sahen sie den Nebel und noch mehr Nebel."
    (rep,) = score_text(repeated, PROFILE, "de")
    assert rep.axes["word_choice"] == 1.0
    assert ("nebel", 5) in [(r.word, r.value) for r in rep.reasons]


def test_dialogue_is_judged_against_the_profile_share():
    talk = "\n\n".join(["„Komm her“, sagte sie.", "„Nein.“", "„Bitte, komm doch.“"])
    scores = score_text(talk, PROFILE, "de")
    assert all(s.axes["dialogue"] == 1.0 for s in scores)
    as_profile = PROFILE.model_copy(update={"dialogue_ratio": 0.9})
    assert all(s.axes["dialogue"] < 0.3 for s in score_text(talk, as_profile, "de"))


def test_usual_variation_within_one_style_is_no_deviation():
    # Twice the usual paragraph length, and a scene with somewhat more talk than the book
    long = score_text(f"{FITTING} {FITTING}", PROFILE, "de")[0]
    assert long.axes["paragraph_length"] <= 0.5
    assert long.score < 0.5
    mixed = PROFILE.model_copy(update={"dialogue_ratio": 0.3})
    assert score_text(FITTING, mixed, "de")[0].axes["dialogue"] == 0.0


def test_route_needs_style_sources(client, project):
    url = f"/api/projects/{project['slug']}/style/paragraph-scores"
    assert client.post(url, json={"text": FITTING}).json() == {
        "available": False,
        "paragraphs": [],
    }

    files = [("files", ("own.txt", "\n\n".join([FITTING] * 30).encode()))]
    item = client.post("/api/library", files=files, data={"kind": "own"}).json()[0]
    client.put(
        f"/api/projects/{project['slug']}/style", json={"sources": [{"item_id": item["id"]}]}
    )
    report = client.post(url, json={"text": f"{FITTING}\n\n{SPRAWLING}"}).json()
    assert report["available"] is True
    assert [p["score"] < 0.3 for p in report["paragraphs"]] == [True, False]
