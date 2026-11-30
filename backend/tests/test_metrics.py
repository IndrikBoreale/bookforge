from app.style.metrics import aggregate, compute_metrics


def test_metrics_known_values():
    text = "Eins zwei drei. Vier fünf.\n\n„Sechs sieben acht neun“, sagte sie."
    m = compute_metrics(text, "de")
    assert m.word_count == 11
    assert m.sentence_count == 3
    assert m.paragraph_count == 2
    assert m.sentence_length_mean == round((3 + 2 + 6) / 3, 2)
    assert m.sentence_length_median == 3
    assert m.sentence_length_histogram["1-5"] == 2
    assert m.sentence_length_histogram["6-10"] == 1
    assert m.dialogue_ratio == round(6 / 11, 3)


def test_aggregate_weights_sources_not_words():
    short = compute_metrics("Kurz. Knapp. Klar.", "de")
    long_sentences = compute_metrics(
        " ".join(["Das ist ein sehr langer Satz mit vielen Wörtern darin."] * 50), "de"
    )
    agg = aggregate([(short, 3.0), (long_sentences, 1.0)])
    expected = (short.sentence_length_mean * 3 + long_sentences.sentence_length_mean) / 4
    assert agg.sentence_length_mean == round(expected, 3)
    assert agg.sources == 2
    assert agg.suggested_sentence_target == round(expected)
    assert aggregate([]) is None
    assert aggregate([(short, 0)]) is None
