from app.text.analysis import detect_language, is_dialogue, split_paragraphs, split_sentences


def test_sentence_split_handles_german_dialogue_and_abbreviations():
    text = (
        "Mara ging zum Hafen, z.B. am Morgen. „Kommst du?“, fragte sie. „Ja!“ Er nickte. "
        "Dr. Lind kam um 8 Uhr. J. R. Tolkien schrieb. Was nun… Nichts."
    )
    assert split_sentences(text) == [
        "Mara ging zum Hafen, z.B. am Morgen.",
        "„Kommst du?“, fragte sie.",
        "„Ja!“",
        "Er nickte.",
        "Dr. Lind kam um 8 Uhr.",
        "J. R. Tolkien schrieb.",
        "Was nun…",
        "Nichts.",
    ]


def test_paragraphs_and_dialogue():
    paragraphs = split_paragraphs("Eins.\nNoch eins.\n\n\n„Zwei“, sagte sie.\n")
    assert paragraphs == ["Eins. Noch eins.", "„Zwei“, sagte sie."]
    assert is_dialogue(paragraphs[1]) and not is_dialogue(paragraphs[0])


def test_detect_language():
    assert detect_language("Die Frau ging mit dem Hund über die Brücke und war müde.") == "de"
    assert detect_language("The woman walked the dog over the bridge and she was tired.") == "en"
